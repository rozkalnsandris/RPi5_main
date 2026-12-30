// Exercise the actual inline renderer with synthetic aggregates; no network or tracking writes.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const html=fs.readFileSync(path.join(__dirname,"../ops/admin/coloring-pages/index.html"),"utf8");
const script=html.split("<script>")[2].split("</script>")[0];
class Element {
  constructor(){this.value="";this.textContent="";this.children=[];this.hidden=false;this.listeners={};this.attrs={};}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;}
  setAttribute(key,value){this.attrs[key]=value;}
  addEventListener(event,callback){this.listeners[event]=callback;}
}
function harness(route="overview"){
  const nodes={},calls=[],responses={};
  for(const m of html.matchAll(/\b(data-[\w-]+)(?:="([^"]*)")?/g))nodes[`[${m[1]}${m[2]===undefined?"":`="${m[2]}"`}]`]=new Element();
  nodes['[data-stats-sort]'].value="prints";
  const entries=Array.from({length:25},(_,i)=>({id:String(i).padStart(7,"0"),title:i===0?"<img onerror=evil>":"Lapa "+i,category:"tiere",thumb:i===0?"//evil.example/image":"/media/1234567/thumb.webp"}));
  const totals={print_count:76,like_count:2,recent_prints:24,view_count:283,recent_views:151};
  responses['/api/catalog']={entries};
  responses['/api/analytics/overview']={totals,pages:entries.map((e,i)=>({page_id:e.id,print_count:i,like_count:1,recent_prints:i,view_count:i*2,recent_views:i})).concat({page_id:"9999999",print_count:9})};
  responses['/api/analytics/campaigns?days=30']={campaigns:[{campaign:"dortmund-01",landing_count:3,catalog_count:2,detail_count:1,print_count:1}]};
 responses['/api/analytics/uniques']={today:{period_key:"2026-12-30",unique:5},week:{period_key:"2026-W53",unique:9},month:{period_key:"2026-12",unique:12},daily:[{period_key:"2026-12-29",unique:3},{period_key:"2026-12-30",unique:5}]};
  const context={currentRoute:route,window:{},Intl,AbortController,setTimeout,clearTimeout,document:{querySelector(selector){assert.ok(nodes[selector],selector);return nodes[selector];},createElement(){return new Element();}},fetch:async(url,options)=>{calls.push({url,options});assert.ok(Object.hasOwn(responses,url),url);const data=responses[url];return {ok:data!==null,json:async()=>data};}};
  vm.createContext(context);vm.runInContext(script,context);
  const flush=async()=>{for(let i=0;i<25;i++)await Promise.resolve();};
  return {nodes,responses,calls,context,flush,open:page=>context.window.AdminAnalytics.open(page),get:name=>nodes[`[data-${name}]`],refresh:page=>nodes[`[data-${page}-refresh]`].listeners.click()};
}
(async()=>{
 const h=harness();await h.flush();assert.equal(h.calls.length,0,"lazy dashboards");
 await h.open("stats");assert.equal(h.calls.length,4);assert.equal(h.get("stats-uniques-today").textContent,"5");assert.equal(h.get("stats-uniques-week").textContent,"9");assert.equal(h.get("stats-uniques-daily").children.length,2);assert.equal(h.get("stats-uniques-daily").children[0].children[1].textContent,"5");assert.equal(h.get("stats-total-prints").textContent,"76");
 assert.equal(h.get("stats-qr-total").textContent,"–","missing QR capability is not zero");
 assert.equal(h.get("stats-table").children.length,20);assert.match(h.get("stats-status").textContent,/1 stats ID/);
 h.get("stats-load-more").listeners.click();assert.equal(h.get("stats-table").children.length,25);
 h.get("stats-search").value="0000000";h.get("stats-search").listeners.input();
 const row=h.get("stats-table").children[0],link=row.children[0].children[0].children[1];
 assert.equal(link.textContent,"<img onerror=evil>");assert.equal(link.href,"https://ausmalwiese.de/detail.html?id=0000000");assert.equal(link.target,"_blank");
 assert.equal(row.children[0].children[0].children[0].src,"https://ausmalwiese.de/media/0000000/thumb.webp");
 h.get("stats-search").value="";h.get("stats-search").listeners.input();
 h.get("stats-sort").value="title";h.get("stats-sort").listeners.change();assert.equal(h.get("stats-table").children[0].children[0].children[0].children[1].textContent,"<img onerror=evil>");
 h.get("stats-search").value="missing";h.get("stats-search").listeners.input();assert.equal(h.get("stats-table").children.length,0);assert.equal(h.get("stats-table-empty").hidden,false);
 const trafficCallsBefore=h.calls.length;
 await h.open("traffic");
 assert.equal(h.calls.length,trafficCallsBefore,"Statistics renderer does not own Traffic; GoatCounter does");
 assert.ok(!script.includes("/api/analytics/traffic"),"Statistics renderer has no Cloudflare Traffic call");
 assert.ok(!html.includes('data-stats-crawlers'),"crawler UI removed");
 assert.ok(!html.includes('data-traffic-requests'),"HTTP request KPI removed");
 assert.ok(!html.includes('Unique visitors · unavailable'),"unavailable unique visitor KPI removed");
 assert.ok(!html.includes('data-analytics-content="traffic"'),"legacy Cloudflare Traffic container removed");
 h.responses['/api/analytics/campaigns?days=30']=null;await h.refresh("stats");assert.equal(h.get("stats-kita-landing").textContent,"–");
 h.responses['/api/analytics/uniques']=null;await h.refresh("stats");assert.equal(h.get("stats-uniques-today").textContent,"–");assert.equal(h.get("stats-uniques-daily").children.length,0);assert.equal(h.get("stats-uniques-empty").hidden,false);
 h.responses['/api/analytics/overview']=null;await h.refresh("stats");assert.equal(h.nodes['[data-analytics-content="stats"]'].hidden,true);assert.match(h.get("stats-status").textContent,/Could not load/);assert.equal(h.get("stats-refresh").disabled,false);
 assert.ok(h.calls.every(call=>!call.options.method || call.options.method==="GET"));assert.ok(h.calls.every(call=>call.url.startsWith("/api/")));
 assert.ok(!html.includes("Approx. unique visitors"));
 assert.ok(!html.includes("daily unique-IP"));
 assert.ok(!html.includes("data-instagram-30"));
 assert.ok(!html.includes("data-traffic-table"));
 console.log("Admin analytics: Statistics remains aggregate-only and contains no Cloudflare Traffic UI or requests PASS");
})().catch(error=>{console.error(error);process.exitCode=1;});
