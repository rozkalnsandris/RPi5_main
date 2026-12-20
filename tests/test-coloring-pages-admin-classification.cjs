// #1395 source-only complete Catalog classification review regressions (extends #1341).
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const html=fs.readFileSync(path.join(__dirname,"../ops/admin/coloring-pages/index.html"),"utf8");
const mark="<!-- #1341 standalone classification audit; extended coverage review #1395 -->";
assert.equal(html.split(mark).length,2);
const source=html.split(mark)[1].split("<script>")[1].split("</script>")[0];
assert.doesNotMatch(source,/\/api\/catalog\/edit|\/api\/jobs/);
assert.match(source,/\/api\/catalog\/classification\/apply/);
assert.equal((source.match(/method:\s*["']POST/g)||[]).length,2,"approve-save and apply-all POSTs, same endpoint");
assert.doesNotMatch(source,/DRY-RUN only/,"no dry-run approve dialog");
assert.match(html,/id="classificationReview"/);
assert.match(html,/<option value="pending">Not reviewed<\/option>/);
const ids={};
class Node{
 constructor(tag="div"){this.tag=tag;this.children=[];this.textContent="";this.value="";this.hidden=false;this.disabled=false;this.attrs={};this.open=false;this.dataset={}}
 append(...x){this.children.push(...x)}
 appendChild(x){this.append(x)}
 replaceChildren(...x){this.children=x}
 setAttribute(k,v){this.attrs[k]=v}
 click(){if(this.onclick)this.onclick()}
}
for(const x of html.matchAll(/\bid="(classification[A-Za-z]+)"/g))ids[x[1]]=new Node();
const sha=x=>x.repeat(64),c=[{id:"tiere",label:"Tiere"},{id:"lernen",label:"Lernen"},{id:"jahreszeiten",label:"Jahreszeiten & Feste"}],
 t=[{id:"hund",label:"Hund",kind:"evergreen",legacy_terms:["Hunde"]},
    {id:"baum",label:"Baum",kind:"evergreen",legacy_terms:["Bäume"]},
    {id:"weihnachten",label:"Weihnachten",kind:"seasonal",legacy_terms:["Weihnachtsmann"]}],
 l=[{category:"tiere",topic:"hund"},{category:"lernen",topic:"baum"},{category:"jahreszeiten",topic:"weihnachten"}],
 entry=(id,title,category="tiere",topics=[])=>({id,title,category,topics,thumb:"/media/test.png"}),
 entries=[entry("0000001","Hunde"),entry("0000002","Weihnachtsmann"),entry("0000003","Hund und Baum"),
          entry("0000004","Hundert Bilder"),entry("0000005","Hund","tiere",["hund"]),
          entry("0000006","Hund","tiere",["baum"]),
          {...entry("0000007","Ein Baum","lernen",["hund"]),categories:["lernen","tiere"]},
          entry("0000008","Auto"),entry("legacy-auto","Auto")],
 snapshot={catalog:{catalog_sha256:sha("a"),count:entries.length,entries},
 taxonomy:{version:sha("b"),categories:c,topics:t.map(({id,label,kind})=>({id,label,kind}))},
 categories:{enabled:true,revision:4,registry_sha256:sha("c"),categories:c},
 topics:{enabled:true,revision:7,registry_sha256:sha("d"),topics:t},
 links:{enabled:true,revision:9,registry_sha256:sha("e"),category_sha256:sha("c"),topic_sha256:sha("d"),links:l}};
const state={"/api/catalog":snapshot.catalog,"/api/categories":snapshot.taxonomy,"/api/categories/manage":snapshot.categories,
 "/api/topics/manage":snapshot.topics,"/api/category-topics/manage":snapshot.links};
const calls=[],downloadBytes=[],revoked=[],copy=x=>JSON.parse(JSON.stringify(x));
const timers=[];
const ctx={setTimeout:(fn,ms)=>{timers.push({fn,ms});return timers.length},window:{confirm:()=>true},document:{getElementById:k=>ids[k],createElement:k=>new Node(k)},
 Set,Map,Promise,URL:{createObjectURL(b){downloadBytes.push(b.bytes[0]);return "blob:test"},revokeObjectURL(u){revoked.push(u)}},
 Blob:class{constructor(bytes){this.bytes=bytes}},
 adminFetch:async(u,o)=>{calls.push({u,o});assert.equal(u,"/api/catalog/classification/apply");
  if(ctx.failNext){ctx.failNext=false;throw Error("catalog changed; analyze again")}
  const body=JSON.parse(o.body);
  return {status:"applied",changed:body.changes.length,unchanged:0,
   filled_missing_topic:body.changes.length,added_category:1,backup:"catalog-test.json",
   sitemap_status:"refreshed",catalog_sha256:body.source==="apply-all"?sha("f"):body.catalog_sha256};},
 fetch:async(u,o)=>{
  calls.push({u,o});assert.equal(o.method,"GET");assert.equal(o.cache,"no-store");
  return {ok:true,json:async()=>copy(state[u])};
 },console};
vm.runInNewContext(source,ctx,{timeout:1000});
const api=ctx.window.AdminClassification,analysis=api.audit(copy(snapshot)),rows=analysis.rows;
assert.equal(rows.length,9);
assert.equal(api.totals(analysis).published,9);
assert.equal(api.totals(analysis).pending,9,"all unique IDs remain unreviewed until explicit decision");
assert.equal(rows[0].status,"proposed");assert.deepEqual(Array.from(rows[0].after.topics),["hund"]);
assert.equal(rows[0].auto,true,"unambiguous suggestion is auto-applicable");
assert.equal(rows[2].auto,false,"ambiguous title is never auto-applied");
assert.equal(rows[1].status,"proposed");assert.deepEqual(Array.from(rows[1].after.categories),["tiere","jahreszeiten"]);
assert.equal(rows[2].status,"review","competing title phrases require human review");
assert.equal(rows[3].status,"review","no-topic/no-match is not silently treated as classified");
assert.equal(rows[4].status,"unchanged","existing linked topic stays intact");
assert.equal(rows[5].status,"review","grandfathered unlinked topic requires manual review");
assert.equal(rows[6].status,"proposed");assert.deepEqual(Array.from(rows[6].after.topics),["hund","baum"]);
assert.equal(rows[7].status,"review");assert.equal(rows[8].status,"review");assert.equal(rows[8].id,"legacy-auto","historical non-7-digit IDs remain reviewable");
assert.ok(analysis.gaps.some(x=>x.term==="auto"&&x.count===2));
assert.equal(api.totals(analysis).unmatched,3); // "Hundert Bilder" and two Auto titles
assert.equal(api.manifest(analysis).review_decisions.length,9,"100% of IDs accounted for");
assert.equal(api.manifest(analysis).complete_review,false);
assert.equal(api.manifest(analysis).approved_changes.length,0);
assert.equal(api.manifest(analysis).mode,"DRY_RUN_ONLY");
assert.equal(api.manifest(analysis).schema,"ausmalwiese.catalog-classification-review.v2");
assert.deepEqual(JSON.parse(JSON.stringify(api.manifest(analysis).revisions)),{category_revision:4,topic_revision:7,links_revision:9});
function bad(f){const s=copy(snapshot);f(s);assert.throws(()=>api.audit(s))}
bad(s=>s.catalog.count++);
bad(s=>s.catalog.entries.push(s.catalog.entries[0]));
bad(s=>s.catalog.entries[0].categories=["tiere","tiere"]);
bad(s=>s.links.topic_sha256=sha("f"));
bad(s=>s.links.links.push({category:"tiere",topic:"weihnachten"}));
bad(s=>s.topics.topics[0].legacy_terms="bad");
bad(s=>s.catalog.entries[0].topics=["nonexistent"]);
assert.match(api.selectionError(rows[3].after,analysis.index,true),/No relevant Topic/);
assert.match(api.selectionError(rows[5].after,analysis.index,true),/not linked/);
(async()=>{
 await api.analyze();
 assert.equal(ids.classificationWorkspace.hidden,false);
 assert.equal(ids.classificationRows.children.length,9);
 const metricText=()=>ids.classificationMetrics.children.map(x=>x.children.map(y=>y.textContent).join(" ")).join(" | ");
 assert.match(metricText(),/9 Not reviewed/,"metric tiles show count and label");
 assert.ok(ids.classificationFilterChips.children.length===8,"status filter chips rendered");
 assert.equal(ids.classificationFilterChips.children[0].attrs["aria-pressed"],"true");
 assert.equal(calls.length,10,"read-only snapshot and all five sources reread");
 // Compact card: Now row, Add row with only the addition, one-line reason.
 const findAll=(n,pred,out=[])=>{if(pred(n))out.push(n);(n.children||[]).forEach(c=>findAll(c,pred,out));return out};
 const cardText=n=>findAll(n,x=>x.textContent).map(x=>x.textContent).join(" | ");
 const firstCard=ids.classificationRows.children[0];
 assert.match(cardText(firstCard),/Now/);assert.match(cardText(firstCard),/Add/);
 assert.match(cardText(firstCard),/\+ Hund/,"only the added Topic is shown as an addition");
 assert.doesNotMatch(cardText(firstCard),/Suggested/,"unchanged chips are not repeated under Suggested");
 assert.doesNotMatch(cardText(firstCard),/Auto-apply adds only/,"boilerplate reason removed from card");
 assert.match(ids.classificationApplySummary.textContent,/^\d+ pages · \d+ filled · \d+ to review$/,"sticky bar summary is one short line");
 // Bulk select is labeled by purpose and swaps the sticky bar to bulk actions.
 const bulkBox=findAll(firstCard,x=>x.tag==="input"&&x.attrs["aria-label"]&&/bulk approve/.test(x.attrs["aria-label"]))[0];
 assert.ok(bulkBox,"bulk checkbox has a purpose label");
 assert.match(cardText(firstCard),/Bulk approve/);
 bulkBox.checked=true;bulkBox.onchange();
 assert.equal(ids.classificationBulkBar.hidden,false,"bulk bar appears on selection");
 assert.equal(ids.classificationApply.hidden,true,"apply button swaps out in bulk mode");
 assert.equal(ids.classificationBulkSummary.textContent,"1 selected for bulk approve");
 assert.equal(ids.classificationApproveSelected.textContent,"Approve selected (1)");
 assert.match(firstCard.className,/selected/,"selected card is ringed");
 ids.classificationClearSelected.click();
 assert.equal(ids.classificationBulkBar.hidden,true,"clear hides bulk bar");
 assert.equal(ids.classificationApply.hidden,false);
 // Explicit image-reviewed decision in the UI.
 const first=ids.classificationRows.children[0].children[2].children.at(-1);
 first.children[0].click();
 await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));
 const approveCall=calls.find(x=>x.u==="/api/catalog/classification/apply");
 assert.ok(approveCall,"approve saves to LIVE endpoint");
 assert.equal(JSON.parse(approveCall.o.body).source,"approve-single");
 assert.deepEqual(JSON.parse(approveCall.o.body).changes,[{id:"0000001",categories:["tiere"],topics:["hund"]}]);
 assert.match(metricText(),/1 Approved/);
 assert.match(ids.classificationStatus.textContent,/Approved and saved to LIVE/);
 assert.ok(timers.some(t=>t.ms===2000),"saved card hides after ~2s");
 timers.filter(t=>t.ms===2000).forEach(t=>t.fn());
 timers.filter(t=>t.ms===480).forEach(t=>t.fn());
 assert.ok(!ids.classificationRows.children.some(c=>c.dataset&&c.dataset.pageId==="0000001"),"saved card removed from list");
 assert.equal(ids.classificationRows.children[0].children[2].children.at(-2).tag,"details");
 // Manual multi-topic selection never auto-removes existing values or assumes title correctness.
 api.choose(rows[2],"topics","hund",true);
 api.choose(rows[2],"categories","lernen",true);
 api.choose(rows[2],"topics","baum",true);
 assert.deepEqual(Array.from(rows[2].after.categories),["tiere","lernen"]);
 assert.deepEqual(Array.from(rows[2].after.topics),["hund","baum"]);
 assert.equal(api.selectionError(rows[2].after,analysis.index,true),"");
 assert.equal(api.decision(rows[2],"approved"),true);
 await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));
 assert.equal(rows[2].saved,true,"manual approve saved to LIVE");
 assert.equal(api.manifest(analysis).approved_changes.length,0,"saved change no longer pending in export");
 assert.equal(api.decision(rows[3],"approved"),false,"no arbitrary Topic to satisfy coverage");
 assert.equal(api.decision(rows[3],"deferred"),true);
 assert.equal(api.decision(rows[4],"approved"),true,"valid unchanged entry can be explicitly reviewed");
 await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));
 assert.equal(api.manifest(analysis).approved_changes.length,0,"unchanged approval does not trigger a catalog rewrite");
 assert.equal(api.decision(rows[5],"approved"),false,"cannot accept unlinked Topic");
 api.choose(rows[5],"categories","lernen",true);
 assert.equal(api.decision(rows[5],"approved"),true);
 await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));
 assert.deepEqual(Array.from(rows[5].after.topics),["baum"],"original Topic preserved");
 assert.equal(api.manifest(analysis).approved_changes.length,0,"all approvals already saved");
 const coverage=api.manifest(analysis);
 assert.equal(coverage.review_decisions.length,9);
 assert.equal(coverage.review_decisions.find(x=>x.id==="0000004").decision,"deferred");
 assert.ok(coverage.review_decisions.every(x=>!Object.hasOwn(x,"title")),"export has no titles");
 await api.exportPlan();
 assert.equal(downloadBytes.length,1);assert.equal(revoked.length,1);
 const exported=JSON.parse(downloadBytes[0]);
 assert.equal(exported.mode,"DRY_RUN_ONLY");assert.equal(exported.complete_review,false);
 assert.equal(exported.approved_changes.length,0,"approved pages already saved, export is pending-only");
 assert.equal(exported.review_decisions.length,9);
 assert.deepEqual(exported.revisions,{category_revision:4,topic_revision:7,links_revision:9});
 assert.ok(calls.filter(x=>x.u.startsWith("/api/catalog/classification")).every(x=>x.o.method==="POST"));
 // Save failure keeps the card with a visible error, nothing marked saved.
 ctx.failNext=true;
 assert.equal(await api.saveRows([rows[7]],"approve-single"),false);
 assert.match(rows[7].error,/Save failed: catalog changed/);
 assert.notEqual(rows[7].saved,true);
 // One-press apply sends only unambiguous additions with snapshot hashes.
 assert.match(ids.classificationApply.textContent,/^Apply to \d+ pages$/);
 assert.equal(ids.classificationApply.disabled,false);
 await api.applySuggested();
 const applyCall=calls.find(x=>x.u==="/api/catalog/classification/apply"&&JSON.parse(x.o.body).source==="apply-all");
 assert.ok(applyCall,"apply endpoint called");
 assert.equal(applyCall.o.method,"POST");
 assert.equal(applyCall.o.headers["If-Match"],'"'+sha("a")+'"');
 const applyBody=JSON.parse(applyCall.o.body);
 assert.equal(applyBody.category_sha256,sha("c"));
 assert.equal(applyBody.topic_sha256,sha("d"));
 assert.equal(applyBody.links_sha256,sha("e"));
 assert.ok(applyBody.changes.length>=1);
 assert.ok(applyBody.changes.every(x=>x.topics.length&&x.categories.length));
 assert.ok(!applyBody.changes.some(x=>x.id==="0000003"),"ambiguous Hund und Baum not auto-applied");
 assert.match(ids.classificationStatus.textContent,/Applied to LIVE:/);
 state["/api/catalog"]={...snapshot.catalog,catalog_sha256:sha("9")};
 await api.exportPlan();
 assert.equal(downloadBytes.length,1);assert.equal(ids.classificationWorkspace.hidden,true);
 assert.match(ids.classificationStatus.textContent,/Export blocked/);
 console.log("Catalog classification full coverage, manual multi-topic, deferred, gap, stale, read-only export and one-press apply: PASS");
})().catch(e=>{console.error(e);process.exitCode=1});