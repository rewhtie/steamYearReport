import asyncio
from contextlib import asynccontextmanager, suppress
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

from fastapi import Body, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'cache'
COVERS = CACHE / 'covers'
COVERS.mkdir(parents=True, exist_ok=True)
TTL = 3600
WORKERS = 3
QUEUE = 6
slots = asyncio.Semaphore(WORKERS)
jobs = {}
images = ThreadPoolExecutor(5)
cover_locks = [Lock() for _ in range(64)]


def cleanup():
    now = time.time()
    for folder, pattern, age in [(CACHE,'*.json',TTL),(CACHE,'*.tmp',TTL),(COVERS,'*.webp',30*86400)]:
        for path in folder.glob(pattern):
            with suppress(OSError):
                if now-path.stat().st_mtime <= age:
                    continue
                if folder == COVERS:
                    if not path.stem.isdecimal():
                        continue
                    with cover_locks[int(path.stem) % len(cover_locks)]:
                        if now-path.stat().st_mtime > age:
                            path.unlink()
                else:
                    path.unlink()


async def sweep():
    while True:
        await asyncio.to_thread(cleanup)
        await asyncio.sleep(TTL)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(sweep())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await asyncio.gather(*list(jobs.values()), return_exceptions=True)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount('/steam/covers', StaticFiles(directory=COVERS))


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
    with cover_locks[gid % len(cover_locks)]:
        return cached_cover(gid,item)


def cached_cover(gid,item):
    asset = item.get('assets',{}).get('library_capsule','library_600x900.jpg')
    if not re.fullmatch(r'[A-Za-z0-9_/-]+\.jpg',asset):
        return None
    path = COVERS / f'{gid}.webp'
    if path.exists():
        path.touch(exist_ok=True)
    else:
        url = f'https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{gid}/{asset}'
        try:
            with Image.open(BytesIO(fetch(url))) as img:
                img.thumbnail((600,900))
                tmp = CACHE / (uuid4().hex+'.tmp')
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
    results = images.map(cover,[items.get(g['appid'],g) for g in top])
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


def player_key(code):
    alphabet = 'bcdfghjkmnpqrtvw'
    if re.fullmatch(f'[{alphabet}]{{1,8}}',code):
        digits = code.translate(str.maketrans(alphabet,'0123456789abcdef'))
        return str(76561197960265728 + int(digits,16))
    return code


def cached(path):
    try:
        remaining = int(TTL - (time.time()-path.stat().st_mtime))
        if remaining > 0:
            return json.loads(path.read_text(encoding='utf8')), remaining
    except (OSError,ValueError):
        pass
    return None


def build(path,year,code):
    try:
        result = parse(read_replay(code,year),year)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
        raise HTTPException(502) from exc
    if not all(g['cover'] for g in result['games']):
        return result, 0
    tmp = CACHE / (uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(path)
    return result, TTL


def busy():
    return HTTPException(503, 'busy', headers={'Retry-After':'10'})


async def run_job(path,year,code):
    try:
        try:
            await asyncio.wait_for(slots.acquire(), timeout=20)
        except TimeoutError:
            raise busy()
        try:
            return await asyncio.to_thread(build,path,year,code)
        finally:
            slots.release()
    finally:
        jobs.pop(path,None)


@app.post('/steam/api/report')
async def generate(response: Response, url: str = Body(embed=True, max_length=2048)):
    return await report(url,response)


@app.get('/steam/api/report')
async def report(url: str,response: Response):
    year,code = parse_url(url)
    path = CACHE / f'{year}-{player_key(code)}.json'
    response.headers['Cache-Control']='no-store'
    hit = cached(path)
    if hit:
        source = 'hit'
        result,remaining = hit
    else:
        task = jobs.get(path)
        source = 'shared'
        if task is None:
            if len(jobs) >= WORKERS + QUEUE:
                raise busy()
            source = 'miss'
            task = jobs[path] = asyncio.create_task(run_job(path,year,code))
        result,remaining = await asyncio.shield(task)
    response.headers['X-Report-Cache']=source
    response.headers['X-Report-TTL']=str(remaining)
    return result


@app.get('/steam/')
def home():
    return FileResponse(ROOT/'site/index.html')


@app.get('/steam/{file}')
def static_file(file:str):
    if file not in ('report.js','report.json','style.css','index.html'):
        raise HTTPException(404)
    return FileResponse(ROOT/'site'/file)
