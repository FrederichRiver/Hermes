/* ===== 时钟 ===== */
function tick(){
  const d=new Date();
  const p=n=>String(n).padStart(2,'0');
  document.getElementById('clock').innerHTML=`<b>${p(d.getHours())}:${p(d.getMinutes())}</b>:${p(d.getSeconds())}`;
  document.getElementById('today').textContent=`${d.getFullYear()}年${d.getMonth()+1}月${d.getDate()}日 · 数据每 30 秒自动刷新`;
}
tick();setInterval(tick,1000);

/* ===== 迷你走势 sparkline ===== */
const sparkData={};
function smoothPath(pts){
  if(pts.length<2)return '';
  let d=`M ${pts[0][0]} ${pts[0][1]}`;
  for(let i=0;i<pts.length-1;i++){
    const p0=pts[i-1]||pts[i],p1=pts[i],p2=pts[i+1],p3=pts[i+2]||p2;
    const c1x=p1[0]+(p2[0]-p0[0])/6,c1y=p1[1]+(p2[1]-p0[1])/6;
    const c2x=p2[0]-(p3[0]-p1[0])/6,c2y=p2[1]-(p3[1]-p1[1])/6;
    d+=` C ${c1x} ${c1y}, ${c2x} ${c2y}, ${p2[0]} ${p2[1]}`;
  }
  return d;
}
function drawSpark(svg){
  const key=svg.dataset.spark,data=sparkData[key];
  if(!Array.isArray(data)||data.length<2||data.some(value=>!Number.isFinite(Number(value)))){
    svg.innerHTML='';return;
  }
  const w=svg.clientWidth||78,h=svg.clientHeight||30,pad=2;
  const min=Math.min(...data),max=Math.max(...data),range=max-min||1;
  const pts=data.map((v,i)=>[pad+i*(w-2*pad)/(data.length-1),h-pad-((v-min)/range)*(h-2*pad)]);
  const rising=data[data.length-1]>=data[0];
  const color=key.startsWith('q')?(rising?'#ff4d6a':'#00d68f'):
              (key==='c3'?'#ff4d6a':'#22d3ee');
  const id='g_'+key;
  const path=smoothPath(pts);
  svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
  svg.innerHTML=`<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".28"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>
    <path d="${path} L ${pts[pts.length-1][0]} ${h} L ${pts[0][0]} ${h} Z" fill="url(#${id})"/>
    <path d="${path}" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round"/>`;
}
document.querySelectorAll('[data-spark]').forEach(drawSpark);

/* ===== 净值曲线 ===== */
const nvSets={};
function showChartEmpty(svg,message='暂无图表数据'){
  if(!svg)return;
  const W=svg.clientWidth||700,H=svg.clientHeight||238;
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);
  svg.innerHTML=`<text x="${W/2}" y="${H/2}" fill="#5d6d88" font-size="12" text-anchor="middle">${message}</text>`;
}
function drawNV(range){
  const svg=document.getElementById('nvChart');const data=nvSets[range];
  if(!data||!Array.isArray(data.x)||data.x.length<2||!Array.isArray(data.a)||
     !Array.isArray(data.b)||data.a.length!==data.x.length||data.b.length!==data.x.length||
     [...data.a,...data.b].some(value=>!Number.isFinite(Number(value)))){
    showChartEmpty(svg);return;
  }
  const W=svg.clientWidth||700,H=svg.clientHeight||238;
  const ml=44,mr=12,mt=12,mb=26;
  const all=[...data.a,...data.b],min=Math.min(...all)-0.3,max=Math.max(...all)+0.3,rg=max-min;
  const X=i=>ml+i*(W-ml-mr)/(data.x.length-1);
  const Y=v=>mt+(max-v)/rg*(H-mt-mb);
  const pa=data.a.map((v,i)=>[X(i),Y(v)]),pb=data.b.map((v,i)=>[X(i),Y(v)]);
  let grid='';
  for(let k=0;k<=4;k++){
    const y=mt+k*(H-mt-mb)/4,val=(max-k*rg/4).toFixed(1);
    grid+=`<line x1="${ml}" y1="${y}" x2="${W-mr}" y2="${y}" stroke="#1e2b44" stroke-dasharray="3 4"/>
      <text x="${ml-8}" y="${y+4}" fill="#5d6d88" font-size="10" text-anchor="end" font-family="monospace">${val}</text>`;
  }
  let xlab='';
  data.x.forEach((t,i)=>{xlab+=`<text x="${X(i)}" y="${H-6}" fill="#5d6d88" font-size="10" text-anchor="middle" font-family="monospace">${escapeHtml(t)}</text>`});
  const ap=smoothPath(pa),bp=smoothPath(pb);
  const last=pa[pa.length-1];
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);
  svg.innerHTML=`<defs>
      <linearGradient id="nvfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#22d3ee" stop-opacity=".28"/><stop offset="1" stop-color="#22d3ee" stop-opacity="0"/></linearGradient>
      <filter id="glow"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    </defs>
    ${grid}${xlab}
    <path d="${ap} L ${last[0]} ${H-mb} L ${ml} ${H-mb} Z" fill="url(#nvfill)"/>
    <path d="${bp}" fill="none" stroke="#4a5a78" stroke-width="1.6" stroke-dasharray="5 4"/>
    <path d="${ap}" fill="none" stroke="#22d3ee" stroke-width="2.4" stroke-linecap="round" filter="url(#glow)"/>
    <circle cx="${last[0]}" cy="${last[1]}" r="4.5" fill="#22d3ee" stroke="#0b1020" stroke-width="2"/>
    <g id="nvHover" style="display:none"><line id="nvLine" y1="${mt}" y2="${H-mb}" stroke="#22d3ee" stroke-opacity=".4" stroke-dasharray="3 3"/><circle id="nvDot" r="4" fill="#22d3ee" stroke="#0b1020" stroke-width="2"/></g>
    <rect id="nvHit" x="${ml}" y="${mt}" width="${W-ml-mr}" height="${H-mt-mb}" fill="transparent"/>`;
  const hit=document.getElementById('nvHit'),hover=document.getElementById('nvHover'),line=document.getElementById('nvLine'),dot=document.getElementById('nvDot');
  let tip=document.getElementById('nvTip');
  if(!tip){tip=document.createElement('div');tip.id='nvTip';tip.style.cssText='position:absolute;pointer-events:none;background:#0b1020;border:1px solid #2a3a5c;border-radius:8px;padding:8px 10px;font-size:11px;color:#93a4c0;box-shadow:0 8px 24px rgba(0,0,0,.4);z-index:9;white-space:nowrap';document.querySelector('.chart-wrap').appendChild(tip)}
  document.querySelector('.chart-wrap').style.position='relative';
  hit.addEventListener('mousemove',e=>{
    const r=svg.getBoundingClientRect();const mx=(e.clientX-r.left)*(W/r.width);
    let i=Math.round((mx-ml)/((W-ml-mr)/(data.x.length-1)));i=Math.max(0,Math.min(data.x.length-1,i));
    hover.style.display='';line.setAttribute('x1',X(i));line.setAttribute('x2',X(i));dot.setAttribute('cx',X(i));dot.setAttribute('cy',Y(data.a[i]));
    tip.style.display='block';
    tip.innerHTML=`<b style="color:#eaf1fb;font-family:monospace">${escapeHtml(data.x[i])}</b><br>策略净值 <b style="color:#ff4d6a">${data.a[i].toFixed(2)}</b><br>沪深300 <b style="color:#93a4c0">${data.b[i].toFixed(2)}</b>`;
    const px=(e.clientX-r.left)+14,py=(e.clientY-r.top)-10;
    tip.style.left=Math.min(px,r.width-120)+'px';tip.style.top=py+'px';
  });
  hit.addEventListener('mouseleave',()=>{hover.style.display='none';tip.style.display='none'});
}

