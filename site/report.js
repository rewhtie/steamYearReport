const root = document.querySelector('main');
function el(parent, tag, cls, text) {
  const node = document.createElement(tag);
  node.className = cls;
  if (text != null) node.textContent = text;
  parent.append(node);
  return node;
}
const box = (parent, cls, text) => el(parent,'div',cls,text);
const span = (parent, text, cls='') => el(parent,'span',cls,text);
const fixed = n => n.toFixed(1);
const rank = n => String(n+1).padStart(2,'0');
function cover(parent, game, poster=false) {
  if (!game.cover) return box(parent,'cover placeholder',game.name);
  const img = el(parent,'img','cover');
  img.src = poster && game.poster || game.cover;
  img.alt = game.name;
}
function bar(parent,value,max) {
  const track = box(parent,'track');
  box(track,'fill').style.width = `${100*value/(max||1)}%`;
}
function render(d) {
  const c = d.copy;
  const games = d.games.sort((a,b)=>b.hours-a.hours);
  const best = games[0], freq = d.frequent;
  const genres = d.genres;
  const primary = genres.reduce((a,b)=>a[1]>=b[1]?a:b);
  const share = h => fixed(100*h/(d.hours||1))+'%';
  const values = {...d, hours:fixed(d.hours), days:fixed(d.hours/24), length:games.length,
    covers:Math.min(5,games.length), perfectCount:d.perfect?.length, tagCount:d.tags.length,
    completedGames:d.perfect?.join('、'), bestHours:fixed(best.hours), bestShare:share(best.hours),
    bestSessions:best.sessions, genreShare:share(primary[1]), freqHours:fixed(freq.hours),
    minutes:Math.round(freq.hours*60/(freq.sessions||1)), newShare:share(d.newHours),
    newGame:games.find(g=>g.new)?.name || ''};
  const fmt = (s,n) => s.replace(/\{(\w+)\}/g,(_,k)=>k==='n'?n:values[k]);
  function section(i,cls) {
    const s = el(root,'section',cls);
    const title = el(s,'h2','line');
    span(title,rank(i),'gold');
    span(title,fmt(c.sections[i][0]));
    span(title,c.sections[i][1],'english');
    return s;
  }
  function heading(parent,title,note) {
    const h = el(parent,'h3','line',title);
    span(h,fmt(note),'note');
  }
  document.title = `${d.player} · ${d.year}${c.title}`;
  const hero = el(root,'header','hero');
  const brand = box(hero,'line brand');
  span(brand,`${c.brand} · ${d.player}`); span(brand,fmt(c.series),'english');
  box(hero,'kicker gold',fmt(c.kicker));
  const h1 = el(hero,'h1','');
  span(h1,d.year,'gold'); span(h1,c.title);
  box(hero,'intro',fmt(c.intro));
  const head = box(hero,'head');
  const totals = box(head,'totals grid');
  [values.hours,d.count,d.sessions,d.achievements].forEach((v,i)=>{
    const item = box(totals,'');
    const number = box(item,'big',v);
    if (!i) span(number,c.unit,'gold unit');
    box(item,'muted',fmt(c.overview[i]));
  });
  const fan = box(head,'fan');
  box(fan,'english',fmt(c.top));
  games.slice(0,5).forEach((game,i)=>{
    const card = box(fan,'poster p'+i);
    cover(card,game,true);
    if (!i) {
      const caption = box(card,'caption',game.name);
      box(caption,'gold',fmt(c.winner));
    }
  });
  const highlights = box(section(0,'highlights'),'grid');
  const features = [[values.bestHours,best.name],[fixed(primary[1]),primary[0]],[freq.sessions,freq.name],[d.newCount,fmt(c.lead)]];
  features.forEach(([value,name],i)=>{
    const card = box(highlights,'panel');
    box(card,'muted',c.highlights[i][0]);
    const number = box(card,'big',value);
    if(i<2) span(number,c.unit,'unit');
    box(card,'name',name);
    box(card,'muted',fmt(c.highlights[i][1]));
  });
  const list = el(section(1,'ranking'),'ol','panel');
  games.forEach((game,i)=>{
    const row = el(list,'li','line');
    span(row,rank(i),'rank'); cover(row,game);
    const details = box(row,'details');
    const info = box(details,'info');
    span(info,game.name,'name'); span(info,game.genre);
    if(game.new) span(info,c.new,'new');
    span(info,fmt(c.session,game.sessions));
    bar(details,game.hours,best.hours);
    span(row,fixed(game.hours)+c.short,'time');
  });
  const chart = box(section(2,'genres'),'panel line');
  const ring = box(chart,'ring');
  const center = box(ring,'center');
  box(center,'english',c.total); box(center,'big',values.hours); box(center,'muted',fmt(c.summary));
  const legend = box(chart,'legend');
  const total = genres.reduce((sum,g)=>sum+g[1],0)||1;
  let angle=0;
  const stops = genres.map(([name,hours,color])=>{
    const row = box(legend,'line');
    span(row,'','dot').style.backgroundColor=color;
    span(row,name); span(row,fixed(hours)+' '+c.short,'amount'); span(row,share(hours),'share');
    const start=angle; angle+=hours/total*360;
    return `${color} ${start}deg ${angle}deg`;
  });
  ring.style.backgroundImage=`conic-gradient(${stops.join(',')})`;
  const monthly = box(section(3,'monthly'),'panel line');
  const plot = box(monthly,'plot');
  heading(plot,c.monthly,c.activity);
  const columns = box(plot,'columns');
  const hours = d.months.map(m=>m.hours);
  const peak = hours.indexOf(Math.max(...hours)), low = hours.indexOf(Math.min(...hours));
  hours.forEach((h,i)=>{
    const col = box(columns,i===peak?'peak':'');
    span(col,fixed(h));
    box(box(col,'axis'),'column').style.height = `${100*h/(hours[peak]||1)}%`;
    span(col,fmt(c.month,i+1));
  });
  const facts=box(monthly,'facts');
  [peak,low].forEach((i,k)=>{
    const fact=box(facts,'');
    box(fact,'muted',k?c.low:c.peak);
    const count=d.months[i].sessions;
    box(fact,'name',`${fmt(c.month,i+1)} ${fixed(hours[i])} ${c.unit}`+(count==null?'':' · '+fmt(c.session,count)));
  });
  const control=box(facts,''); box(control,'muted',c.controller); box(control,'name',fmt(c.controllerInfo));
  const end = box(section(4,'last'),'grid');
  const tags = box(end,'panel tags');
  heading(tags,c.tagTitle,c.weights);
  const maxTag = Math.max(...d.tags.map(t=>t[1]));
  for(const [tag,value] of d.tags){
    const row = box(tags,'line'); span(row,tag); bar(row,value,maxTag); span(row,fixed(value));
  }
  const summary = box(end,'panel achievements');
  heading(summary,c.achievementTitle,c.numbers);
  const stats = box(summary,'grid');
  [d.achievements,d.withAchievements,d.rare,d.perfect?.length ?? d.screenshots].forEach((v,i)=>{
    const item=box(stats,''); box(item,'big',v); box(item,'muted',c.stats[i]);
  });
  box(summary,'muted',fmt(c.completed)); box(summary,'muted',fmt(c.social));
  const foot=el(root,'footer','line'); span(foot,fmt(c.source)); span(foot,fmt(c.note));
}
async function load(path) {
  const response = await fetch(path,{cache:'no-cache'});
  if (!response.ok) throw Error(`${path}: ${response.status}`);
  return response.json();
}
async function downloadReport() {
  const width=1920;
  const paper=document.createElement('div');
  paper.className='paper';
  const rules=Array.from(document.styleSheets[0].cssRules)
    .filter(rule=>rule instanceof CSSStyleRule)
    .map(rule=>rule.cssText).join('\n')
    .replace(/\b(html|body)\b/g,'.paper')
    .replace(/(\d*\.?\d+)rem/g,(_,n)=>`${n*width/100}px`);
  el(paper,'style','',rules);
  const report=root.cloneNode(true);
  report.querySelector('.actions').remove();
  paper.append(report);
  const images=new Map();
  for(const img of report.querySelectorAll('img')){
    const url=img.src;
    if(!images.has(url)) images.set(url,fetch(url).then(async response=>{
      if(!response.ok) throw Error(response.statusText);
      const blob=await response.blob();
      return new Promise((resolve,reject)=>{
        const reader=new FileReader();
        reader.onload=()=>resolve(reader.result);
        reader.onerror=()=>reject(reader.error);
        reader.readAsDataURL(blob);
      });
    }));
    img.src=await images.get(url);
  }
  const host=document.createElement('div');
  host.style.cssText=`position:fixed;left:-10000px;top:0;width:${width}px`;
  host.attachShadow({mode:'open'}).append(paper);
  document.body.append(host);
  let height;
  try {
    await Promise.all([...report.querySelectorAll('img')].map(img=>img.decode()));
    await document.fonts.ready;
    height=Math.ceil(paper.getBoundingClientRect().height);
  } finally {host.remove();}
  const content=new XMLSerializer().serializeToString(paper);
  const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><foreignObject width="100%" height="100%">${content}</foreignObject></svg>`;
  const image=new Image();
  image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
  await image.decode();
  const canvas=document.createElement('canvas');
  canvas.width=width; canvas.height=height;
  const ctx=canvas.getContext('2d');
  ctx.fillStyle='#0b0b0d';ctx.fillRect(0,0,width,height);
  ctx.drawImage(image,0,0);
  const png=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
  const link=document.createElement('a');
  link.href=URL.createObjectURL(png);
  link.download=document.title.replace(/[\\/:*?"<>|]/g,'_')+'.png';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),60000);
}
const storeKey='steam-replay:v1';
function reports() {
  try {
    const items=JSON.parse(localStorage.getItem(storeKey)||'[]');
    const fresh=items.filter(item=>item.until>Date.now() && item.data?.games?.length);
    if(fresh.length!==items.length) localStorage.setItem(storeKey,JSON.stringify(fresh));
    return fresh;
  } catch {return [];}
}
async function getReport(url,c) {
  const key=url.split(/[?#]/)[0].replace(/\/+$/,'');
  const hit=reports().find(item=>item.key===key);
  if(hit) return hit.data;
  const response=await fetch('api/report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
  if([429,503].includes(response.status)) throw new Error(c.busy);
  if([400,422].includes(response.status)) throw new Error(c.invalid);
  if(!response.ok) throw new Error(c.failed);
  const data=await response.json();
  const ttl=Math.min(3600,Number(response.headers.get('X-Report-TTL')));
  if(ttl>0){
    const entry={key,data,until:Date.now()+ttl*1000};
    try {
      localStorage.setItem(storeKey,JSON.stringify([entry,...reports().filter(item=>item.key!==key)].slice(0,12)));
    } catch { /* 浏览器禁用存储时仍可显示报告。 */ }
  }
  return data;
}
async function start() {
  const config = await load('report.json');
  const c=config.copy;
  const url=new URLSearchParams(location.search).get('url')?.trim();
  document.title=c.heading;
  const entry=box(root,'entry');
  box(entry,'gold kicker',c.hero);
  el(entry,'h1','',c.heading);
  const form=el(entry,'form','');
  const label=el(form,'label','muted',c.hint);
  label.htmlFor='url';
  const input=el(form,'input','');
  input.name=input.id='url'; input.type='url'; input.required=true;
  input.value=url||''; input.placeholder='https://s.team/…';
  const submit=el(form,'button','',c.submit);
  const status=box(entry,'status');
  status.role='status';
  form.onsubmit=async event=>{
    event.preventDefault();
    if(submit.disabled) return;
    status.textContent=c.loading;
    submit.disabled=input.disabled=true;
    try {
      const data=await getReport(input.value.trim(),c);
      const tags=data.tags.map(([id,weight])=>[config.tagNames[id] || c.unknownTag,weight]);
      root.replaceChildren();
      const actions=box(root,'actions');
      const back=el(actions,'button','',c.back);
      const save=el(actions,'button','',c.download);
      render({...data,tags,copy:c});
      back.onclick=()=>{
        root.replaceChildren(entry);
        document.title=c.heading;
        input.value=status.textContent='';
        input.focus();
      };
      save.onclick=async()=>{
        back.disabled=save.disabled=true;
        save.textContent=c.exporting;
        try {
          await downloadReport();
          save.textContent=c.download;
        } catch(error) {
          console.error(error);
          save.textContent=c.exportError;
        } finally {back.disabled=save.disabled=false;}
      };
    } catch(error) {
      root.replaceChildren(entry);
      status.textContent=[c.busy,c.invalid].includes(error.message)?error.message:c.failed;
    } finally {submit.disabled=input.disabled=false;}
  };
  if(url){history.replaceState(null,'',location.pathname);form.requestSubmit();}
}
start().catch(error=>{root.textContent=error.message;console.error(error)});
