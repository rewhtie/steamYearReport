import html
import json
import re
import time
import urllib.request as http
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'cache'
COVERS = CACHE / 'covers'
COVERS.mkdir(parents=True, exist_ok=True)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount('/steam/covers', StaticFiles(directory=COVERS))
lock = Lock()


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    proxies = http.getproxies_registry() if hasattr(http,'getproxies_registry') else http.getproxies()
    client = http.build_opener(http.ProxyHandler(proxies), NoRedirect())
    with client.open(url, timeout=20) as response:
        return response.read(16_000_000)


def parse_url(url):
    link = url.strip().split('?',1)[0].rstrip('/')
    short = re.fullmatch(r'https://s\.team/y(\d{2})/([a-zA-Z0-9_-]{3,40})',link)
    if short:
        return '20'+short[1], short[2]
    long = re.fullmatch(r'https://store\.steampowered\.com/yearinreview/([a-zA-Z0-9_-]{3,40})/(20\d{2})/accountshortcode',link)
    if long:
        return long[2], long[1]
    direct = re.fullmatch(r'https://store\.steampowered\.com/replay/(\d{17})/(20\d{2})',link)
    if direct:
        return direct[2], direct[1]
    raise HTTPException(400)


def read_replay(code,year):
    if not re.fullmatch(r'\d{17}',code):
        try:
            return fetch(f'https://store.steampowered.com/yearinreview/{code}/{year}/accountshortcode?l=schinese').decode()
        except http.HTTPError as exc:
            target = exc.headers.get('Location','').split('?')[0]
            match = re.fullmatch(r'https://store\.steampowered\.com/replay/(\d{17})/'+year+'/?',target)
            if exc.code != 302 or not match:
                raise
            code = match[1]
    return fetch(f'https://store.steampowered.com/replay/{code}/{year}?l=schinese').decode()


def cover(item):
    gid = int(item['appid'])
    asset = item.get('assets',{}).get('library_capsule','library_600x900.jpg')
    if not re.fullmatch(r'[A-Za-z0-9_/-]+\.jpg',asset):
        return None
    path = COVERS / f'{gid}.webp'
    if not path.exists():
        url = f'https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{gid}/{asset}'
        try:
            with Image.open(BytesIO(fetch(url))) as img:
                img.thumbnail((600,900))
                tmp = path.with_suffix('.tmp')
                img.save(tmp,'WEBP',quality=90)
                tmp.replace(path)
        except (OSError,ValueError):
            return None
    return 'covers/'+path.name


def parse(page,year):
    title = re.search(r'<title>(.*?)</title>',page,re.S)
    text = html.unescape(page).replace('\\"','"')
    decoder = json.JSONDecoder()
    pos = text.index('"playtime_stats"')
    data = decoder.raw_decode(text[text.rfind('{',0,pos):])[0]
    if data['privacy_state'] != 3 or str(data['year']) != year:
        raise ValueError('Not public')
    player = html.unescape(title[1]).split(' 的 '+year)[0].strip()
    items = {}
    for match in re.finditer(r'\{"appid":\d+,"info":\{',text):
        try:
            item = decoder.raw_decode(text, match.start())[0]
            items[item['appid']] = item
        except json.JSONDecodeError:
            continue
    p = data['playtime_stats']
    months = p['months']
    games = p['game_summary']
    secs = Counter()
    for month in months:
        for row in month['appid']:
            secs[row['appid']] += row['stats']['total_playtime_seconds']
    if not games or sum(secs.values()) != sum(m['stats']['total_playtime_seconds'] for m in months):
        raise ValueError('Incomplete totals')
    def game(g):
        gid = g['appid']
        name = items.get(gid,{}).get('info',{}).get('name') or f'Steam App {gid}'
        return dict(appid=gid, name=name, hours=secs[gid]/3600, sessions=g['total_sessions'], new=g['new_this_year'], genre='')
    top = list(map(game, sorted(games,key=lambda g:-secs[g['appid']])[:10]))
    with ThreadPoolExecutor(5) as pool:
        results = pool.map(cover,[items.get(g['appid'],g) for g in top])
        for entry,image in zip(top,results):
            entry['cover'] = image
    new = [g for g in games if g['new_this_year']]
    hours = sum(secs.values())/3600
    nh = sum(secs[g['appid']] for g in new)/3600
    t,b,a = p['total_stats'],p['by_numbers'],p['summary_stats']
    return dict(year=int(year),player=player,steamId=str(76561197960265728+int(data['account_id'])),
        hours=hours,count=len(games),sessions=t['total_sessions'],controllerPercent=t['controller_playtime_percentagex100']/100,
        controllerSessions=t['controller_sessions'],launches=sum(len(m['appid']) for m in months),newCount=len(new),newHours=round(nh,1),
        mainCount=len(new) if nh>=hours/2 else len(games)-len(new),frequent=game(max(games,key=lambda g:g['total_sessions'])),
        achievements=a['total_achievements'],withAchievements=a['total_games_with_achievements'],rare=a['total_rare_achievements'],
        screenshots=b['screenshots_shared'],subscriptions=b['workshop_subscriptions'],badges=b['badges_earned'],friends=b['friends_added'],
        games=top,genres=[['年度新游',nh,'#5b7cfa'],['往年玩过',hours-nh,'#f59e4b']],
        months=[dict(hours=m['stats']['total_playtime_seconds']/3600,sessions=m['stats']['total_sessions']) for m in months],
        tags=[['#'+str(g['tag_id']),g['tag_weight']] for g in p['tag_stats']['stats'][:8]])


from fastapi import Body


@app.post('/steam/api/report')
def generate(response: Response, url: str = Body(embed=True, max_length=2048)):
    return report(url, response)


@app.get('/steam/api/report')
def report(url: str,response: Response):
    year,code = parse_url(url)
    path = CACHE / f'{year}-{code}.json'
    response.headers['Cache-Control']='no-store'
    with lock:
        if path.exists() and time.time()-path.stat().st_mtime < 3600:
            response.headers['X-Report-Cache']='hit'
            return json.loads(path.read_text(encoding='utf8'))
        try:
            page = read_replay(code,year)
            result = parse(page,year)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
            print('Steam:',type(exc).__name__,str(exc)[:100],flush=True)
            raise HTTPException(502) from exc
        response.headers['X-Report-Cache']='miss'
        if all(g['cover'] for g in result['games']):
            tmp = CACHE / (uuid4().hex+'.tmp')
            tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
            tmp.replace(path)
        return result


@app.get('/steam/')
def home():
    return FileResponse(ROOT/'site/index.html')


@app.get('/steam/{file}')
def static_file(file:str):
    if file not in ('report.js','report.json','style.css','index.html'):
        raise HTTPException(404)
    return FileResponse(ROOT/'site'/file)