/* ===== 通用折线图（行情分时 / 回测净值） ===== */
function drawGenericChart(svgId,opt){
  const svg=document.getElementById(svgId);if(!svg)return;
  if(opt.labels.length<2||!opt.series.length||
     opt.series.some(series=>series.data.length!==opt.labels.length||
       series.data.some(value=>!Number.isFinite(Number(value))))){
    showChartEmpty(svg);return;
  }
  const W=svg.clientWidth||700,H=svg.clientHeight||238;
  const ml=46,mr=12,mt=12,mb=26;
  const all=opt.series.flatMap(s=>s.data),min=Math.min(...all),max=Math.max(...all),rg=(max-min)||1;
  const X=i=>ml+i*(W-ml-mr)/(opt.labels.length-1);
  const Y=v=>mt+(max-v)/rg*(H-mt-mb);
  let grid='';
  for(let k=0;k<=4;k++){
    const y=mt+k*(H-mt-mb)/4,val=(max-k*rg/4).toFixed(opt.dec||1);
    grid+=`<line x1="${ml}" y1="${y}" x2="${W-mr}" y2="${y}" stroke="#1e2b44" stroke-dasharray="3 4"/><text x="${ml-8}" y="${y+4}" fill="#5d6d88" font-size="10" text-anchor="end" font-family="monospace">${val}</text>`;
  }
  let xlab='';const step=Math.ceil(opt.labels.length/8);
  opt.labels.forEach((t,i)=>{if(i%step===0||i===opt.labels.length-1)xlab+=`<text x="${X(i)}" y="${H-6}" fill="#5d6d88" font-size="10" text-anchor="middle" font-family="monospace">${escapeHtml(t)}</text>`});
  let paths='';
  opt.series.forEach((s,si)=>{
    const pts=s.data.map((v,i)=>[X(i),Y(v)]);const p=smoothPath(pts);
    if(s.fill)paths+=`<path d="${p} L ${pts[pts.length-1][0]} ${H-mb} L ${ml} ${H-mb} Z" fill="url(#gf${svgId}${si})"/>`;
    paths+=`<defs><linearGradient id="gf${svgId}${si}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${s.color}" stop-opacity=".26"/><stop offset="1" stop-color="${s.color}" stop-opacity="0"/></linearGradient></defs>`;
    paths+=`<path d="${p}" fill="none" stroke="${s.color}" stroke-width="${s.w||2}" ${s.dash?`stroke-dasharray="${s.dash}"`:''} stroke-linecap="round"/>`;
  });
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);
  svg.innerHTML=grid+xlab+paths;
}
let marketChartPoints=[];
let selectedMarketPeriod='分时';
let backtestChartOptions={
  labels:[],
  dec:2,
  series:[
    {data:[],color:'#22d3ee',fill:true,w:2.4},
    {data:[],color:'#4a5a78',w:1.6,dash:'5 4'}
  ]
};
function renderMarketChart(period=selectedMarketPeriod){
  selectedMarketPeriod=period;
  const points=marketChartPoints.filter(point=>point.period===period);
  drawGenericChart('mktChart',{
    labels:points.map(point=>point.time),
    dec:2,
    series:[
      {data:points.map(point=>Number(point.price)),color:'#22d3ee',fill:true,w:2.4},
      {data:points.map(point=>Number(point.average_price)),color:'#6d7cff',w:1.5,dash:'5 4'}
    ]
  });
}

/* ===== 资产配置环形图 ===== */
function drawDonut(){
  const svg=document.getElementById('allocDonut');if(!svg)return;
  const segs=(window.assetAllocationData||[]).map(item=>[
    item.color,Number(item.weight_pct)
  ]);
  if(!segs.length){svg.innerHTML='';return;}
  let acc=25;const R=15.9155,C=100;
  let html=`<circle cx="21" cy="21" r="${R}" fill="none" stroke="rgba(255,255,255,.05)" stroke-width="7"/>`;
  segs.forEach(([c,v])=>{
    const gap=0.8,len=Math.max(0,C*v/100-gap);
    html+=`<circle cx="21" cy="21" r="${R}" fill="none" stroke="${c}" stroke-width="7" stroke-dasharray="${len} ${C-len}" stroke-dashoffset="${-acc}" transform="rotate(-90 21 21)"/>`;
    acc+=C*v/100;
  });
  html+=`<text x="21" y="20.8" text-anchor="middle" fill="#eaf1fb" font-size="4.6" font-weight="600" font-family="monospace">100%</text><text x="21" y="24.5" text-anchor="middle" fill="#5d6d88" font-size="2.6">资产配置</text>`;
  svg.innerHTML=html;
}

/* ===== 页面导航 ===== */
const pageNames={dashboard:'交易总览',market:'行情监控',positions:'持仓管理',strategy:'策略中心',backtest:'回测系统',data:'数据中心',risk:'风控监控',logs:'系统日志',settings:'系统设置'};
const navOrder=['dashboard','market','positions','strategy','backtest','data','risk','logs','settings'];
function showPage(key){
  document.querySelectorAll('.page').forEach(p=>p.classList.toggle('active',p.dataset.page===key));
  const idx=navOrder.indexOf(key);
  document.querySelectorAll('[data-nav]').forEach((n,i)=>n.classList.toggle('active',i===idx));
  document.querySelector('.crumb').innerHTML=`<span>工作台</span><span class="sep">/</span><b>${pageNames[key]||''}</b>`;
  document.querySelector('.content').scrollTop=0;
  requestAnimationFrame(()=>{
    document.querySelectorAll('.page.active [data-spark]').forEach(drawSpark);
    if(key==='market')renderMarketChart();
    if(key==='positions')drawDonut();
    if(key==='backtest')drawGenericChart('btChart',backtestChartOptions);
    if(key==='dashboard')drawNV(document.querySelector('#nvRange button.active').textContent);
  });
}
document.querySelectorAll('[data-nav]').forEach((n,i)=>n.addEventListener('click',()=>showPage(navOrder[i])));
showPage('dashboard');

/* ===== 通用分段按钮 ===== */
document.querySelectorAll('.seg,.range-tabs').forEach(seg=>seg.addEventListener('click',e=>{
  if(e.target.tagName!=='BUTTON')return;
  seg.querySelectorAll('button').forEach(b=>b.classList.remove('active'));e.target.classList.add('active');
  if(seg.id==='nvRange')drawNV(e.target.textContent);
  if(seg.id==='mktChartRange')renderMarketChart(e.target.textContent);
}));

/* ===== 开关 / 设置导航 ===== */
document.querySelectorAll('[data-switch]').forEach(s=>s.addEventListener('click',()=>toast('当前为只读数据界面，设置未修改')));
document.querySelectorAll('[data-set]').forEach(n=>n.addEventListener('click',()=>{
  document.querySelectorAll('[data-set]').forEach(x=>x.classList.remove('active'));n.classList.add('active');
}));

/* ===== 刷新 / 动作反馈 ===== */
document.querySelectorAll('[id^="refreshBtn"]').forEach(btn=>btn.addEventListener('click',function(){
  const s=this.querySelector('svg');if(s){s.classList.add('spin');setTimeout(()=>s.classList.remove('spin'),1000);}
  loadWorkspace();
}));
function toast(msg){
  let t=document.getElementById('toast');
  if(!t){t=document.createElement('div');t.id='toast';t.style.cssText='position:fixed;bottom:28px;left:50%;transform:translateX(-50%);background:#111a2c;border:1px solid #2a3a5c;color:#eaf1fb;padding:11px 20px;border-radius:9px;font-size:12px;z-index:999;box-shadow:0 10px 30px rgba(0,0,0,.5)';document.body.appendChild(t);}
  t.textContent=msg;t.style.display='block';clearTimeout(window.__tt);window.__tt=setTimeout(()=>t.style.display='none',2000);
}
['runBacktest','saveSettings'].forEach(id=>{const el=document.getElementById(id);if(el)el.addEventListener('click',()=>toast('当前为只读数据界面，未提交任何操作'));});

window.addEventListener('resize',()=>{
  const activePage=document.querySelector('.page.active');
  if(!activePage)return;
  const key=activePage.dataset.page;
  document.querySelectorAll('.page.active [data-spark]').forEach(drawSpark);
  if(key==='dashboard')drawNV(document.querySelector('#nvRange button.active').textContent);
  if(key==='market')renderMarketChart();
  if(key==='backtest')drawGenericChart('btChart',backtestChartOptions);
});

/* ===== 数据库工作区数据 ===== */
function escapeHtml(value){
  return String(value ?? '').replace(/[&<>"']/g,char=>({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  })[char]);
}

function setText(element,selector,value){
  const target=element.querySelector(selector);
  if(target)target.textContent=value ?? '';
}

function emptyTableRow(columns,message){
  return `<tr><td colspan="${columns}" class="empty-state">${escapeHtml(message)}</td></tr>`;
}

function setSelectOptions(select,options,value){
  if(!select)return;
  const selected=String(value??'');
  select.replaceChildren(new Option('—',''));
  options.forEach(option=>{
    select.add(new Option(String(option.label),String(option.value)));
  });
  if(selected&&!Array.from(select.options).some(option=>option.value===selected)){
    select.add(new Option(selected,selected));
  }
  select.value=selected;
}

function renderWorkspaceStats(data){
  Object.keys(sparkData).forEach(key=>delete sparkData[key]);
  const stats=data.dashboard_stats;
  const cards=document.querySelectorAll('.page[data-page="dashboard"] .stats .stat');
  ['total_asset','available_cash','holding_pnl','capital_utilization'].forEach((key,index)=>{
    const card=cards[index],item=stats[key];
    if(!card||!item)return;
    setText(card,'.stat-val',item.value);
    setText(card,'.chg',item.change);
    setText(card,'.stat-note',item.subtitle);
    const change=card.querySelector('.chg');
    if(change)change.className=`chg ${item.change_type}`;
  });
  const account=data.active_account;
  const accountInfo=document.querySelector('.acct-info');
  if(accountInfo){
    setText(accountInfo,'b',account.name);
    setText(accountInfo,'span',account.strategy_name);
  }
  const performance=data.net_value_summary;
  const performanceValues=[
    performance.cumulative_return_pct,
    performance.annualized_return_pct,
    performance.sharpe_ratio,
    performance.max_drawdown_pct,
    performance.win_rate_pct
  ];
  document.querySelectorAll('.page[data-page="dashboard"] .nv-stats .nv-stat b')
    .forEach((element,index)=>{
      if(performanceValues[index]!==undefined){
        const suffix=index===2?'': '%';
        element.textContent=`${Number(performanceValues[index]).toFixed(2)}${suffix}`;
      }
    });
  const sparkKeyByStat={
    total_asset:'c1',
    available_cash:'c2',
    holding_pnl:'c3',
    capital_utilization:'c4'
  };
  Object.entries(data.dashboard_sparklines).forEach(([key,values])=>{
    const sparkKey=sparkKeyByStat[key]||key;
    if(Array.isArray(values))sparkData[sparkKey]=values.map(Number);
  });
  document.querySelectorAll('.page[data-page="dashboard"] .stat [data-spark]')
    .forEach(drawSpark);
}

function renderQuotes(data){
  const quotes=data.market_quotes;
  const detailBySymbol=new Map(data.market_quote_details.map(item=>[item.symbol,item]));
  const rows=quotes.map((quote,index)=>{
    const rising=Number(quote.change_pct)>=0;
    const tone=rising?'up':'down';
    const arrow=rising?'↑':'↓';
    const sparkKey=`q${index+1}`;
    const sparkline=detailBySymbol.get(quote.symbol)?.sparkline;
    if(Array.isArray(sparkline)&&sparkline.length)sparkData[sparkKey]=sparkline.map(Number);
    else delete sparkData[sparkKey];
    return `<div class="quote">${quote.has_alert?'<i class="alert"></i>':''}
      <div class="q-l"><div class="q-name">${escapeHtml(quote.name)}</div>
      <div class="q-code">${escapeHtml(quote.symbol)}</div></div>
      <svg class="q-spark" data-spark="${sparkKey}"></svg>
      <div class="q-r"><div class="q-price">${Number(quote.price).toFixed(2)}</div>
      <div class="q-pct ${tone}">${Number(quote.change_pct).toFixed(2)}%</div></div>
      <div class="q-badge ${rising?'u':'d'}">${arrow} ${Number(quote.change_pct).toFixed(2)}%</div>
    </div>`;
  }).join('')||'<div class="empty-state">暂无自选行情数据</div>';
  document.querySelectorAll('.page[data-page="dashboard"] .quotes').forEach(node=>{
    node.innerHTML=rows;
  });
  document.querySelectorAll('.quote-count').forEach(node=>{
    node.textContent=quotes.length?`${quotes.length} 个标的`:'暂无数据';
  });
  const marketTable=document.querySelector('.page[data-page="market"] .panel:last-child tbody');
  if(marketTable){
    marketTable.innerHTML=quotes.length?quotes.map((quote,index)=>{
      const details=detailBySymbol.get(quote.symbol)||{};
      const sparkKey=`q${index+1}`;
      return `<tr>
      <td class="code">${escapeHtml(quote.symbol)}</td><td class="nm">${escapeHtml(quote.name)}</td>
      <td class="r mono">${Number(quote.price).toFixed(2)}</td>
      <td class="r mono">${Number(quote.change).toFixed(2)}</td>
      <td class="r mono">${Number(quote.change_pct).toFixed(2)}%</td>
      <td class="r mono">${escapeHtml(quote.volume)}</td>
      <td class="r mono">${details.amount===null||details.amount===undefined?'—':Number(details.amount).toLocaleString()}</td>
      <td class="r mono">${details.turnover_pct===null||details.turnover_pct===undefined?'—':`${Number(details.turnover_pct).toFixed(2)}%`}</td>
      <td class="r mono">${details.amplitude_pct===null||details.amplitude_pct===undefined?'—':`${Number(details.amplitude_pct).toFixed(2)}%`}</td>
      <td><svg class="q-spark" data-spark="${sparkKey}"></svg></td></tr>`;
    }).join(''):emptyTableRow(10,'暂无自选行情数据');
  }
}

function renderPositions(data){
  const positions=data.position_list;
  document.querySelectorAll('.position-count').forEach(node=>{
  node.textContent=`${positions.length} 个标的`;
  });
  const sortedUpdates=positions.map(position=>position.updated_at).filter(Boolean).sort();
  const updatedAt=sortedUpdates[sortedUpdates.length-1];
  document.querySelectorAll('.position-updated').forEach(node=>{
    node.textContent=updatedAt?`最近更新 ${updatedAt}`:'暂无持仓更新时间';
  });
  document.querySelectorAll('.page[data-page="dashboard"] .panel').forEach(panel=>{
    if(!panel.querySelector('.p-title')?.textContent.includes('当前持仓'))return;
    const body=panel.querySelector('tbody');
    if(body)body.innerHTML=positions.length?positions.map(position=>`<tr>
      <td class="code">${escapeHtml(position.symbol)}</td><td class="nm">${escapeHtml(position.name)}</td>
      <td class="r mono">${Number(position.quantity).toLocaleString()}</td>
      <td class="r mono">${Number(position.avg_price).toFixed(2)}</td>
      <td class="r mono">${Number(position.current_price).toFixed(2)}</td>
      <td class="r"><div class="pnl-a ${Number(position.unrealized_pnl)>=0?'up':'down'}">${Number(position.unrealized_pnl).toLocaleString(undefined,{minimumFractionDigits:2})}</div>
      <div class="pnl-p">${Number(position.unrealized_pnl_pct).toFixed(2)}%</div></td>
      <td class="r mono">${Number(position.market_value).toLocaleString()}</td>
      <td><div class="wbar"><div class="wtrack"><div class="wfill" style="width:${Math.min(Number(position.weight_pct),100)}%"></div></div><span class="wpct">${Number(position.weight_pct).toFixed(1)}%</span></div></td>
    </tr>`).join(''):emptyTableRow(8,'暂无持仓数据');
  });
  const positionsPage=document.querySelector('.page[data-page="positions"]');
  if(positionsPage){
    const body=positionsPage.querySelector('.panel:last-child tbody');
    if(body)body.innerHTML=positions.length?positions.map(position=>`<tr>
      <td class="code">${escapeHtml(position.symbol)}</td><td class="nm">${escapeHtml(position.name)}</td>
      <td class="r mono">${Number(position.quantity).toLocaleString()}</td><td class="r mono">${Number(position.avg_price).toFixed(2)}</td>
      <td class="r mono">${Number(position.current_price).toFixed(2)}</td><td class="r mono">${Number(position.market_value).toLocaleString()}</td>
      <td class="r mono ${Number(position.unrealized_pnl)>=0?'up':'down'}">${Number(position.unrealized_pnl).toLocaleString()}</td>
      <td class="r mono">${Number(position.unrealized_pnl_pct).toFixed(2)}%</td><td class="r mono">${Number(position.weight_pct).toFixed(1)}%</td>
      <td class="r">—</td></tr>`).join(''):emptyTableRow(10,'暂无持仓数据');
    const allocation=data.asset_allocation;
    window.assetAllocationData=allocation;
    const legend=positionsPage.querySelector('.donut-legend');
    if(legend)legend.innerHTML=allocation.length?allocation.map(item=>`<div class="dl-item"><i style="background:${escapeHtml(item.color)}"></i><span>${escapeHtml(item.label)}</span><b>${Number(item.weight_pct).toFixed(1)}%</b></div>`).join(''):'<div class="empty-state">暂无资产配置数据</div>';
    drawDonut();
    const summary=data.position_summary;
    const stats=positionsPage.querySelectorAll('.stats .stat-val');
    if(stats.length>=4){
      stats[0].textContent=`¥${Number(summary.market_value).toLocaleString()}`;
      stats[1].textContent=`¥${Number(summary.unrealized_pnl).toLocaleString()}`;
      stats[2].textContent=`¥${Number(summary.today_pnl).toLocaleString()}`;
      stats[3].textContent=`${Number(summary.largest_weight_pct).toFixed(1)}%`;
    }
    const distribution=positionsPage.querySelector('.position-distribution');
    if(distribution){
      const maxPnl=Math.max(...positions.map(position=>Math.abs(Number(position.unrealized_pnl))),1);
      distribution.innerHTML=positions.length?positions.map(position=>{
        const pnl=Number(position.unrealized_pnl);
        const width=Math.abs(pnl)/maxPnl*100;
        return `<div class="dist-row"><span class="dist-label">${escapeHtml(position.name)}</span>
          <div class="dist-track"><div class="dist-fill ${pnl>=0?'up':'down'}" style="width:${width}%"></div></div>
          <span class="dist-val ${pnl>=0?'up':'down'}">${pnl.toLocaleString()}</span></div>`;
      }).join(''):'<div class="empty-state">暂无持仓盈亏数据</div>';
    }
    const summaryValues=positionsPage.querySelectorAll('.distribution-summary b');
    [summary.winning_count,summary.losing_count,summary.profit_loss_ratio].forEach((value,index)=>{
      if(summaryValues[index])summaryValues[index].textContent=value===null||value===undefined?'—':String(value);
    });
    setText(positionsPage,'.positions-description',`${data.active_account.name} · ${positions.length} 个持仓标的`);
  }
}

function renderSignals(data){
  const typeIcon={buy:'↑',sell:'↓',warning:'!',info:'i',risk:'✓'};
  const statusClass={executed:'exec',pending:'pend',rejected:'rej',info:'info'};
  const statusLabel={executed:'已执行',pending:'待执行',rejected:'已拒绝',info:'信息'};
  const markup=data.trading_signals.map(signal=>`<div class="sig">
    <div class="sig-ic ${signal.type==='warning'?'warn':escapeHtml(signal.type)}">${typeIcon[signal.type]||'i'}</div>
    <div class="sig-body"><div class="sig-meta"><span class="sig-time">${escapeHtml(signal.time_display)}</span>
    <span class="sig-sym">${escapeHtml(signal.symbol)}</span><span class="sig-tag ${statusClass[signal.status]||'info'}">${statusLabel[signal.status]||escapeHtml(signal.status)}</span></div>
    <div class="sig-msg">${escapeHtml(signal.message)}${signal.strategy_source?` · ${escapeHtml(signal.strategy_source)}`:''}</div></div></div>`).join('');
  const target=document.querySelector('.page[data-page="dashboard"] .signals');
  if(target)target.innerHTML=markup||'<div class="empty-state">暂无交易信号</div>';
}

function renderRisk(data){
  const metrics=data.risk_metrics;
  const riskSummary=data.risk_summary;
  const hasMetrics=metrics.length>0;
  const statusLabels={safe:'安全',warning:'预警',danger:'超限'};
  const riskList=metrics.map(metric=>{
    const tone=metric.status==='safe'?'safe':metric.status==='warning'?'warn':'danger';
    const usage=Math.max(0,Math.min(Number(metric.usage_pct),100));
    return `<div class="rmetric"><div class="r-top"><span class="r-name">${escapeHtml(metric.name)}</span>
      <span class="r-val"><span class="tag ${tone==='safe'?'dot-ok':tone==='warn'?'dot-warn':'dot-err'}">${statusLabels[metric.status]||escapeHtml(metric.status)}</span>
      ${Number(metric.current_value).toFixed(2)}<em> / ${Number(metric.limit_value).toFixed(2)}</em></span></div>
      <div class="rtrack"><div class="rfill ${tone}" style="width:${usage}%"></div></div></div>`;
  }).join('')||'<div class="empty-state">暂无风险指标</div>';
  document.querySelectorAll('.page[data-page="dashboard"] .risk-body').forEach(node=>{
    const summary=node.querySelector('.score-row');
    if(summary){
      const score=Math.max(0,Math.min(Number(riskSummary.overall_score),100));
      setText(summary,'.gauge-val b',hasMetrics?String(riskSummary.overall_score):'—');
      setText(summary,'.score-info b',!hasMetrics?'暂无风控指标':riskSummary.danger_count?'存在超限项':riskSummary.warning_count?'存在预警项':'风险指标正常');
      setText(summary,'.score-info p',hasMetrics?`${metrics.length} 项风险指标 · 今日拦截 ${riskSummary.blocked_today} 次`:'—');
      setText(summary,'.mini-tags',`${riskSummary.normal_count} 正常 · ${riskSummary.warning_count} 预警 · ${riskSummary.danger_count} 超限`);
      const gauge=summary.querySelector('.dashboard-risk-gauge');
      if(gauge)gauge.setAttribute('stroke-dashoffset',String(100-score));
    }
    const list=node.querySelector('.risk-metric-list');
    if(list)list.innerHTML=riskList;
  });
  const riskPage=document.querySelector('.page[data-page="risk"]');
  if(riskPage){
    setText(riskPage,'.gauge-big .gv b',hasMetrics?riskSummary.overall_score:'—');
    const score=Math.max(0,Math.min(Number(riskSummary.overall_score),100));
    const gauge=riskPage.querySelector('.gauge-big circle[stroke-linecap]');
    if(gauge)gauge.setAttribute('stroke-dashoffset',String(hasMetrics?440*(1-score/100):440));
    setText(riskPage,'.risk-status-text',!hasMetrics?'暂无风险指标':riskSummary.danger_count?'存在风险项':riskSummary.warning_count?'存在风险预警':'风控状态良好');
    setText(riskPage,'.risk-description',hasMetrics?`${metrics.length} 项风险指标 · ${riskSummary.normal_count} 项正常、${riskSummary.warning_count} 项预警、${riskSummary.danger_count} 项超限。今日拦截 ${riskSummary.blocked_today} 次。`:'当前无风险指标数据。');
    setText(riskPage,'.risk-normal-count',riskSummary.normal_count);
    setText(riskPage,'.risk-warning-count',riskSummary.warning_count);
    setText(riskPage,'.risk-danger-count',riskSummary.danger_count);
    const riskStats=riskPage.querySelectorAll('.risk-stats .risk-stat b');
    [riskSummary.blocked_today,riskSummary.active_alerts].forEach((value,index)=>{
      if(riskStats[index])riskStats[index].textContent=String(value);
    });
    const dailyDrawdown=metrics.find(metric=>metric.name==='单日回撤');
    const totalExposure=metrics.find(metric=>metric.name==='总仓比例');
    if(dailyDrawdown&&riskStats[2]){
      riskStats[2].textContent=`${Number(dailyDrawdown.current_value).toFixed(1)}%`;
    }
    if(totalExposure&&riskStats[3]){
      riskStats[3].textContent=`${Number(totalExposure.current_value).toFixed(1)}%`;
    }
    const metricContainer=riskPage.querySelector('.risk-metric-list');
    if(metricContainer)metricContainer.innerHTML=riskList;
    const events=data.risk_events;
    setText(riskPage,'.risk-event-count',`${events.length} 条`);
    const eventPanel=[...riskPage.querySelectorAll('.panel')].find(panel=>panel.querySelector('.p-title')?.textContent.includes('风控事件'));
    if(eventPanel){
      const eventList=eventPanel.querySelector('.signals');
      if(eventList)eventList.innerHTML=events.length?events.map(event=>`<div class="sig"><div class="sig-ic ${event.level==='danger'?'sell':event.level==='warning'?'warn':'info'}">${event.level==='danger'?'⊘':event.level==='warning'?'!':'i'}</div><div class="sig-body">
        <div class="sig-meta"><span class="sig-time">${escapeHtml(event.timestamp)}</span><span class="sig-tag ${event.level==='danger'?'rej':event.level==='warning'?'pend':'info'}">${escapeHtml(event.status)}</span></div>
        <div class="sig-msg">${escapeHtml(event.message)}</div></div></div>`).join(''):'<div class="empty-state">暂无风控事件</div>';
    }
    const ruleTable=riskPage.querySelector('.panel:last-child tbody');
    const rules=data.risk_rules;
    setText(riskPage,'.risk-rule-count',`${rules.filter(rule=>rule.is_enabled).length} / ${rules.length} 条启用`);
    if(ruleTable)ruleTable.innerHTML=rules.length?rules.map(rule=>`<tr><td class="nm">${escapeHtml(rule.name)}</td>
      <td class="log-mod">${escapeHtml(rule.scope)}</td><td class="mono">${escapeHtml(rule.threshold)}</td>
      <td>${escapeHtml(rule.action)}</td><td><span class="tag ${rule.is_enabled?'dot-ok':''}">${rule.is_enabled?'已启用':'已停用'}</span></td>
      <td class="r mono">${Number(rule.trigger_count_today)}</td></tr>`).join(''):emptyTableRow(6,'暂无风控规则');
  }
}

function renderMarket(data){
  const indices=data.market_indices;
  const cards=document.querySelector('.page[data-page="market"] .idx-grid');
  if(cards)cards.innerHTML=indices.length?indices.map((index,indexNumber)=>{
    const sparkKey=`i${indexNumber+1}`;
    if(Array.isArray(index.sparkline))sparkData[sparkKey]=index.sparkline.map(Number);
    else delete sparkData[sparkKey];
    return `<div class="panel idx-card ${Number(index.change_pct)>=0?'u':'d'}">
    <div class="idx-name"><i></i>${escapeHtml(index.name)}</div>
    <div class="idx-val">${Number(index.value).toLocaleString(undefined,{minimumFractionDigits:2})}</div>
    <div class="idx-meta"><div class="idx-chg">${Number(index.change).toFixed(2)} ${Number(index.change_pct).toFixed(2)}%</div>
    <svg class="idx-spark" data-spark="${sparkKey}"></svg>
    <span class="td-muted">${escapeHtml(index.symbol)}</span></div>
  </div>`;
  }).join(''):'<div class="empty-state">暂无指数行情数据</div>';
  const primaryIndex=indices[0];
  if(primaryIndex){
    const chartPanel=document.querySelector('.page[data-page="market"] .row-main > .panel');
    if(chartPanel){
      setText(chartPanel,'.p-title',`${primaryIndex.name} · 分时`);
      setText(chartPanel,'.p-sub',`${primaryIndex.symbol} · 成交量 ${primaryIndex.volume}`);
      setText(chartPanel,'.chart-legend span:last-child',`昨收 ${Number(primaryIndex.previous_close).toFixed(2)}`);
    }
  }
  const breadth=data.market_breadth;
  const breadthPanel=document.querySelector('.page[data-page="market"] .breadth');
  if(breadthPanel){
    const total=Number(breadth.total_count);
    const up=Number(breadth.advancing_count),flat=Number(breadth.unchanged_count),down=Number(breadth.declining_count);
    setText(document,'.breadth-count',total?`${total.toLocaleString()} 只标的`:'暂无数据');
    breadthPanel.querySelector('.breadth-top b').textContent=total?`${up.toLocaleString()} / ${down.toLocaleString()}`:'—';
    breadthPanel.querySelector('.breadth-bar').innerHTML=total?`<i class="bu" style="width:${up/total*100}%"></i><i class="bn" style="width:${flat/total*100}%"></i><i class="bd" style="width:${down/total*100}%"></i>`:'';
    breadthPanel.querySelector('.breadth-legend').innerHTML=total?`<span>上涨 ${up.toLocaleString()}</span><span>平盘 ${flat.toLocaleString()}</span><span>下跌 ${down.toLocaleString()}</span>`:'<span class="empty-state">暂无市场宽度数据</span>';
  }
  const sectors=document.querySelector('.page[data-page="market"] .sector-list');
  if(sectors)sectors.innerHTML=data.market_sectors.length?data.market_sectors.map(sector=>{
    const change=Number(sector.change_pct),tone=change>=0?'u':'d';
    return `<div class="sector"><span class="sector-name">${escapeHtml(sector.name)}</span>
      <div class="sector-track"><div class="sector-fill ${tone}" style="width:${Math.min(Math.abs(change)*10,50)}%"></div></div>
      <span class="sector-pct ${change>=0?'up':'down'}">${change>=0?'+':''}${change.toFixed(2)}%</span></div>`;
  }).join(''):'<div class="empty-state">暂无板块数据</div>';
  setText(document,'.sector-count',`${data.market_sectors.length} 个板块`);
  marketChartPoints=data.market_chart_points;
  renderMarketChart();
}

function renderStrategies(data){
  const summary=data.strategy_summary;
  const cards=document.querySelector('.page[data-page="strategy"] .strat-grid');
  if(cards)cards.innerHTML=data.strategy_list.length?data.strategy_list.map(strategy=>`<div class="panel strat-card">
    <div class="strat-head"><div><div class="strat-name">${escapeHtml(strategy.name)}
    <span class="pill ${strategy.is_running?'run':'stop'}">${strategy.is_running?'运行中':'已暂停'}</span></div>
    <div class="strat-type">${escapeHtml(strategy.strategy_type)}</div></div>
    <div class="switch ${strategy.is_running?'on':''}" aria-label="策略运行状态"></div></div>
    <div class="strat-metrics"><div class="strat-metric"><span>累计收益</span><b class="${Number(strategy.cumulative_return_pct)>=0?'up':'down'}">${Number(strategy.cumulative_return_pct).toFixed(2)}%</b></div>
    <div class="strat-metric"><span>夏普比率</span><b>${Number(strategy.sharpe_ratio).toFixed(2)}</b></div>
    <div class="strat-metric"><span>最大回撤</span><b>${Number(strategy.max_drawdown_pct).toFixed(2)}%</b></div></div>
    <div class="strat-foot"><span class="sig-count">今日信号 <b>${Number(strategy.today_signal_count)}</b></span></div></div>`).join(''):'<div class="empty-state">暂无策略数据</div>';
  const values=document.querySelectorAll('.page[data-page="strategy"] .stats .stat-val');
  if(values.length>=4){
    values[0].textContent=`${summary.running_count} / ${summary.total_count}`;
    values[1].textContent=summary.today_signal_count;
    values[2].textContent=`${Number(summary.cumulative_return_pct).toFixed(2)}%`;
    values[3].textContent=Number(summary.average_sharpe_ratio).toFixed(2);
  }
}

function renderBacktest(data){
  const summary=data.backtest_summary;
  const values=document.querySelectorAll('.page[data-page="backtest"] .metric-grid .metric-box b');
  const hasTrades=data.backtest_trades.length>0;
  const summaryValues=hasTrades?[
    `${Number(summary.cumulative_return_pct).toFixed(2)}%`,
    `${Number(summary.annualized_return_pct).toFixed(2)}%`,
    Number(summary.sharpe_ratio).toFixed(2),
    `${Number(summary.max_drawdown_pct).toFixed(2)}%`,
    `${Number(summary.win_rate_pct).toFixed(2)}%`,
    Number(summary.trade_count).toLocaleString()
  ]:Array(6).fill('—');
  values.forEach((element,index)=>{if(summaryValues[index]!==undefined)element.textContent=summaryValues[index];});
  const table=document.querySelector('.page[data-page="backtest"] .panel:last-child tbody');
  if(table)table.innerHTML=data.backtest_trades.length?data.backtest_trades.map(trade=>`<tr><td>${escapeHtml(trade.trade_date)}</td>
    <td class="code">${escapeHtml(trade.symbol)}</td><td>${escapeHtml(trade.name)}</td><td>${escapeHtml(trade.side)}</td>
    <td class="r mono">${Number(trade.price).toFixed(2)}</td><td class="r mono">${Number(trade.quantity).toLocaleString()}</td>
    <td class="r mono">${Number(trade.amount).toLocaleString()}</td><td class="r mono">${Number(trade.commission).toFixed(2)}</td>
    <td class="r mono">${Number(trade.pnl).toLocaleString()}</td></tr>`).join(''):emptyTableRow(9,'暂无回测成交数据');
  const config=data.backtest_config;
  const form=document.querySelector('.page[data-page="backtest"] .bt-layout .form-body');
  if(form){
    const fields=form.querySelectorAll('.form-input');
    [config.start_date,config.end_date,config.initial_capital,
      config.commission_rate,config.slippage_rate].forEach((value,index)=>{
      if(fields[index])fields[index].value=String(value??'');
    });
    const selects=form.querySelectorAll('.form-select');
    const strategyOptions=data.strategy_list.map(strategy=>({value:strategy.id,label:strategy.name}));
    const benchmarkOptions=data.market_indices.map(index=>({value:index.symbol,label:index.name}));
    setSelectOptions(selects[0],strategyOptions,config.strategy_id);
    setSelectOptions(selects[1],[], '');
    setSelectOptions(selects[2],benchmarkOptions,config.benchmark);
    setSelectOptions(selects[3],[],config.rebalance_frequency);
  }
  const dateRange=`${config.start_date||'—'} 至 ${config.end_date||'—'}`;
  const capital=Number(config.initial_capital);
  const hasCapital=config.initial_capital!==null&&config.initial_capital!==undefined&&config.initial_capital!=='';
  setText(document,'.backtest-subtext',`${dateRange} · 初始资金 ${hasCapital&&Number.isFinite(capital)?`¥${capital.toLocaleString()}`:'—'}`);
  setText(document,'.backtest-trade-count',hasTrades?`${Number(summary.trade_count).toLocaleString()} 笔`:'暂无成交');
  const points=data.backtest_net_value_points;
  backtestChartOptions={
    labels:points.map(point=>point.time),
    dec:2,
    series:[
      {data:points.map(point=>Number(point.strategy_value)),color:'#22d3ee',fill:true,w:2.4},
      {data:points.map(point=>Number(point.benchmark_value)),color:'#4a5a78',w:1.6,dash:'5 4'}
    ]
  };
  drawGenericChart('btChart',backtestChartOptions);
  const lastPoint=points[points.length-1];
  const chartValues=document.querySelectorAll('.page[data-page="backtest"] .chart-legend b');
  if(lastPoint){
    [lastPoint.strategy_value,lastPoint.benchmark_value].forEach((value,index)=>{
      if(chartValues[index])chartValues[index].textContent=Number(value).toFixed(4);
    });
  }
}

function renderDataCenter(data){
  const sources=document.querySelector('.page[data-page="data"] .panel tbody');
  if(sources)sources.innerHTML=data.data_sources.length?data.data_sources.map(source=>`<tr><td class="nm">${escapeHtml(source.name)}</td>
    <td class="log-mod">${escapeHtml(source.source_type)}</td><td>${escapeHtml(source.status)}</td>
    <td class="r mono">${source.latency_seconds===null?'—':`${Number(source.latency_seconds).toFixed(1)}s`}</td>
    <td>${escapeHtml(source.last_synced_at)}</td><td class="r">—</td></tr>`).join(''):emptyTableRow(6,'暂无数据源数据');
  const tasks=document.querySelector('.page[data-page="data"] .row-main > .panel:last-child > div[style*="padding:16px"]');
  if(tasks)tasks.innerHTML=data.sync_tasks.length?data.sync_tasks.map(task=>`<div style="margin-bottom:18px">
    <div style="display:flex;justify-content:space-between;margin-bottom:7px"><span>${escapeHtml(task.name)}</span>
    <b class="mono">${Number(task.progress_pct)}%</b></div><div class="prog" style="width:100%"><i style="width:${Math.min(Number(task.progress_pct),100)}%"></i></div>
    <div style="font-size:10.5px;color:var(--text-3);margin-top:6px">${escapeHtml(task.description)}</div></div>`).join(''):'<div class="empty-state">暂无同步任务</div>';
  const quality=document.querySelector('.page[data-page="data"] .panel:last-child tbody');
  if(quality)quality.innerHTML=data.data_quality_checks.length?data.data_quality_checks.map(check=>`<tr><td>${escapeHtml(check.name)}</td>
    <td>${escapeHtml(check.scope)}</td><td class="r mono">${Number(check.sample_count).toLocaleString()}</td>
    <td class="r mono">${Number(check.error_count).toLocaleString()}</td><td class="r mono">${Number(check.pass_rate_pct).toFixed(2)}%</td>
    <td>${escapeHtml(check.status)}</td><td class="r mono">${escapeHtml(check.checked_at)}</td></tr>`).join(''):emptyTableRow(7,'暂无数据质量检查结果');
  const summary=data.data_summary;
  const values=document.querySelectorAll('.page[data-page="data"] .ds-grid .ds-card b');
  [summary.symbol_count,summary.kline_count,`${Number(summary.completeness_pct).toFixed(1)}%`,
    `${Number(summary.average_sync_delay_seconds).toFixed(1)} 秒`].forEach((value,index)=>{
    if(values[index])values[index].textContent=typeof value==='number'?Number(value).toLocaleString():value;
  });
  setText(document,'.data-source-count',`${data.data_sources.length} 个数据源`);
  setText(document,'.data-quality-count',`${data.data_quality_checks.length} 项检查`);
  const activeTasks=data.sync_tasks.filter(task=>['running','active','进行中','运行中'].includes(task.status)).length;
  setText(document,'.sync-task-count',`${activeTasks} 个运行中 · 共 ${data.sync_tasks.length} 项`);
}

function renderLogs(data){
  const rows=document.querySelector('.page[data-page="logs"] .log-table tbody');
  if(rows)rows.innerHTML=data.system_logs.length?data.system_logs.map(log=>{
    const level=log.level==='WARNING'?'WARN':log.level;
    return `<tr><td class="mono">${escapeHtml(log.timestamp)}</td><td><span class="log-level ${escapeHtml(level)}">${escapeHtml(level)}</span></td>
      <td class="log-mod">${escapeHtml(log.module)}</td><td class="log-msg">${escapeHtml(log.message)}</td>
      <td class="log-mod">${escapeHtml(log.error_code)}</td></tr>`;
  }).join(''):emptyTableRow(5,'暂无日志数据');
  const summary=data.log_summary;
  const values=document.querySelectorAll('.page[data-page="logs"] .stats .stat-val');
  [summary.total_count,summary.info_count,summary.warning_count,summary.error_count].forEach((value,index)=>{
    if(values[index])values[index].textContent=Number(value).toLocaleString();
  });
  const percentages=[summary.info_count,summary.warning_count,summary.error_count]
    .map(value=>summary.total_count?`${(Number(value)/Number(summary.total_count)*100).toFixed(1)}%`:'0.0%');
  document.querySelectorAll('.page[data-page="logs"] .stats .chg').forEach((node,index)=>{
    node.textContent=index===0?`最近 1 小时 ${Number(summary.recent_hour_count).toLocaleString()} 条`:percentages[index-1]||'—';
  });
  const moduleSelect=document.querySelector('.page[data-page="logs"] .log-filter select');
  if(moduleSelect){
    const selected=moduleSelect.value;
    const modules=[...new Set(data.system_logs.map(log=>log.module))].sort();
    setSelectOptions(moduleSelect,modules.map(module=>({value:module,label:module})),selected);
  }
  setText(document,'.log-count',`显示 ${data.system_logs.length} 条 / 共 ${Number(summary.total_count).toLocaleString()} 条`);
}

function renderSettings(data){
  const settings=data.system_settings;
  const settingsPage=document.querySelector('.page[data-page="settings"]');
  if(!settingsPage)return;
  const accountPanel=settingsPage.querySelector('.set-layout > div:nth-child(2) > .panel');
  if(accountPanel){
    const accountName=accountPanel.querySelector('.form-input');
    const accountSelects=accountPanel.querySelectorAll('.form-select');
    if(accountName)accountName.value=settings.account_name??'';
    setSelectOptions(accountSelects[0],window.workspaceStrategyOptions||[],settings.strategy_name);
    setSelectOptions(accountSelects[1],window.workspaceIndexOptions||[],settings.benchmark);
    setSelectOptions(accountSelects[2],[],settings.timezone);
  }
  const preferencesPanel=settingsPage.querySelector('.set-layout > div:nth-child(2) > .panel:last-child');
  if(preferencesPanel){
    const commissionInput=preferencesPanel.querySelector('.form-input');
    if(commissionInput)commissionInput.value=settings.commission_rate===null?'':`${settings.commission_rate} ‰`;
    const toggles=preferencesPanel.querySelectorAll('[data-switch]');
    const toggleValues=[
      settings.trade_preferences.simulation_mode,
      settings.trade_preferences.confirm_orders,
      settings.notification_preferences.trading_signals,
      settings.notification_preferences.risk_alerts,
      settings.notification_preferences.daily_report
    ];
    toggles.forEach((toggle,index)=>{
      if(toggleValues[index]!==undefined)toggle.classList.toggle('on',Boolean(toggleValues[index]));
    });
  }
  document.querySelectorAll('.mkt-pill').forEach(pill=>{
    pill.classList.toggle('on',pill.textContent.trim()===settings.default_market);
  });
}

function renderWorkspace(data){
  window.workspaceStrategyOptions=data.strategy_list.map(strategy=>({value:strategy.name,label:strategy.name}));
  window.workspaceIndexOptions=data.market_indices.map(index=>({value:index.name,label:index.name}));
  renderWorkspaceStats(data);
  renderQuotes(data);
  renderPositions(data);
  renderSignals(data);
  renderRisk(data);
  renderMarket(data);
  renderStrategies(data);
  renderBacktest(data);
  renderDataCenter(data);
  renderLogs(data);
  renderSettings(data);
  Object.keys(nvSets).forEach(range=>delete nvSets[range]);
  Object.entries(data.net_value_ranges).forEach(([range,points])=>{
    if(!Array.isArray(points))return;
    nvSets[range]={
      x:points.map(point=>point.time),
      a:points.map(point=>Number(point.value)),
      b:points.map(point=>Number(point.benchmark))
    };
  });
  const selectedRange=document.querySelector('#nvRange button.active')?.textContent||'1D';
  const lastPoint=nvSets[selectedRange];
  const chartValues=document.querySelectorAll('.page[data-page="dashboard"] .chart-legend b');
  if(lastPoint){
    [lastPoint.a[lastPoint.a.length-1],lastPoint.b[lastPoint.b.length-1]]
      .forEach((value,index)=>{
        if(chartValues[index]&&Number.isFinite(value)){
          chartValues[index].textContent=value.toFixed(2);
        }
      });
  }
  drawNV(selectedRange);
  document.querySelectorAll('.page.active [data-spark]').forEach(drawSpark);
  document.documentElement.dataset.workspaceState='ready';
}

async function loadWorkspace(){
  try{
    const levelButton=document.querySelector('#logLevel button.active');
    const moduleSelect=document.querySelector('.page[data-page="logs"] .log-filter select');
    const searchInput=document.querySelector('.page[data-page="logs"] .log-filter input');
    const query=new URLSearchParams();
    if(levelButton&&levelButton.textContent.trim()!=='全部'){
      query.set('log_level',levelButton.textContent.trim());
    }
    if(moduleSelect&&moduleSelect.selectedIndex>0){
      query.set('module',moduleSelect.value||moduleSelect.options[moduleSelect.selectedIndex].text);
    }
    if(searchInput&&searchInput.value.trim())query.set('search',searchInput.value.trim());
    const queryString=query.toString();
    const endpoint=queryString?`/api/v1/workspace/?${queryString}`:'/api/v1/workspace/';
    const response=await fetch(endpoint,{headers:{Accept:'application/json'}});
    if(!response.ok)throw new Error(`工作区数据请求失败（HTTP ${response.status}）`);
    const data=await response.json();
    if(document.documentElement.dataset.workspaceState==='error'){
      window.location.reload();
      return;
    }
    renderWorkspace(data);
  }catch(error){
    document.documentElement.dataset.workspaceState='error';
    const content=document.querySelector('.content');
    if(content)content.innerHTML=`<section class="panel" style="padding:24px" role="alert">
      <h1>工作区数据暂不可用</h1><p>${escapeHtml(error.message)}</p>
      <button class="btn" type="button" onclick="window.location.reload()">重试</button></section>`;
    console.error(error);
  }
}

document.addEventListener('DOMContentLoaded',()=>{
  document.documentElement.dataset.workspaceState='loading';
  loadWorkspace();
  window.setInterval(loadWorkspace,30000);
  document.querySelectorAll('.btn.primary:not(#saveSettings):not(#runBacktest)').forEach(button=>{
    button.addEventListener('click',()=>toast('当前为只读数据界面，未提交任何操作'));
  });
  const moduleSelect=document.querySelector('.page[data-page="logs"] .log-filter select');
  if(moduleSelect)moduleSelect.addEventListener('change',loadWorkspace);
  const logLevel=document.getElementById('logLevel');
  if(logLevel)logLevel.addEventListener('click',event=>{
    const button=event.target.closest('button');
    if(!button)return;
    logLevel.querySelectorAll('button').forEach(item=>item.classList.toggle('active',item===button));
    loadWorkspace();
  });
  const searchInput=document.querySelector('.page[data-page="logs"] .log-filter input');
  let searchTimer;
  if(searchInput)searchInput.addEventListener('input',()=>{
    window.clearTimeout(searchTimer);
    searchTimer=window.setTimeout(loadWorkspace,300);
  });
});
