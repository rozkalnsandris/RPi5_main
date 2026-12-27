// Offline behavioral regressions for the protected admin UI. No browser/network dependencies.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
// #1332 source-only operator tests run in the existing ADMIN navigation CI path.
require("node:child_process").execFileSync("python3", [path.join(__dirname, "test-ausmalwiese-category-topic-links-bulk-v1.py")], {timeout:30000, stdio:"pipe"});
const html = fs.readFileSync(path.join(__dirname, "../ops/admin/coloring-pages/index.html"), "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
// #1584: keep compact controls scoped, touchable, wrapping and semantically unchanged.
assert.match(html,/\.upload-suggestion-actions\{[^}]*flex-wrap:wrap[^}]*gap:8px/);
assert.match(html,/\.upload-suggestion-actions \.secondary\{[^}]*min-width:0[^}]*max-width:100%[^}]*min-height:36px[^}]*font-size:13px[^}]*white-space:normal[^}]*overflow-wrap:anywhere/);
assert.match(html,/<div class="upload-suggestion-actions">\s*<button id="uploadSuggestionRecalc" class="secondary" type="button" disabled>[^<]+<\/button>\s*<button id="uploadSuggestionApply" class="secondary" type="button" hidden>[^<]+<\/button>\s*<\/div>/);
assert.match(html,/\[hidden\]\{display:none!important\}/,"hidden suggestion action must stay hidden in flex layout");
assert.match(html,/\.category-chips\{[^}]*flex-wrap:wrap[^}]*gap:6px/);
assert.match(html,/\.category-chip\{[^}]*min-width:0[^}]*max-width:100%[^}]*font-size:13px/);
assert.match(html,/\.category-chip>span\{min-width:0;overflow-wrap:anywhere\}/);
assert.match(html,/\.category-chip button\{[^}]*flex:0 0 32px[^}]*width:32px;height:32px;min-width:32px;min-height:32px[^}]*font-size:17px/);
assert.match(html,/\.category-chip button:hover,\.category-chip button:focus-visible\{[^}]*outline:/);
assert.match(html,/\.topic-picker>summary\{[^}]*min-height:48px/);
assert.match(html,/\.topic-picker>summary>span:first-child\{min-width:0;overflow-wrap:anywhere\}/);
assert.match(html,/\.topic-picker>summary:focus-visible\{[^}]*outline:/);
assert.match(html,/\.topic-option\{[^}]*min-height:44px/,"toggle chip target remains touchable");
assert.match(html,/\.topic-option:has\(input:checked\)\{[^}]*background:var\(--blue\)/,"selected choice chip is filled");
assert.match(html,/\.toggle-chip\[aria-pressed="true"\]\{[^}]*background:var\(--blue\)/,"pressed toggle chip is filled");
assert.match(html,/\.chip-group\{[^}]*flex-wrap:wrap[^}]*gap:8px/,"choice chips wrap cleanly");
assert.match(html,/\.classification-apply-bar\{[^}]*position:sticky[^}]*bottom:12px/,"Apply bar stays reachable");
// Mobile layout regression: global .primary{width:100%} must not size flex items in the Apply bar.
assert.match(html,/\.classification-apply-bar \.primary\{flex:none;width:auto/,"Apply button width is explicit, not inherited 100%");
assert.match(html,/@media\(max-width:767px\)\{[\s\S]*?\.classification-apply-bar\{flex-direction:column;align-items:stretch/,"Apply bar stacks on mobile");
assert.match(html,/\.classification-apply-bar\{flex-direction:column[\s\S]*?\.classification-apply-bar \.primary\{flex:none;width:100%/,"stacked Apply button is full width below summary");
assert.match(html,/env\(safe-area-inset-bottom/,"sticky bar respects safe area");
assert.match(html,/viewport-fit=cover/,"safe-area insets are enabled");
assert.match(html,/html\{scroll-padding-bottom:150px\}/,"focused content is not hidden behind sticky bar");
assert.match(html,/\.classification-head h4\{[^}]*overflow-wrap:normal;word-break:normal;hyphens:none/,"card titles wrap at word boundaries only");
assert.match(html,/\.classification-head>div:first-child\{flex:1 1 auto;min-width:0\}/,"title column can shrink without crushing");
assert.match(html,/\.classification-meta-line \.bulk-select\{margin-left:auto;flex:none\}/,"bulk approve lives in meta line, not title row");
assert.match(html,/metaLine\.appendChild\(bulkLabel\)/,"bulk approve rendered in meta line");
assert.match(html,/\.classification-apply-main\{flex:1 1 auto;min-width:0/,"apply summary can shrink");
assert.match(html,/\.classification-actions\{display:grid;grid-template-columns:minmax\(0,1\.5fr\) minmax\(0,1fr\) minmax\(0,\.8fr\)/,"action grid tracks cannot overflow");
assert.match(html,/\.classification-body\{grid-area:body;min-width:0;display:grid;grid-template-columns:minmax\(0,1fr\)/,"card body track cannot overflow card");
assert.match(html,/grid-template-areas:"thumb head" "body body"/,"mobile card body spans full width");
assert.match(html,/\.classification-rows\{display:grid;grid-template-columns:minmax\(0,1fr\)/,"rows track cannot overflow");
assert.match(html,/\.diff-chip\.added\{/,"suggested additions are highlighted");
assert.match(html,/id="classificationFilterChips" class="classification-filter-chips"/,"status filter chips present");
assert.match(html,/\.classification-filter-chips\{[^}]*flex-wrap:wrap/,"filter chips wrap instead of cutting off");
assert.match(html,/\.diff-chip\{[^}]*white-space:nowrap/,"diff chips stay on one line");
assert.match(html,/id="classificationBulkBar" hidden/,"contextual bulk bar present");
assert.match(html,/id="classificationApplyDetails"/,"full apply explanation lives behind Details");
assert.doesNotMatch(html,/Approve checked proposals/,"old unclear bulk label removed");
assert.match(html,/\.primary,\.secondary,\.danger\{min-height:44px\}/,"global primary and destructive action sizing unchanged");
for (const id of ["chosenCategories","chosenTopic","editChosenCategories","editChosenTopics"]) {
  assert.ok(html.includes('id="'+id+'" class="category-chips" aria-live="polite"'),id+" shared chip styling and live region");
}
for (const id of ["categoryPicker","topicPicker","editCategoryPicker","editTopicPicker"]) {
  assert.ok(html.includes('<details id="'+id+'" class="topic-picker"><summary>'),id+" native disclosure retained");
}

const categoryPage = html.slice(html.indexOf('data-page="categories"'), html.indexOf('data-page="activity"'));
assert.equal((categoryPage.match(/class="admin-panel categories-panel"/g)||[]).length,1,"Categories and Topics use exactly one management card");
assert.equal((categoryPage.match(/class="container categories-shell"/g)||[]).length,1,"no second Topics container");
assert.equal((categoryPage.slice(0,categoryPage.indexOf('<dialog id="topicsDialog"')).match(/<h2\b/g)||[]).length,1,"one top-level management heading; edit dialog has its own title");
assert.match(categoryPage,/<section class="topics-inline" id="managedTopicsPanel" aria-labelledby="managedTopicsHeading">/,"topic tools are nested inside Categories");
assert.match(categoryPage,/<h3 id="managedTopicsHeading" tabindex="-1">Unlinked topic inventory<\/h3>/,"legacy #topics bookmark focus target retained");
assert.ok(categoryPage.indexOf('id="categoriesRows"')<categoryPage.indexOf('id="topicsOtherDetails"'),"unlinked topics follow category rows");
assert.ok(categoryPage.indexOf('id="topicsOtherDetails"')<categoryPage.indexOf('id="topicsCreate"'),"Add topic remains within the same card");
assert.match(categoryPage,/id="categoriesRows"[^>]*aria-label="Categories and linked topics"/,"category rows explain linked topics");
assert.match(html,/@media\(max-width:700px\).*category-topics-list/,"existing narrow-screen disclosure preserved");
class Element {
  constructor(tag="div") { this.tag=tag;this.value="";this.textContent="";this.style={};this.dataset={};this.attrs={};this.children=[];this.hidden=false;this.disabled=false;this.classList={add(){},remove(){}}; }
  get options(){return this.children.filter(x=>x.tag==="option")}
  remove(i){this.children.splice(i,1)}
  replaceChildren(...items){this.children=items}
  querySelector(q){if(q==="summary"){if(!this.summary)this.summary=new Element("summary");return this.summary}return null}
  querySelectorAll(q){if(q==="option")return this.children.flatMap(x=>x.tag==="option"?[x]:x.children);if(q==="input")return this.children.flatMap(x=>x.children.filter(y=>y.tag==="input"));return []}
  set innerHTML(value) { this.markup=value;this.children=[]; }
  get innerHTML() { return this.markup||""; }
  append(...items) { this.children.push(...items); }
  appendChild(item) { this.append(item); }
  setAttribute(name,value) { this.attrs[name]=value; }
  removeAttribute(name) { delete this.attrs[name]; }
  focus() { this.focused=true; }
  scrollIntoView() {}
  showModal() { this.open=true; }
  close() { this.open=false; }
  reportValidity() { return true; }
}
function harness() {
  const ids={};
  for (const match of html.matchAll(/\bid="([^"]+)"/g)) ids[match[1]]=new Element();
  const pages=[...html.matchAll(/\bdata-page="([^"]+)"/g)].map(m=>Object.assign(new Element(),{dataset:{page:m[1]}}));
  const navs=[...html.matchAll(/\bdata-nav="([^"]+)"/g)].map(m=>Object.assign(new Element(),{dataset:{nav:m[1]}}));
  ids.catalogFilter.children=[new Element("option")];
  ids.catalogTopicFilter.children=[new Element("option")];
  const layout=new Element(),skip=new Element(),listeners={},calls=[];
  const location={hash:""};
  const entries=Array.from({length:53},(_,i)=>({id:String(i).padStart(7,"0"),title:"Page "+i,category:i%2?"tiere":"lernen",age:"3-6",difficulty:"easy",thumb:"/media/test/thumb.webp",print:"/media/"+String(i).padStart(7,"0")+"/print.png"}));
  const state={entries,etag:'W/"edge-weakened"',catalogSha:"a".repeat(64),status:200,confirm:false,prompts:[],answers:[],
    usageHold:false,pendingUsage:[],managerHold:false,pendingManagers:[],
    taxonomy:{version:"b".repeat(64),categories:[{id:"tiere",label:"Tiere"},{id:"lernen",label:"Lernen"},{id:"jahreszeiten",label:"Jahreszeiten & Feste"}],
    topics:[{id:"weihnachten",label:"Weihnachten",kind:"seasonal"},{id:"obst",label:"Obst",kind:"evergreen"}]},
    links:{enabled:true,revision:1,registry_sha256:"d".repeat(64),category_sha256:"f".repeat(64),topic_sha256:"e".repeat(64),
      links:[{category:"jahreszeiten",topic:"weihnachten"},{category:"tiere",topic:"obst"},{category:"lernen",topic:"obst"}]}};
  const sandbox={
    document:{
      title:"",
      getElementById:id=>ids[id],
      querySelectorAll:selector=>selector==="[data-page]"?pages:navs,
      querySelector:selector=>selector===".edit-layout"?layout:skip,
      createElement:tag=>new Element(tag)
    }, location,
    history:{replaceState(_a,_b,url){location.hash=url}},
    window:{addEventListener(name,callback){listeners[name]=callback},scrollTo(){},confirm(message){state.confirmText=message;return state.confirm},prompt(message){state.prompts.push(message);return state.answers.length?state.answers.shift():null}},
    sessionStorage:{getItem(){return null},setItem(){},removeItem(){}},
    setTimeout(){return 1},clearTimeout(){},setInterval(){return 1},clearInterval(){},
    console,
    fetch:async(url,options={})=>{
      calls.push({url,options});
      if(["/api/catalog/edit","/api/catalog/archive","/api/catalog/delete","/api/catalog/restore","/api/archive/delete"].includes(url))return {ok:state.status===200,status:state.status,json:async()=>state.status===200?({status:"ok",deleted_file_count:1}):({error:"stale"})};
      if(url==="/api/catalog"){
        const fails=!!state.usageReadFails;
        if(state.usageHold&&options.cache!=="no-store")await new Promise(resolve=>state.pendingUsage.push(resolve));
        return {ok:!fails,status:fails?503:200,headers:{get:()=>state.etag},json:async()=>({entries:state.entries,count:state.entries.length,catalog_sha256:state.catalogSha})};
      }
      if(url==="/api/archive")return {ok:true,json:async()=>({entries:state.archiveEntries||[],count:(state.archiveEntries||[]).length,catalog_sha256:state.archiveSha||state.catalogSha})};
      if(url==="/api/activity")return {ok:true,json:async()=>({events:[],count:0})};
      if(url==="/api/categories")return {ok:true,json:async()=>state.taxonomy};
      if(url==="/api/categories/manage"){
        if(state.managerHold&&options.method!=="POST")await new Promise(resolve=>state.pendingManagers.push({url,resolve}));
        return {ok:true,json:async()=>state.managed||({enabled:false,reason:"Not activated",categories:[],revision:null,registry_sha256:null,counts:{}})};
      }
      if(url==="/api/topics/manage"){
        if(state.managerHold&&options.method!=="POST")await new Promise(resolve=>state.pendingManagers.push({url,resolve}));
        return {ok:true,json:async()=>state.managedTopics||({enabled:false,reason:"Not activated",topics:[],revision:null,registry_sha256:null,counts:{}})};
      }
      if(url==="/api/category-topics/manage"){
        if(options.method==="POST"){
          if(state.linkWriteStatus===412)return {ok:false,status:412,json:async()=>({error:"Stale assignment"})};
          const data=JSON.parse(options.body);
          if(data.action==="link")state.links.links.push({category:data.category,topic:data.topic});
          if(data.action==="unlink")state.links.links=state.links.links.filter(x=>x.category!==data.category||x.topic!==data.topic);
          state.links.registry_sha256="c".repeat(64);state.links.revision++;
        }
        return {ok:true,status:200,json:async()=>state.links};
      }
      if(url==="/api/uploads"){
        const incoming=state.uploadResponses&&state.uploadResponses.shift()||{upload_id:"c".repeat(32),count:1,files:[{title:"Weihnachtsstern"}]};
        if(incoming.wait)await new Promise(resolve=>{incoming.resolve=resolve});
        return {ok:true,json:async()=>incoming};
      }
      if(url==="/api/jobs")return {ok:true,json:async()=>({job_id:"d".repeat(32),status:"queued",steps:[],results:[]})};
      if(url==="/api/session")return {ok:true,json:async()=>({csrf_token:"fixture"})};
      if(url==="/api/jobs/active")return {ok:true,json:async()=>({active:false})};
      throw Error("Unexpected test request: "+url);
    }
  };
  vm.createContext(sandbox);
  vm.runInContext(script,sandbox);
  return {s:sandbox,ids,pages,navs,state,calls,listeners,layout,skip,go(route){location.hash="#"+route;sandbox.routePage()}};
}
async function ready(h){for(let i=0;i<40;i++)await Promise.resolve();h.s.categoriesReady=true;}
async function managerReady(h){await h.s.refreshTaxonomyManagers();await h.s.categoryTopicUsagePending;}
(async()=>{

  // #1576: exercise actual Upload UI against current managed registry fixtures.
  const suggest=harness();await ready(suggest);
  const sx=suggest.s,si=suggest.ids,ss=suggest.state;
  ss.taxonomy.categories.push({id:"natur",label:"Natur & Essen"});
  ss.taxonomy.topics.push({id:"baeren",label:"Bären",kind:"evergreen"},{id:"unlinked",label:"Unlinked",kind:"evergreen"},{id:"nikolaus",label:"Nikolaus",kind:"seasonal"});
  ss.links.links.push({category:"tiere",topic:"baeren"},{category:"jahreszeiten",topic:"nikolaus"});
  ss.managed={enabled:true,registry_sha256:ss.links.category_sha256,categories:ss.taxonomy.categories};
  ss.managedTopics={enabled:true,registry_sha256:ss.links.topic_sha256,topics:ss.taxonomy.topics.map(t=>({...t,legacy_terms:t.id==="weihnachten"?["Schneemann","Weihnachtsstern","Winter"]:t.id==="nikolaus"?["Stiefel"]:t.id==="baeren"?["Bär","Bärchen","großer Bär"]:[]}))};
  await sx.loadCategories();
  const uploadFixture=(id,...titles)=>({upload_id:id.repeat(32),count:titles.length,files:titles.map(title=>({title}))});
  const queue=(...items)=>{ss.uploadResponses=items};
  queue(uploadFixture("a","Schneemann mit Schal","Weihnachtsstern"));
  await sx.sendZip({name:"winter.zip"});
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten"]);
  assert.deepEqual(Array.from(sx.selectedTopics),["weihnachten"]);
  assert.match(si.uploadSuggestionStatus.textContent,/Common/);
  assert.match(sx.uploadReasonNodes[0].textContent,/Schneemann/i);
  assert.equal(si.publish.disabled,false);
  assert.equal(suggest.calls.filter(x=>x.url==="/api/jobs").length,0,"suggestion never publishes");
  const input=si.previews.children[0].children[1];
  input.value="Unknown motif";input.oninput();
  assert.equal(sx.selectedCategories.length,0,"title edit clears outdated automatic category");
  assert.equal(si.publish.disabled,true);
  await si.uploadSuggestionRecalc.onclick();
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten"],"unknown title does not block agreeing Category");
  assert.equal(sx.selectedTopics.length,0);
  assert.match(si.uploadSuggestionStatus.textContent,/1 of 2 image titles unresolved/);
  input.value="Schneemann";input.oninput();
  await si.uploadSuggestionRecalc.onclick();
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten"]);
  sx.categoryInputs.tiere.checked=true;sx.categoryInputs.tiere.onchange();
  await si.uploadSuggestionRecalc.onclick();
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten","tiere"],"manual override wins");
  assert.match(si.uploadSuggestionStatus.textContent,/manual selection/i);
  queue(uploadFixture("b","Grosser Baer","Bärchen"));
  await sx.sendZip({name:"baeren.zip"});
  assert.deepEqual(Array.from(sx.selectedCategories),["tiere"],"new ZIP resets old manual selection");
  assert.deepEqual(Array.from(sx.selectedTopics),["baeren"],"German spelling variants");
  queue(uploadFixture("c","Schneemann","Bär"));
  await sx.sendZip({name:"mixed.zip"});
  assert.equal(sx.selectedCategories.length,0,"mixed ZIP never silently unions");
  assert.match(si.uploadSuggestionStatus.textContent,/split this ZIP/);
  assert.equal(si.publish.disabled,true);
  queue(uploadFixture("d","Bärchen Weihnachten","Obst","Unlinked","Barkeeper","Bärchenbude"));
  await sx.sendZip({name:"ambiguous.zip"});
  assert.equal(sx.selectedCategories.length,0);
  // Direct seasonal label outranks a legacy alias (Halloween-Katze pattern);
  // the ZIP as a whole still blocks on the ambiguous rows below.
  assert.match(sx.uploadReasonNodes[0].textContent,/Weihnachten/);
  assert.match(sx.uploadReasonNodes[1].textContent,/multiple linked/);
  assert.match(sx.uploadReasonNodes[2].textContent,/no linked/);
  assert.match(sx.uploadReasonNodes[3].textContent,/No matching/);
  assert.match(sx.uploadReasonNodes[4].textContent,/No matching/);
  // #1580: bounded German compound forms and independent Category consensus.
  queue(uploadFixture("a","Weihnachtsanhänger","Weihnachtsanhaengern","Weihnachts-Anhänger"));
  await sx.sendZip({name:"not-a-holiday-filename.zip"});
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten"]);
  assert.deepEqual(Array.from(sx.selectedTopics),["weihnachten"]);
  queue(uploadFixture("b","Weihnachtsanhänger","Wintertiere","Winteranhänger mit Stiefel"));
  await sx.sendZip({name:"winter.zip"});
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten"]);
  assert.equal(sx.selectedTopics.length,0,"winter context must not fabricate a holiday Topic");
  assert.match(si.uploadSuggestionStatus.textContent,/Common Category suggested.*no Topic was selected/);
  assert.match(sx.uploadReasonNodes[1].textContent,/winter context/);
  assert.doesNotMatch(sx.uploadReasonNodes[2].textContent,/Nikolaus/);
  assert.equal(si.publish.disabled,false,"Topic is optional");
  const winterInput=si.previews.children[1].children[1];
  winterInput.value="Unrecognizable";winterInput.oninput();
  assert.equal(sx.selectedCategories.length,0,"editing a Category-only suggestion invalidates it");
  await si.uploadSuggestionRecalc.onclick();
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten"]);
  assert.equal(sx.selectedTopics.length,0);
  winterInput.value="Wintertiere";winterInput.oninput();await si.uploadSuggestionRecalc.onclick();
  sx.topicInputs.weihnachten.checked=true;sx.topicInputs.weihnachten.onchange();
  await si.uploadSuggestionRecalc.onclick();
  assert.deepEqual(Array.from(sx.selectedTopics),["weihnachten"],"manual Topic retained even without Topic consensus");
  queue(uploadFixture("c","Weihnachten Nikolaus","Nikolausstiefel"));
  await sx.sendZip({name:"different-topics.zip"});
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten"]);
  assert.equal(sx.selectedTopics.length,0);
  assert.match(sx.uploadReasonNodes[0].textContent,/Several possible Topics/);
  assert.match(sx.uploadReasonNodes[1].textContent,/Nikolaus/);
  queue(uploadFixture("d","Nikolaus Stiefel","Nikolausstiefel"));
  await sx.sendZip({name:"explicit-nikolaus.zip"});
  assert.deepEqual(Array.from(sx.selectedTopics),["nikolaus"]);
  queue(uploadFixture("a","Bärenfamilie","Baerenfamilien"));
  await sx.sendZip({name:"nonseasonal.zip"});
  assert.deepEqual(Array.from(sx.selectedCategories),["tiere"]);
  assert.deepEqual(Array.from(sx.selectedTopics),["baeren"]);
  queue(uploadFixture("b","Weihnachtsanhänger","Bärenfamilie"));
  await sx.sendZip({name:"mixed-categories.zip"});
  assert.equal(sx.selectedCategories.length,0,"different Categories never union");
  queue(uploadFixture("c","Weihnachtsanhängerbude","Bärchenbude","Stiefel","Wintertiere Bärenfamilie"));
  await sx.sendZip({name:"weihnachten.zip"});
  assert.equal(sx.selectedCategories.length,0,"ZIP name and unbounded substrings cannot assign metadata");
  for(let n=0;n<3;n++)assert.match(sx.uploadReasonNodes[n].textContent,/No matching Topic/);
  assert.match(sx.uploadReasonNodes[3].textContent,/Conflicting/);
  const index=sx.uploadSuggestionIndex(ss.managed,ss.managedTopics,ss.links,sx.topicLinks);
  assert.equal(sx.uploadTitleSuggestion("Wintertiere",{...index,seasonalCategory:null}).category,"tiere","without a verified seasonal link only the animal noun evidence remains");
  ss.taxonomy.topics.push({id:"winter",label:"Winter",kind:"seasonal"});
  ss.links.links.push({category:"jahreszeiten",topic:"winter"});
  ss.links.topic_sha256="7".repeat(64);ss.links.registry_sha256="8".repeat(64);ss.taxonomy.version="6".repeat(64);
  ss.managedTopics.registry_sha256=ss.links.topic_sha256;
  ss.managedTopics.topics.push({id:"winter",label:"Winter",kind:"seasonal",legacy_terms:[]});
  await sx.loadCategories();
  queue(uploadFixture("d","Wintertiere","Winteranhänger mit Stiefel"));
  await sx.sendZip({name:"registered-winter.zip"});
  assert.deepEqual(Array.from(sx.selectedTopics),["winter"],"a real registered, linked Winter Topic may be suggested");
  queue(uploadFixture("e","Schneemann"));
  ss.managedTopics.registry_sha256="9".repeat(64);
  await sx.sendZip({name:"stale.zip"});
  assert.equal(sx.selectedCategories.length,0);
  assert.match(si.uploadSuggestionStatus.textContent,/Could not verify/);
  ss.managedTopics.registry_sha256=ss.links.topic_sha256;
  await si.uploadSuggestionRecalc.onclick();
  assert.deepEqual(Array.from(sx.selectedCategories),["jahreszeiten"]);
  await sx.loadCategories();
  assert.equal(sx.selectedCategories.length,0,"taxonomy refresh invalidates automatic selection");
  assert.equal(si.publish.disabled,true);
  const slow=Object.assign(uploadFixture("f","Schneemann"),{wait:true});
  const fast=uploadFixture("a","Bär");
  queue(slow,fast);
  const older=sx.sendZip({name:"slow.zip"});
  for(let i=0;i<20&&!slow.resolve;i++)await Promise.resolve();
  assert.ok(slow.resolve,"older upload is held");
  await sx.sendZip({name:"fast.zip"});
  slow.resolve();await older;
  assert.equal(sx.upload.upload_id,fast.upload_id,"out-of-order response cannot replace current ZIP");
  assert.deepEqual(Array.from(sx.selectedCategories),["tiere"]);
  await si.publish.onclick();
  const suggestedJob=JSON.parse(suggest.calls.find(x=>x.url==="/api/jobs").options.body);
  assert.deepEqual(suggestedJob,{upload_id:fast.upload_id,category:"tiere",categories:["tiere"],topic:"baeren",topics:["baeren"],taxonomy_sha256:ss.taxonomy.version,titles:["Bär"]});

  const categoryOnly=harness();await ready(categoryOnly);
  const cs=categoryOnly.state;
  cs.managed={enabled:true,registry_sha256:cs.links.category_sha256,categories:cs.taxonomy.categories};
  cs.managedTopics={enabled:true,registry_sha256:cs.links.topic_sha256,topics:cs.taxonomy.topics.map(t=>({...t,legacy_terms:[]}))};
  await categoryOnly.s.loadCategories();
  const catZip=uploadFixture("f","Weihnachtsanhänger","Wintertiere");
  cs.uploadResponses=[catZip];await categoryOnly.s.sendZip({name:"category-only.zip"});
  assert.equal(categoryOnly.calls.filter(x=>x.url==="/api/jobs").length,0,"suggestion is not publication");
  await categoryOnly.ids.publish.onclick();
  const categoryOnlyJob=JSON.parse(categoryOnly.calls.find(x=>x.url==="/api/jobs").options.body);
  assert.deepEqual(categoryOnlyJob,{upload_id:catZip.upload_id,category:"jahreszeiten",categories:["jahreszeiten"],topic:"",topics:[],taxonomy_sha256:cs.taxonomy.version,titles:["Weihnachtsanhänger","Wintertiere"]});

  // #1582: filename context is an explicit, optional shared Topic hint.
  {
  const simple=harness();await ready(simple);
  const zs=simple.s,zi=simple.ids,zstate=simple.state;
  zstate.taxonomy.topics.push({id:"winter",label:"Winter",kind:"seasonal"},{id:"baeren",label:"Bären",kind:"evergreen"});
  zstate.links.links.push({category:"jahreszeiten",topic:"winter"},{category:"tiere",topic:"baeren"});
  zstate.managed={enabled:true,registry_sha256:zstate.links.category_sha256,categories:zstate.taxonomy.categories};
  zstate.managedTopics={enabled:true,registry_sha256:zstate.links.topic_sha256,topics:zstate.taxonomy.topics.map(t=>({...t,legacy_terms:t.id==="weihnachten"?["Weihnachtsmann"]:t.id==="winter"?["Schneemann"]:t.id==="baeren"?["Bär"]:[]}))};
  await zs.loadCategories();
  const screenshotTitles=["Weihnachtsbaum","Weihnachtsmann","Schneemann","Lebkuchenhaus","Weihnachtsstrumpf"];
  const zip=async(name,...titles)=>{zstate.uploadResponses=[uploadFixture("a",...titles)];await zs.sendZip({name})};
  await zip("Weihnachten_5_Ausmalbilder.zip",...screenshotTitles);
  assert.deepEqual(Array.from(zs.selectedCategories),["jahreszeiten"]);
  assert.equal(zs.selectedTopics.length,0);
  assert.equal(zi.uploadSuggestionApply.hidden,false);
  assert.match(zi.uploadSuggestionApply.textContent,/Weihnachten/);
  assert.match(zi.uploadSuggestionStatus.textContent,/5 of 5 titles/,"Lebkuchenhaus and Weihnachtsstrumpf now resolve via bounded compounds");
  assert.match(zs.uploadReasonNodes[2].textContent,/Winter/);
  assert.match(zs.uploadReasonNodes[3].textContent,/Weihnachten/);
  const staleApply=zi.uploadSuggestionApply.onclick;
  const edited=zi.previews.children[0].children[1];
  edited.value="Bär";edited.oninput();staleApply();
  assert.equal(zi.uploadSuggestionApply.hidden,true);
  assert.equal(zs.selectedCategories.length,0);
  await zi.uploadSuggestionRecalc.onclick();
  assert.equal(zs.selectedCategories.length,0,"conflicting Categories block even a themed filename");
  await zip("generic.zip",...screenshotTitles);
  assert.deepEqual(Array.from(zs.selectedCategories),["jahreszeiten"]);
  assert.equal(zi.uploadSuggestionApply.hidden,true);
  await zip("Baeren.zip",...screenshotTitles);
  assert.equal(zs.selectedCategories.length,0,"filename Category conflict is manual");
  await zip("Weihnachten.zip","Unknown motif");
  assert.equal(zs.selectedCategories.length,0,"filename alone requires explicit confirmation");
  assert.equal(zi.uploadSuggestionApply.hidden,false);
  assert.equal(zi.publish.disabled,true);
  zi.uploadSuggestionApply.onclick();
  assert.deepEqual(Array.from(zs.selectedCategories),["jahreszeiten"]);
  assert.deepEqual(Array.from(zs.selectedTopics),["weihnachten"]);
  await zip("generic.zip","Unknown motif");
  assert.equal(zs.selectedCategories.length,0);
  assert.equal(zi.uploadSuggestionApply.hidden,true);
  await zip("Weihnachten.zip","Weihnachtsbaum","Obst");
  assert.equal(zs.selectedCategories.length,0,"ambiguous linked Category blocks hint");
  await zip("Weihnachten.zip",...screenshotTitles);
  zs.topicInputs.winter.checked=true;zs.topicInputs.winter.onchange();
  assert.equal(zi.uploadSuggestionApply.hidden,true);
  await zi.uploadSuggestionRecalc.onclick();
  assert.deepEqual(Array.from(zs.selectedTopics),["winter"],"manual Topic wins");
  await zip("Weihnachten.zip",...screenshotTitles);
  const obsolete=zi.uploadSuggestionApply.onclick;
  await zip("generic.zip","Bär");
  obsolete();
  assert.deepEqual(Array.from(zs.selectedCategories),["tiere"],"old ZIP hint cannot apply");
  await zip("Weihnachten_5_Ausmalbilder.zip",...screenshotTitles);
  await zs.loadCategories();
  assert.equal(zi.uploadSuggestionApply.hidden,true,"taxonomy refresh invalidates hint");
  await zi.uploadSuggestionRecalc.onclick();
  zi.uploadSuggestionApply.onclick();
  assert.deepEqual(Array.from(zs.selectedTopics),["weihnachten"]);
  assert.equal(simple.calls.filter(x=>x.url==="/api/jobs").length,0,"confirming metadata never publishes");
  await zi.publish.onclick();
  assert.deepEqual(JSON.parse(simple.calls.find(x=>x.url==="/api/jobs").options.body),{upload_id:"a".repeat(32),category:"jahreszeiten",categories:["jahreszeiten"],topic:"weihnachten",topics:["weihnachten"],taxonomy_sha256:zstate.taxonomy.version,titles:screenshotTitles});
  }



  // Taxonomy suggestion morphology: German inflection, bounded compounds,
  // direct-over-alias ranking and category-noun evidence. Suggestions only;
  // ambiguous evidence still blocks instead of auto-selecting.
  {
  const morph=harness();await ready(morph);
  const ms=morph.s,mstate=morph.state;
  mstate.taxonomy.categories=[
    {id:"tiere",label:"Tiere"},{id:"fahrzeuge",label:"Fahrzeuge"},{id:"alphabet",label:"Alphabet"},
    {id:"lernen",label:"Lernen"},{id:"figuren",label:"Figuren & Helden"},
    {id:"jahreszeiten",label:"Jahreszeiten & Feste"},{id:"natur",label:"Natur & Essen"}];
  const morphTopics=[
    ["bauernhof","Bauernhof","evergreen",["schwein","kuh","huhn","traktor"],"tiere"],
    ["haustiere","Haustiere","evergreen",["hund","katze"],"tiere"],
    ["wildtiere","Wildtiere","evergreen",["fuchs","bär"],"tiere"],
    ["meerestiere","Meerestiere","evergreen",["meer","fisch","seepferd"],"tiere"],
    ["autos","Autos","evergreen",["auto"],"fahrzeuge"],
    ["tanzen","Tanzen","evergreen",[],"figuren"],
    ["sport","Sport","evergreen",["fußball"],"lernen"],
    ["berufe","Berufe","evergreen",["feuerwehrmann"],"lernen"],
    ["einsatzfahrzeuge","Einsatzfahrzeuge","evergreen",["feuerwehr","polizei"],"fahrzeuge"],
    ["obst","Obst","evergreen",["apfel","erdbeere","kirsche"],"lernen"],
    ["kuchen-suesses","Kuchen & Süßes","evergreen",["kuchen","torte","muffin","cupcake","eiscreme","eistüte","eistuete","schokolade","bonbon","lutscher","keks","donut","waffel","süßigkeiten","suessigkeiten","zuckerstange"],"natur"],
    ["einhoerner","Einhörner","evergreen",["einhorn"],"figuren"],
    ["gemuese","Gemüse","evergreen",["kürbis","karotte","blumenkohl"],"lernen"],
    ["blumen","Blumen","evergreen",["blume","sonnenblume","tulpe"],"lernen"],
    ["lebensraeume","Lebensräume","evergreen",["wald","wiese","pilz","eichel"],"natur"],
    ["halloween","Halloween","seasonal",["kürbis","hexe","spinne"],"jahreszeiten"],
    ["herbst","Herbst","seasonal",["blatt","laub","eichel","kastanie"],"jahreszeiten"],
    ["advent","Advent","seasonal",["advent","adventskranz","kerze","kerzen"],"jahreszeiten"],
    ["fruehling","Frühling","seasonal",["tulpe"],"jahreszeiten"],
    ["sommer","Sommer","seasonal",["sonne","strand"],"jahreszeiten"],
    ["winter","Winter","seasonal",["schnee","schneemann"],"jahreszeiten"],
    ["weihnachten","Weihnachten","seasonal",["weihnacht","weihnachtsbaum","rentier"],"jahreszeiten"],
    ["sankt-martin","Sankt Martin","seasonal",["martinstag","laterne"],"jahreszeiten"],
    ["muttertag","Muttertag","seasonal",["mama","mutter"],"jahreszeiten"],
    ["nikolaus","Nikolaus","seasonal",["stiefel"],"jahreszeiten"],
    ["fasching","Fasching","seasonal",["kostüm","clown"],"jahreszeiten"],
    ["buchstaben","Buchstaben","evergreen",["buchstabe","buchstaben","alphabet"],"alphabet"],
    ["menschen","Menschen","evergreen",["mensch","menschen","junge","mädchen","maedchen","kind","kinder"],"figuren"],
    ["babys","Babys","evergreen",["baby","babys"],"figuren"],
    ["blockwelt","Blockwelt","evergreen",["blockwelt","blockfreunde","blockig","spitzhacke","minecraft","steve"],"figuren"],
    ["maerchen","Märchen & Fantasie","evergreen",["märchen","maerchen","gartenzwerg","hofnarr","schloss","monster"],"figuren"],
    ["lesen","Lesen","evergreen",["lesen","liest","buch"],"figuren"],
    ["zahlen-lernen","Zahlen lernen","evergreen",["zahlen lernen","zaehlen","mengen","vergleichen","zerlegen"],"lernen"],
    ["verkehrsmittel","Verkehrsmittel","evergreen",["verkehrsmittel","verkehr","flugzeug","segelboot","bus"],"fahrzeuge"],
    ["ausschneiden","Ausschneiden","evergreen",["ausschneiden","zusammensetzen","zusammenbauen","schneiden ueben","schneiden üben"],"lernen"],
    ["kirche","Kirche","evergreen",["kirche","kapelle"],"lernen"]
  ];
  mstate.taxonomy.topics=morphTopics.map(([id,label,kind])=>({id,label,kind}));
  mstate.links.links=morphTopics.map(([id,,,,category])=>({category,topic:id}));
  mstate.links.links.push({category:"natur",topic:"obst"},{category:"natur",topic:"gemuese"},{category:"natur",topic:"blumen"},
    {category:"lernen",topic:"blockwelt"},{category:"lernen",topic:"maerchen"},{category:"lernen",topic:"lesen"},
    {category:"lernen",topic:"lebensraeume"},{category:"lernen",topic:"verkehrsmittel"},{category:"fahrzeuge",topic:"bauernhof"});
  mstate.managed={enabled:true,registry_sha256:mstate.links.category_sha256,categories:mstate.taxonomy.categories};
  mstate.managedTopics={enabled:true,registry_sha256:mstate.links.topic_sha256,
    topics:morphTopics.map(([id,label,kind,legacy_terms])=>({id,label,kind,legacy_terms}))};
  await ms.loadCategories();
  const morphIndex=ms.uploadSuggestionIndex(mstate.managed,mstate.managedTopics,mstate.links,ms.topicLinks);
  const sug=(title,filename)=>ms.uploadTitleSuggestion(title,morphIndex,filename);
  const expect=(title,category,topic)=>{
    const r=sug(title);
    assert.equal(r.category,category,title+" category: "+r.reason);
    assert.equal(r.topic,topic,title+" topic: "+r.reason);
  };
  // Plural/compound stems and diminutives (the Schweinefamilie report).
  expect("Schweinefamilie","tiere","bauernhof");
  expect("Hundefamilie","tiere","haustiere");
  expect("Katzenbaby","tiere","haustiere");
  expect("Schweinchen","tiere","bauernhof");
  expect("Kätzchen","tiere","haustiere");
  expect("Seepferdchen","tiere","meerestiere");
  expect("Autos","fahrzeuge","autos");
  expect("Kuh","tiere","bauernhof");
  expect("Schäferhund","tiere","haustiere");
  expect("Herbstfuchs","jahreszeiten","herbst");
  expect("Martinszug","jahreszeiten","sankt-martin");
  expect("Fußballspieler","lernen","sport");
  expect("Tanzender Junge","figuren","tanzen");
  expect("Fröhlicher Tänzer","figuren","tanzen");
  // Multi-category Topics are disambiguated by category-noun evidence.
  expect("Erdbeeren","natur","obst");
  expect("Apfel","natur","obst");
  expect("Sonnenblume","natur","blumen");
  expect("Blumenkohl","natur","gemuese");
  expect("Obst","natur","obst");
  expect("Mädchen mit Blumenkorb","figuren","menschen");
  // Direct label outranks shared/legacy aliases; shared aliases alone block.
  expect("Halloween-Kürbis","jahreszeiten","halloween");
  expect("Hexenstiefel","jahreszeiten","halloween");
  expect("Laterne","jahreszeiten","sankt-martin");
  for(const title of ["Kürbis","Tulpe","Kürbiskostüm"]){
    assert.equal(sug(title).category,undefined,title+" stays ambiguous: "+sug(title).reason);
  }
  // False-positive guards: unbounded substrings and weak generic aliases.
  for(const title of ["Bärchenbude","Barkeeper","Weihnachtsanhängerbude","Seehund","Stiefel","Mama"]){
    const r=sug(title);
    assert.equal(r.category,undefined,title+" must not suggest a Category: "+r.reason);
    assert.equal(r.topic,undefined,title+" must not suggest a Topic: "+r.reason);
  }
  expect("Kostüm","jahreszeiten","fasching");
  // Category-noun evidence when no Topic matches.
  expect("Krokodil","tiere",undefined);
  expect("Waldtiere","tiere",undefined);
  expect("Igel im Wald","tiere",undefined);
  expect("Junge im Gokart","figuren","menschen");
  expect("Eishockeyspieler","lernen",undefined);
  expect("Dezember Monatsausmalbild","jahreszeiten",undefined);
  expect("Kleiner Vampir","jahreszeiten",undefined);
  // Form evidence: alphabet pages and learning activities.
  expect("A Apfel Affe","alphabet","buchstaben");
  expect("Buchstabe B schreiben lernen","alphabet","buchstaben");
  expect("Weihnachten zählen","lernen","zahlen-lernen");
  expect("Herbst Vier Zaehlaufgaben Mais","lernen","zahlen-lernen");
  expect("Die Fuenf Zerlegen Und Mengen Vergleichen","lernen","zahlen-lernen");
  // New subject Topics for the previously unmatched clusters.
  expect("Baby Blockfreunde","figuren","blockwelt");
  expect("Blockiger Abenteurer mit Spitzhacke","figuren","blockwelt");
  expect("Baby mit Teddy","figuren","babys");
  expect("Junge und Mädchen winken","figuren","menschen");
  expect("Mädchen im Blumenkleid","figuren","menschen");
  expect("Mädchen liest ein Buch","figuren","menschen");
  expect("Gartenzwerg","figuren","maerchen");
  expect("Pilz Ausschneiden Zusammenbauen","lernen","ausschneiden");
  // Counting outranks the counted motif; a kite is not a dragon; a spooky
  // figure's lantern is not Sankt Martin.
  expect("Herbst Zaehlen Und Zuordnen Mit Gummistiefeln Und Pilzen","lernen","zahlen-lernen");
  expect("Junge und Mädchen lassen Drachen steigen","figuren","menschen");
  assert.equal(sug("Skelett-Cowboy mit Laterne").topic,undefined,"spooky lantern is not Sankt Martin: "+sug("Skelett-Cowboy mit Laterne").reason);
  expect("Segelboot","fahrzeuge","verkehrsmittel");
  expect("Bus","fahrzeuge","verkehrsmittel");
  expect("Fröhlicher Traktor","fahrzeuge","bauernhof");
  // Cutting tasks get their own Topic (owner rule 2026-12-21: if no fitting
  // Topic exists, create one, even for a single page). The activity Topic
  // outranks the counted/cut motif, like Zahlen lernen.
  expect("Kürbis ausschneiden","lernen","ausschneiden");
  expect("Karotte ausschneiden","lernen","ausschneiden");
  expect("Monster zum Ausschneiden und Zusammensetzen","lernen","ausschneiden");
  expect("Eule zum Ausschneiden und Zusammensetzen","lernen","ausschneiden");
  expect("Kirche","lernen","kirche");
  // A cake is not fruit: the dessert head noun beats the fruit word, while
  // seasonal/figure pages keep their primary Topic with sweets secondary.
  expect("Kuchen Mit Kirsche","natur","kuchen-suesses");
  expect("Apfelkuchen","natur","kuchen-suesses");
  expect("Erdbeertorte","natur","kuchen-suesses");
  expect("Kirsche","natur","obst");
  expect("Geburtstagskuchen","natur","kuchen-suesses");
  expect("Minecraft Kuchen","figuren","blockwelt");
  expect("Junge und Mädchen backen Kekse","figuren","menschen");
  expect("Lustige Halloween-Muffins","jahreszeiten","halloween");
  expect("Kleiner Vampir mit Bonbon","jahreszeiten",undefined);
  // Questionable-alias review 2026-12-21: a candle on a Christmas tree is
  // Weihnachten not Advent; a lantern in an autumn scene is Herbst not
  // Sankt Martin; a mushroom/acorn motif is not a habitat.
  expect("Weihnachtsbaum Mit Kerzen Und Strohherz","jahreszeiten","weihnachten");
  expect("Weihnachtsanhaenger Mit Lebkuchenhaus Und Kerze","jahreszeiten","weihnachten");
  expect("Adventskranz mit Kerzen","jahreszeiten","advent");
  expect("Herbstwichtel mit Laterne","jahreszeiten","herbst");
  expect("Rehkitz mit Laterne im Herbstwald","jahreszeiten","herbst");
  expect("Laterne Fuchs","jahreszeiten","sankt-martin");
  expect("Eichel Ausschneiden Zusammenbauen","lernen","ausschneiden");
  expect("Eichel","jahreszeiten","herbst");
  assert.equal(sug("Pilz").topic,undefined,"mushroom alone is not Lebensraeume: "+sug("Pilz").reason);
  expect("Tiere und Lebensräume zuordnen","lernen","lebensraeume");
  // ZIP filename hints still use direct label matches only.
  assert.equal(sug("Schweinefamilie",true).category,undefined,"filename alias hint stays off");
  assert.equal(sug("Weihnachten",true).topic,"weihnachten");
  }

  // #1633: one ZIP, explicit mode, one title, exact ordered identities and one confirmation.
  const activity=harness();await ready(activity);
  const a=activity.s,ai=activity.ids,astate=activity.state;
  const activityFixture=(n)=>({upload_id:"e".repeat(32),count:n,files:Array.from({length:n},(_,i)=>({
    index:i+1,title:"Zahl "+(i+1),source_name:"zahl-"+(i+1)+".png",
    sha256:String(i+1).padStart(64,"0"),size_bytes:100+i
  }))});
  for(const n of [1,13]){
    astate.uploadResponses=[activityFixture(n)];await a.sendZip({name:"invalid.zip"});
    ai.uploadMode.value="multi-page";ai.uploadMode.onchange();
    assert.equal(ai.publish.disabled,true);assert.match(ai.activityStatus.textContent,/requires 2/);
  }
  astate.uploadResponses=[activityFixture(3)];await a.sendZip({name:"zahl-drei.zip"});
  assert.equal(ai.uploadMode.value,"single");
  ai.uploadMode.value="multi-page";ai.uploadMode.onchange();
  assert.equal(ai.activityPanel.hidden,false);assert.equal(ai.activityTitle.value,"");
  assert.deepEqual(Array.from(a.activityOrder),[1,2,3]);
  ai.activityTitle.value="Die Zahl 3";ai.activityTitle.oninput();
  const firstControls=ai.previews.children[0].children[3];
  assert.equal(firstControls.children[0].disabled,true);
  firstControls.children[1].onclick();
  assert.deepEqual(Array.from(a.activityOrder),[2,1,3]);
  assert.equal(ai.previews.children[1].children[1].src,"/api/uploads/"+"e".repeat(32)+"/preview/1");
  assert.equal(ai.previews.children[1].children[3].children[1].focused,true);
  ai.uploadMode.value="single";ai.uploadMode.onchange();
  assert.equal(ai.activityPanel.hidden,true);assert.equal(a.activityOrder.length,0);
  ai.uploadMode.value="multi-page";ai.uploadMode.onchange();
  assert.equal(ai.activityTitle.value,"Die Zahl 3","manual activity title survives mode toggle within the same upload");assert.deepEqual(Array.from(a.activityOrder),[1,2,3]);
  ai.activityTitle.value="Die Zahl 3";ai.activityTitle.oninput();
  ai.previews.children[0].children[3].children[1].onclick();
  a.categoryInputs.lernen.checked=true;a.categoryInputs.lernen.onchange();
  assert.equal(ai.publish.disabled,false);
  await ai.publish.onclick();assert.equal(activity.calls.filter(x=>x.url==="/api/jobs").length,0);
  astate.confirm=true;await ai.publish.onclick();
  const request=JSON.parse(activity.calls.find(x=>x.url==="/api/jobs").options.body);
  assert.equal(request.mode,"multi-page");
  assert.deepEqual(request.titles,["Die Zahl 3"]);
  assert.deepEqual(request.page_order,[2,1,3].map(i=>({index:i,sha256:String(i).padStart(64,"0"),size_bytes:99+i})));
  assert.match(astate.confirmText,/3 ordered pages as one activity/);
  assert.equal(ai.publish.disabled,true);assert.equal(ai.uploadMode.disabled,true);
  await ai.publish.onclick();assert.equal(activity.calls.filter(x=>x.url==="/api/jobs").length,1);
  a.renderResults([{id:"1234567",title:"Die Zahl 3",page_count:3,status:"published",url:"https://ausmalwiese.de/detail.html?id=1234567"}],false);
  assert.equal(ai.results.children.length,1);assert.match(ai.results.children[0].innerHTML,/3 pages/);
  assert.match(html,/<label class="activity-mode" for="uploadMode">Publication type<\/label>/);
  assert.match(html,/\.activity-order button\{min-width:44px;min-height:44px/);


  // #1635: deterministic title and conservative registry-backed suggestions for number sets.
  const numbers=harness();await ready(numbers);
  const ns=numbers.s,ni=numbers.ids,nt=numbers.state;
  const words=["eins","zwei","drei","vier","fuenf","sechs","sieben","acht","neun","zehn"];
  nt.taxonomy.topics.push({id:"zahlen-lernen",label:"Zahlen lernen",kind:"evergreen"});
  nt.links.links.push({category:"lernen",topic:"zahlen-lernen"});
  nt.managed={enabled:true,registry_sha256:nt.links.category_sha256,categories:nt.taxonomy.categories};
  nt.managedTopics={enabled:true,registry_sha256:nt.links.topic_sha256,topics:nt.taxonomy.topics.map(t=>({...t,legacy_terms:[]}))};
  await ns.loadCategories();
  const numberFixture=(n)=>({upload_id:"a".repeat(32),count:3,files:activityFixture(3).files.map((f,i)=>({
    ...f,title:"Die "+words[n-1]+" "+["Schreiben und Aepfel zaehlen","Ueben Blumen zaehlen","Entdecken Mengen vergleichen"][i],
    source_name:"0"+(i+1)+"-die-"+words[n-1]+"-"+["schreiben-und-aepfel-zaehlen","ueben-blumen-zaehlen","entdecken-mengen-vergleichen"][i]+".png"
  }))});
  const numberZip=n=>"zahl-"+String(n).padStart(2,"0")+"-"+words[n-1]+".zip";
  for(let n=1;n<=10;n++){
    nt.uploadResponses=[numberFixture(n)];await ns.sendZip({name:numberZip(n)});
    assert.equal(ni.uploadMode.value,"single","never automatically group");
    ni.uploadMode.value="multi-page";await ni.uploadMode.onchange();
    assert.equal(ni.activityTitle.value,"Die Zahl "+n+" – Schreiben, zählen und üben");
    assert.deepEqual(Array.from(ns.selectedCategories),["lernen"]);
    assert.deepEqual(Array.from(ns.selectedTopics),["zahlen-lernen"]);
    assert.equal(ni.publish.disabled,false);
    ni.previews.children[0].children[3].children[1].onclick();
    assert.equal(ni.activityTitle.value,"Die Zahl "+n+" – Schreiben, zählen und üben","reorder does not change title");
  }
  ni.activityTitle.value="Meine Zahl zehn";ni.activityTitle.oninput();
  assert.equal(ns.selectedTopics.length,0);
  ni.uploadMode.value="single";await ni.uploadMode.onchange();
  ni.uploadMode.value="multi-page";await ni.uploadMode.onchange();
  assert.equal(ni.activityTitle.value,"Meine Zahl zehn");
  nt.uploadResponses=[numberFixture(5)];await ns.sendZip({name:"zahl-05-fünf.zip"});
  ni.uploadMode.value="multi-page";await ni.uploadMode.onchange();
  assert.equal(ni.activityTitle.value,"Die Zahl 5 – Schreiben, zählen und üben");
  assert.deepEqual(Array.from(ns.selectedTopics),["zahlen-lernen"]);
  for(const [name,fixture] of [["zahl-02-drei.zip",numberFixture(2)],[numberZip(2),numberFixture(3)],[numberZip(2),{...numberFixture(2),files:[...numberFixture(2).files.slice(0,2),numberFixture(3).files[2]]}]]){
    nt.uploadResponses=[fixture];await ns.sendZip({name});
    ni.uploadMode.value="multi-page";await ni.uploadMode.onchange();
    assert.equal(ni.activityTitle.value,"");assert.equal(ns.selectedTopics.length,0);assert.equal(ni.publish.disabled,true);
    assert.match(ni.activityReason.textContent,/not unambiguous/);
  }
  nt.uploadResponses=[numberFixture(1)];await ns.sendZip({name:"Weihnachten-Bastelset.zip"});
  ni.uploadMode.value="multi-page";await ni.uploadMode.onchange();
  assert.equal(ni.activityTitle.value,"Weihnachten Bastelset");
  assert.ok(!ns.selectedTopics.includes("zahlen-lernen"));
  nt.links.links=nt.links.links.filter(x=>x.topic!=="zahlen-lernen");await ns.loadCategories();
  nt.uploadResponses=[numberFixture(1)];await ns.sendZip({name:numberZip(1)});
  ni.uploadMode.value="multi-page";await ni.uploadMode.onchange();
  assert.equal(ns.selectedCategories.length,0);assert.match(ni.uploadSuggestionStatus.textContent,/requires the verified/);
  nt.links.links.push({category:"lernen",topic:"zahlen-lernen"},{category:"tiere",topic:"zahlen-lernen"});
  await ns.loadCategories();await ni.uploadSuggestionRecalc.onclick();
  assert.equal(ns.selectedTopics.length,0);assert.match(ni.uploadSuggestionStatus.textContent,/requires the verified/);
  nt.links.links=nt.links.links.filter(x=>!(x.topic==="zahlen-lernen"&&x.category==="tiere"));await ns.loadCategories();
  // Taxonomy readiness can arrive after switching mode.
  nt.uploadResponses=[numberFixture(2)];await ns.sendZip({name:numberZip(2)});
  ns.topicReady=false;ni.uploadMode.value="multi-page";await ni.uploadMode.onchange();
  assert.equal(ns.selectedTopics.length,0);assert.equal(ns.uploadInitialPending,true);
  await ns.loadCategories();assert.deepEqual(Array.from(ns.selectedTopics),["zahlen-lernen"]);
  ns.categoryInputs.tiere.checked=true;ns.categoryInputs.tiere.onchange();
  await ni.uploadSuggestionRecalc.onclick();assert.ok(ns.selectedCategories.includes("tiere"),"manual selection retained");
  nt.uploadResponses=[numberFixture(3)];await ns.sendZip({name:numberZip(3)});
  nt.managedTopics.registry_sha256="9".repeat(64);
  ni.uploadMode.value="multi-page";await ni.uploadMode.onchange();
  assert.equal(ns.selectedTopics.length,0);assert.match(ni.uploadSuggestionStatus.textContent,/Could not verify/);
  nt.managedTopics.registry_sha256=nt.links.topic_sha256;
  await ni.uploadSuggestionRecalc.onclick();assert.deepEqual(Array.from(ns.selectedTopics),["zahlen-lernen"]);
  assert.equal(numbers.calls.filter(x=>x.url==="/api/jobs").length,0,"title and suggestions never publish");

  const h=harness();await ready(h);
  assert.equal(h.s.taxonomyVersion,"b".repeat(64));
  assert.equal(h.s.topicReady,true);
  assert.equal(Object.keys(h.s.categoryInputs).length,3);
  assert.equal(h.s.categoryInputs.jahreszeiten.value,"jahreszeiten");
  assert.equal(h.ids.categoryChoices.children[0].children[1].children.length,3,"fieldset chip group has categories");
  assert.equal(Object.keys(h.s.topicInputs).length,0,"topics are hidden until a category is chosen");
  h.s.categoryInputs.jahreszeiten.checked=true;h.s.categoryInputs.jahreszeiten.onchange();
  assert.equal(h.ids.categorySummary.textContent,"Choose categories… (1 selected)");
  assert.equal(h.s.topicInputs.weihnachten.disabled,false);
  assert.equal(h.s.topicInputs.obst,undefined,"unlinked topics are not offered");
  h.s.topicInputs.weihnachten.checked=true;h.s.topicInputs.weihnachten.onchange();
  assert.deepEqual(Array.from(h.s.selectedTopics),["weihnachten"]);
  assert.equal(h.ids.chosenTopic.children.length,1,"selected topic has a chip");
  assert.equal(h.ids.chosenTopic.children[0].children[0].textContent,"Weihnachten");
  assert.equal(h.ids.chosenTopic.children[0].children[1].attrs["aria-label"],"Remove Weihnachten topic");
  h.ids.chosenTopic.children[0].children[1].onclick();
  assert.equal(h.s.selectedTopics.length,0);
  assert.equal(h.ids.topicPicker.querySelector("summary").focused,true,"removal focuses disclosure");
  h.s.topicInputs.weihnachten.checked=true;h.s.topicInputs.weihnachten.onchange();
  assert.deepEqual(Array.from(h.s.selectedCategories),["jahreszeiten"]);
  assert.equal(h.ids.chosenCategories.children.length,1);
  assert.equal(h.s.categoryInputs.jahreszeiten.checked,true);
  assert.equal(h.ids.chosenCategories.children[0].children[0].textContent,"Jahreszeiten & Feste (primary)");
  await h.s.sendZip({name:"weihnachten.zip"});
  await h.ids.publish.onclick();
  const pub=h.calls.find(x=>x.url==="/api/jobs");
  assert.equal(JSON.parse(pub.options.body).topic,"weihnachten");
  assert.deepEqual(JSON.parse(pub.options.body).topics,["weihnachten"]);
  assert.deepEqual(JSON.parse(pub.options.body).categories,["jahreszeiten"]);
  assert.equal(JSON.parse(pub.options.body).category,"jahreszeiten");
  assert.equal(JSON.parse(pub.options.body).taxonomy_sha256,"b".repeat(64));
  h.state.taxonomy.topics.push({id:"laterne",label:"Laterne",kind:"seasonal"});
  h.state.links.links.push({category:"jahreszeiten",topic:"laterne"});
  await h.s.loadCategories();
  assert.equal(Object.keys(h.s.topicInputs).includes("laterne"),true);
  assert.equal(h.s.categoryInputs.jahreszeiten.checked,true,"taxonomy reload preserves category checkboxes");
  const multi=harness();await ready(multi);
  const add=id=>{multi.s.categoryInputs[id].checked=true;multi.s.categoryInputs[id].onchange()};
  add("tiere");add("jahreszeiten");add("lernen");add("lernen");
  assert.deepEqual(Array.from(multi.s.selectedCategories),["tiere","jahreszeiten","lernen"],"duplicate category ignored");
  assert.equal(multi.ids.chosenCategories.children.length,3);
  assert.equal(multi.s.categoryInputs.lernen.checked,true);
  assert.equal(multi.ids.categorySummary.textContent,"Choose categories… (3 selected)");
  multi.s.topicInputs.weihnachten.checked=true;multi.s.topicInputs.weihnachten.onchange();
  multi.s.topicInputs.obst.checked=true;multi.s.topicInputs.obst.onchange();
  assert.deepEqual(Array.from(multi.s.selectedTopics),["weihnachten","obst"]);
  assert.equal(multi.ids.chosenTopic.children.length,2);
  multi.ids.chosenCategories.children[1].children[1].onclick();
  assert.deepEqual(Array.from(multi.s.selectedTopics),["weihnachten","obst"],"category change never silently discards a topic");
  assert.equal(multi.ids.chosenTopic.children.length,2,"invalid selection remains visible");
  assert.match(multi.ids.topicSelectionStatus.textContent,/unlinked/);
  assert.equal(multi.ids.categoryPicker.querySelector("summary").focused,true,"chip removal focuses category disclosure");
  assert.equal(multi.s.categoryInputs.jahreszeiten.checked,false,"removed chip unchecks category");
  multi.ids.chosenCategories.children[0].children[1].onclick();
  assert.deepEqual(Array.from(multi.s.selectedCategories),["lernen"],"next chip becomes primary");
  add("jahreszeiten");
  await multi.s.sendZip({name:"multi.zip"});
  await multi.ids.publish.onclick();
  const multiJob=multi.calls.find(x=>x.url==="/api/jobs");
  assert.deepEqual(JSON.parse(multiJob.options.body).categories,["lernen","jahreszeiten"]);
  assert.equal(JSON.parse(multiJob.options.body).category,"lernen");
  multi.state.entries[0].categories=["lernen","tiere"];
  multi.state.entries[1].categories=["tiere","jahreszeiten"];
  multi.state.entries[1].topics=["obst","weihnachten"];
  await multi.s.loadCatalog();
  multi.ids.catalogFilter.value="tiere";
  multi.ids.catalogFilter.onchange();
  assert.equal(multi.s.filteredCatalog().some(x=>x.id==="0000000"),true,"any-category catalog filter");
  assert.deepEqual(multi.ids.catalogTopicFilter.options.map(x=>x.value),["","obst","weihnachten"]);
  assert.match(multi.ids.catalogTopicFilter.options.find(x=>x.value==="weihnachten").textContent,/legacy\/unlinked/);
  assert.doesNotMatch(multi.ids.catalogTopicFilter.options.find(x=>x.value==="obst").textContent,/legacy\/unlinked/);
  multi.ids.catalogTopicFilter.value="weihnachten";multi.ids.catalogTopicFilter.onchange();
  assert.deepEqual(multi.s.filteredCatalog().map(x=>x.id),["0000001"],"Topic matches actual membership");
  multi.ids.catalogSearch.value="Page 0";multi.ids.catalogSearch.oninput();
  assert.equal(multi.s.filteredCatalog().length,0,"search intersects Category/Topic");
  multi.ids.catalogSearch.value="";multi.ids.catalogFilter.value="jahreszeiten";multi.ids.catalogFilter.onchange();
  assert.equal(multi.ids.catalogTopicFilter.value,"","changing Category clears Topic");
  multi.ids.catalogFilter.value="";multi.ids.catalogFilter.onchange();
  assert.deepEqual(multi.ids.catalogTopicFilter.options.map(x=>x.value),["","obst","weihnachten"]);
  const filterWrites=multi.calls.filter(x=>x.options.method==="POST").length;
  multi.ids.catalogSearch.value="Page 1";multi.ids.catalogSearch.oninput();multi.ids.catalogReset.onclick();
  assert.equal(multi.ids.catalogSearch.value,"");assert.equal(multi.ids.catalogFilter.value,"");
  assert.equal(multi.ids.catalogTopicFilter.value,"");assert.equal(multi.s.filteredCatalog().length,53);
  assert.equal(multi.calls.filter(x=>x.options.method==="POST").length,filterWrites,"filters do not send POST");
  multi.state.links.links=[];await multi.s.loadCategories();
  multi.ids.catalogFilter.value="tiere";multi.ids.catalogFilter.onchange();
  assert.match(multi.ids.catalogTopicFilter.options.find(x=>x.value==="obst").textContent,/legacy\/unlinked/,"zero links retain historic usage");
  multi.state.links.enabled=false;await multi.s.loadCategories();
  multi.ids.catalogFilter.value="tiere";multi.ids.catalogFilter.onchange();
  assert.match(multi.ids.catalogTopicFilter.options.find(x=>x.value==="weihnachten").textContent,/link status unavailable/);
  multi.state.usageReadFails=true;await multi.s.loadCatalog();
  assert.equal(multi.ids.catalogTopicFilter.disabled,true,"stale catalog disables Topic filter");
  assert.equal(multi.ids.catalogTopicFilter.options.length,1);
  multi.state.usageReadFails=false;await multi.s.loadCatalog();
  assert.equal(multi.ids.catalogTopicFilter.disabled,false);
  // Restore the verified fixture links before pre-existing Edit tests.
  multi.state.links.enabled=true;
  multi.state.links.links=[{category:"jahreszeiten",topic:"weihnachten"},{category:"tiere",topic:"obst"},{category:"lernen",topic:"obst"}];
  await multi.s.loadCategories();

  multi.go("edit/0000000");
  assert.deepEqual(Array.from(multi.s.editSelectedCategories),["lernen","tiere"]);
  assert.equal(multi.ids.editChosenCategories.children.length,2);
  multi.ids.editChosenCategories.children[0].children[1].onclick();
  assert.equal(multi.s.editValues().category,"tiere");
  assert.deepEqual(Array.from(multi.s.editValues().categories),["tiere"]);
  multi.ids.editChosenCategories.children[0].children[1].onclick();
  assert.equal(multi.ids.editSave.disabled,true,"zero-category edit is blocked");
  multi.s.editCategoryInputs.tiere.checked=true;multi.s.editCategoryInputs.tiere.onchange();
  assert.deepEqual(Array.from(multi.s.editValues().categories),["tiere"],"edit checkbox restores category");
  multi.state.confirm=true; // Allow leaving the deliberately modified first edit.
  multi.go("edit/0000001");
  assert.equal(multi.s.editCategoryInputs.tiere.checked,true);
  assert.equal(multi.s.editCategoryInputs.jahreszeiten.checked,true);
  multi.s.editCategoryInputs.lernen.checked=true;multi.s.editCategoryInputs.lernen.onchange();
  assert.deepEqual(Array.from(multi.s.editValues().categories),["tiere","jahreszeiten","lernen"],"edit category toggle updates payload");
  multi.s.editCategoryInputs.lernen.checked=false;multi.s.editCategoryInputs.lernen.onchange();
  assert.deepEqual(Array.from(multi.s.editValues().categories),["tiere","jahreszeiten"],"edit checkbox untoggle restores original");
  assert.deepEqual(Array.from(multi.s.editSelectedTopics),["obst","weihnachten"],"all edited topics loaded");
  assert.deepEqual(Array.from(multi.s.editValues().topics),["obst","weihnachten"],"catalog edit preserves both topics");
  // Edit checkboxes must mutate the same selectedTopics array that editValues() saves.
  multi.s.editTopicInputs.obst.checked=false;multi.s.editTopicInputs.obst.onchange();
  assert.deepEqual(Array.from(multi.s.editValues().topics),["weihnachten"],"unchecking existing topic updates edit payload");
  assert.equal(multi.ids.editChosenTopics.children.length,1,"unchecking removes the corresponding chip");
  multi.s.editTopicInputs.obst.checked=true;multi.s.editTopicInputs.obst.onchange();
  assert.deepEqual(Array.from(multi.s.editValues().topics),["weihnachten","obst"],"checking adds the topic to edit payload");
  assert.equal(multi.ids.editChosenTopics.children.length,2,"checking restores the chosen topic chip");
  multi.ids.editChosenTopics.children[1].children[1].onclick();
  assert.deepEqual(Array.from(multi.s.editSelectedTopics),["weihnachten"]);
  assert.equal(multi.ids.editTopicPicker.querySelector("summary").focused,true);
  multi.ids.editChosenCategories.children[1].children[1].onclick();
  assert.deepEqual(Array.from(multi.s.editSelectedTopics),["weihnachten"],"edit preserves invalid topic until deliberate correction");
  assert.equal(multi.ids.editSave.disabled,true,"invalid edit selection blocks save");
  multi.ids.editChosenTopics.children[0].children[1].onclick();
  multi.s.editTopicInputs.obst.checked=true;multi.s.editTopicInputs.obst.onchange();
  assert.deepEqual(Array.from(multi.s.editValues().topics),["obst"],"checkbox selection survives category changes");
  await multi.ids.editForm.onsubmit({preventDefault(){}});
  const edited=multi.calls.find(x=>x.url==="/api/catalog/edit");
  assert.equal(JSON.parse(edited.options.body).topic,"obst","primary edited topic submitted");
  assert.deepEqual(JSON.parse(edited.options.body).topics,["obst"],"edited checkbox topic transmitted to API");
  assert.deepEqual(JSON.parse(edited.options.body).categories,["tiere"],"edited categories transmitted to API");
  assert.equal(JSON.parse(edited.options.body).category,"tiere","first selected category stays primary");
  const managed=harness();await ready(managed);
  // #1336: the public site's existing category link icons are decorative and ID-bound.
  for(const [id,emoji] of Object.entries({tiere:"🐱",fahrzeuge:"🚒",alphabet:"🔤",lernen:"✂️",figuren:"🦸",jahreszeiten:"🍂"}))
    assert.equal(managed.s.categoryIcons[id],emoji,"same icon as public site for "+id);
  assert.equal(managed.s.categoryIcons.berufe,undefined,"unknown custom IDs have no guessed icon");
  managed.state.managed={
    enabled:true,revision:1,registry_sha256:"f".repeat(64),
    categories:[{id:"tiere",label:"Tiere"},{id:"berufe",label:"Berufe"},{id:"autos",label:"Autos"}],
    counts:{tiere:{catalog:91,archive:0},berufe:{catalog:0,archive:0},autos:{catalog:2,archive:1}}
  };
  await managed.s.loadManagedCategories();
  assert.equal(managed.ids.categoriesRows.hidden,false,"active categories list is visible");
  assert.equal(managed.ids.categoriesCreate.hidden,false,"creation disclosure is available");
  assert.equal(managed.ids.categoriesRows.children.length,3,"one compact row per category");
  assert.equal(managed.ids.categoriesRows.children[0].tag,"li","native list semantics");
  assert.equal(managed.ids.categoriesRows.children[0].children[0].children[0].textContent,"Tiere");
  const tiereIcon=managed.ids.categoriesRows.children[0].children[0].children[0].children[0];
  assert.equal(tiereIcon.textContent,"🐱","built-in Category displays public icon");
  assert.equal(tiereIcon.attrs["aria-hidden"],"true","decorative emoji not repeated to screen readers");
  assert.equal(managed.ids.categoriesRows.children[1].children[0].children[0].children.length,0,
    "custom Category displays only its own label");
  assert.equal(managed.ids.categoriesRows.children[0].children[1].textContent,"91 catalog · 0 archive");
  assert.equal(managed.ids.categoriesRows.children[0].children[2].children.length,1,"built-in categories have no delete");
  assert.equal(managed.ids.categoriesRows.children[1].children[2].children[1].disabled,false,"unused custom category can be deleted");
  assert.equal(managed.ids.categoriesRows.children[2].children[2].children[1].disabled,true,"referenced custom category cannot be deleted");
  assert.equal(managed.ids.categoriesRows.children[2].children[2].children[1].attrs["aria-label"],"Delete Autos (in use)");
  managed.state.answers=[null];
  await managed.ids.categoriesRows.children[0].children[2].children[0].onclick();
  assert.equal(managed.calls.filter(c=>c.url==="/api/categories/manage"&&c.options.method==="POST").length,0,"cancelled rename performs no write");
  const grouped=harness();await ready(grouped);
  grouped.state.entries=[
    {id:"0000001",category:"tiere",categories:["tiere","autos","autos"],topics:["bauernhof","bauernhof","obst"]},
    {id:"0000002",category:"tiere",categories:["tiere"],topics:["bauernhof"]},
    {id:"0000003",category:"berufe",topics:[]}
  ];
  grouped.state.archiveEntries=[
    {state:"archived",entry:{id:"0000004",category:"autos",topics:["bauernhof"]}},
    {state:"archived",entry:{id:"0000005",category:"berufe",topics:["obst"]}}
  ];
  grouped.state.managed={enabled:true,revision:1,registry_sha256:"f".repeat(64),
    categories:[{id:"tiere",label:"Tiere"},{id:"autos",label:"Autos"},{id:"berufe",label:"Berufe"}],
    counts:{tiere:{catalog:2,archive:0},autos:{catalog:1,archive:1},berufe:{catalog:1,archive:1}}};
  grouped.state.managedTopics={enabled:true,revision:1,registry_sha256:"e".repeat(64),
    topics:[{id:"bauernhof",label:"Bauernhof",icon:"🚜",kind:"evergreen",legacy_terms:[]},
      {id:"obst",label:"Obst",icon:"🍎",kind:"evergreen",legacy_terms:[]},
      {id:"weihnachten",label:"Weihnachten",icon:"🎄",kind:"seasonal",legacy_terms:[]}],
    counts:{bauernhof:{catalog:2,archive:1},obst:{catalog:1,archive:1},weihnachten:{catalog:0,archive:0}}};
  grouped.state.links.links=[
    {category:"tiere",topic:"bauernhof"},{category:"tiere",topic:"obst"},
    {category:"autos",topic:"bauernhof"},{category:"autos",topic:"obst"},
    {category:"berufe",topic:"obst"}
  ];
  // An intentionally blocked usage read must not block functional Category/Topic links.
  grouped.state.usageHold=true;
  await grouped.s.refreshTaxonomyManagers();
  assert.equal(grouped.ids.categoriesRows.children.length,3,"manager renders before page usage");
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[1].children.length,2,"links render while usage is pending");
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[1].children[0].children[1].textContent,"Page usage loading…","no invented zero count");
  assert.match(grouped.ids.topicGroupsStatus.textContent,/Loading page usage/);
  assert.equal(grouped.state.pendingUsage.length,1,"catalog usage request remains pending");
  grouped.state.pendingUsage.shift()();
  await grouped.s.categoryTopicUsagePending;
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[1].children[0].children[1].textContent,"2 catalog · 0 archive","counts update in place");
  grouped.state.usageHold=false;
  await managerReady(grouped);
  assert.equal(grouped.ids.categoriesRows.children.length,3);
  // A slower older error must not overwrite the more recent successful refresh.
  grouped.state.usageHold=true;grouped.state.usageReadFails=true;
  await grouped.s.refreshTaxonomyManagers();
  const staleUsage=grouped.s.categoryTopicUsagePending;
  grouped.state.usageReadFails=false;
  await grouped.s.refreshTaxonomyManagers();
  const freshUsage=grouped.s.categoryTopicUsagePending;
  assert.equal(grouped.state.pendingUsage.length,2);
  grouped.state.pendingUsage.pop()();await freshUsage;
  assert.match(grouped.ids.topicGroupsStatus.textContent,/Assignments are saved independently/);
  grouped.state.pendingUsage.shift()();await staleUsage;
  assert.doesNotMatch(grouped.ids.topicGroupsStatus.textContent,/Usage unavailable/,"late older errors are ignored");
  grouped.state.usageHold=false;
  const tiereDetails=grouped.ids.categoriesRows.children[0].children[3];
  assert.equal(tiereDetails.tag,"details","category uses native disclosure");
  assert.equal(tiereDetails.children[0].textContent,"2 linked topics — show / hide");
  assert.equal(tiereDetails.children[1].children.length,2,"linked topics deduplicated");
  assert.equal(tiereDetails.children[1].children[0].children[0].children[0].textContent,"🚜 Bauernhof");
  assert.equal(tiereDetails.children[1].children[0].children[1].textContent,"2 catalog · 0 archive");
  assert.equal(tiereDetails.children[1].children[0].children[2].children[1].textContent,"Unlink","unlink differs from global delete");
  assert.equal(tiereDetails.children[1].children[0].children[2].children[1].disabled,false);
  assert.equal(grouped.ids.categoriesRows.children[1].children[3].children[1].children.length,2,"many-to-many links");
  assert.equal(grouped.ids.categoriesRows.children[2].children[3].children[1].children.length,1);
  assert.equal(grouped.ids.categoriesRows.children[2].children[3].children[1].children[0].children[1].textContent,"0 catalog · 1 archive");
  assert.equal(grouped.ids.topicsOtherSummary.textContent,"Unlinked topics (1) — global inventory");
  assert.equal(grouped.ids.topicsRows.children.length,1);
  assert.equal(grouped.ids.topicsRows.children[0].children[0].children[0].textContent,"🎄 Weihnachten");
  assert.equal(grouped.ids.topicsRows.children[0].children[2].children[1].disabled,false);
  assert.ok(html.includes('<details id="topicsOtherDetails"'),"unlinked topics collapsed in native disclosure");
  tiereDetails.open=true;tiereDetails.ontoggle();grouped.ids.topicsOtherDetails.open=true;
  await managerReady(grouped);
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].open,true);
  assert.equal(grouped.ids.topicsOtherDetails.open,true);
  grouped.ids.categoriesRows.children[0].children[3].children[1].children[0].children[2].children[0].onclick();
  assert.equal(grouped.ids.topicEditId.value,"bauernhof","edit works within Category");
  grouped.state.usageReadFails=true;
  await managerReady(grouped);
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[1].children.length,2,"read failure does not erase saved links");
  assert.match(grouped.ids.topicGroupsStatus.textContent,/Usage unavailable/);
  grouped.state.usageReadFails=false;grouped.state.archiveSha="b".repeat(64);
  await managerReady(grouped);
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[1].children.length,2,"usage mismatch does not fabricate or erase links");
  grouped.state.archiveSha=null;grouped.state.entries=[{id:"0000007",category:"tiere",topics:[]}];grouped.state.archiveEntries=[];
  await managerReady(grouped);
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[1].children[0].children[1].textContent,"0 catalog · 0 archive","zero-use linked topic shown");
  assert.equal(grouped.ids.topicsOtherSummary.textContent,"Unlinked topics (1) — global inventory");
  grouped.state.links.links=[];
  await managerReady(grouped);
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[0].textContent,"No linked topics — open to link");
   assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[2].textContent,"No topics linked to this category. Choose one below to link it.","empty category explains explicit linking");
  assert.equal(grouped.ids.topicsRows.children.length,3,"usage never fabricates links");
  // #1332: Category-first Create is navigation, never an implicit second POST.
  const categoryActions=grouped.ids.categoriesRows.children[0].children[3].children.at(-1);
  assert.equal(categoryActions.children.length,3,"link picker and explicit Create topic for each Category");
  assert.equal(categoryActions.children[1].textContent,"+ Link existing topic");
  const createTopic=categoryActions.children[2];
  assert.equal(createTopic.textContent,"+ Create topic");
  const beforeWrites=grouped.calls.filter(x=>x.options.method==="POST").length;
  createTopic.onclick();
  assert.equal(grouped.ids.topicsCreate.open,true);
  assert.equal(grouped.ids.topicNewKind.value,"evergreen");
  assert.equal(grouped.ids.topicsCreate.querySelector("summary").focused,true);
  assert.match(grouped.ids.topicCreateHelp.textContent,/remains unlinked/);
  assert.equal(grouped.calls.filter(x=>x.options.method==="POST").length,beforeWrites,
    "opening Create never mutates either registry");
  grouped.ids.topicNewId.value="unsaved-draft";
  grouped.ids.categoriesRows.children[2].children[3].children.at(-1).children[2].onclick();
  assert.equal(grouped.ids.topicNewId.value,"unsaved-draft","draft preserved across Category entry points");
  assert.equal(grouped.ids.topicNewKind.value,"evergreen","draft kind not rewritten");

  const select=grouped.ids.categoriesRows.children[0].children[3].children.at(-1).children[0];
  select.value="bauernhof";
  await grouped.ids.categoriesRows.children[0].children[3].children.at(-1).children[1].onclick();
  const linkWrite=grouped.calls.find(x=>x.url==="/api/category-topics/manage"&&x.options.method==="POST");
  assert.equal(linkWrite.options.headers["If-Match"],'"'+("d".repeat(64))+'"',"strong If-Match guards link");
  assert.equal(linkWrite.options.headers["X-Ausmalwiese-CSRF"],"fixture");
  assert.deepEqual(JSON.parse(linkWrite.options.body),{action:"link",category:"tiere",topic:"bauernhof",category_sha256:"f".repeat(64),topic_sha256:"e".repeat(64)});
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[1].children.length,1,"explicit link persists");
  grouped.state.links.enabled=false;grouped.state.links.reason="Owner seed required";
  await managerReady(grouped);
  assert.match(grouped.ids.topicGroupsStatus.textContent,/Owner seed required/);
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children[1].children.length,0,"disabled assignments never guessed");
  assert.equal(grouped.ids.categoriesRows.children[0].children[3].children.at(-1).tag,"p","no write controls while disabled");

  // #1327: delayed protected manager GETs must never block early public names or enable writes.
  const progressive=harness();await ready(progressive);
  progressive.state.managed={enabled:true,revision:1,registry_sha256:"f".repeat(64),
    categories:progressive.state.taxonomy.categories,
    counts:{tiere:{catalog:1,archive:0},lernen:{catalog:0,archive:0},jahreszeiten:{catalog:0,archive:0}}};
  progressive.state.managedTopics={enabled:true,revision:1,registry_sha256:"e".repeat(64),
    topics:[{id:"weihnachten",label:"Weihnachten",icon:"W",kind:"seasonal"},
      {id:"obst",label:"Obst",icon:"O",kind:"evergreen"}],
    counts:{weihnachten:{catalog:0,archive:0},obst:{catalog:0,archive:0}}};
  progressive.state.managerHold=true;progressive.go("categories");await ready(progressive);
  assert.equal(progressive.state.pendingManagers.length,2);
  assert.equal(progressive.ids.taxonomyPreview.hidden,false,"read-only preview precedes guarded GETs");
  assert.equal(progressive.ids.verifiedTaxonomy.hidden,true,"edit controls remain hidden");
  assert.equal(progressive.ids.taxonomyPreviewRows.children.length,3);
  assert.equal(progressive.ids.taxonomyPreviewRows.children[0].children[0].children[0].children[0].textContent,"🐱");
  assert.equal(progressive.ids.taxonomyPreviewRows.children[1].children[0].children[0].children[0].textContent,"✂️");
  assert.equal(progressive.ids.taxonomyPreviewRows.children[2].children[0].children[0].children[0].textContent,"🍂",
    "read-only preview shares exactly the category icon map");
  assert.equal(progressive.ids.taxonomyPreviewRows.children[0].children[0].children[0].children[0].attrs["aria-hidden"],"true");
  const staged=progressive.ids.taxonomyPreviewRows.children[2].children[1];
  assert.equal(staged.children[1].children.length,1,"only explicitly verified saved links");
  assert.equal(staged.children[1].children[0].children[0].children[0].textContent,"Weihnachten");
  assert.equal(staged.children.length,2,"no mutations in preview");
  const before=progressive.calls.filter(x=>x.options.method==="POST").length;
  await progressive.s.writeManagedCategory({action:"create",id:"new",label:"New"});
  await progressive.s.writeManagedTopic({action:"delete",id:"obst",confirm_id:"obst"});
  await progressive.s.writeCategoryTopicLink("unlink","jahreszeiten","weihnachten");
  assert.equal(progressive.calls.filter(x=>x.options.method==="POST").length,before);
  progressive.ids.newCategoryLabel.value="Draft";
  staged.open=true;staged.ontoggle();
  progressive.state.managerHold=false;progressive.state.pendingManagers.splice(0).forEach(x=>x.resolve());
  await progressive.s.managerRefreshBarrier;
  assert.equal(progressive.ids.verifiedTaxonomy.hidden,false,"both SHA-matched manager checks permit UI");
  assert.equal(progressive.ids.taxonomyPreview.hidden,true);
  assert.equal(progressive.ids.categoriesRows.children[2].children[3].open,true,"open disclosure preserved");
  assert.equal(progressive.ids.newCategoryLabel.value,"Draft","pending checks preserve unsaved form");
  progressive.state.managedTopics.registry_sha256="a".repeat(64);
  await progressive.s.refreshTaxonomyManagers();
  assert.equal(progressive.ids.verifiedTaxonomy.hidden,true,"digest mismatch fails closed");
  assert.equal(progressive.ids.taxonomyPreview.hidden,false,"preview remains readable after failure");
  await progressive.s.writeCategoryTopicLink("unlink","jahreszeiten","weihnachten");
  assert.equal(progressive.calls.filter(x=>x.options.method==="POST").length,before);
  progressive.state.managedTopics.enabled=false;
  await progressive.s.refreshTaxonomyManagers();
  assert.equal(progressive.ids.verifiedTaxonomy.hidden,true);
  assert.equal(progressive.ids.taxonomyPreviewRows.children.length,3,"failed capability never erases read-only taxonomy");

  const seasonalCreate=harness();await ready(seasonalCreate);
  seasonalCreate.state.managed={enabled:true,revision:1,registry_sha256:"f".repeat(64),
    categories:seasonalCreate.state.taxonomy.categories,
    counts:{tiere:{catalog:0,archive:0},lernen:{catalog:0,archive:0},jahreszeiten:{catalog:0,archive:0}}};
  seasonalCreate.state.managedTopics={enabled:true,revision:1,registry_sha256:"e".repeat(64),
    topics:[{id:"weihnachten",label:"Weihnachten",icon:"W",kind:"seasonal"}],
    counts:{weihnachten:{catalog:0,archive:0}}};
  await seasonalCreate.s.refreshTaxonomyManagers();
  const seasonAction=seasonalCreate.ids.categoriesRows.children[2].children[3].children.at(-1).children[2];
  seasonAction.onclick();
  assert.equal(seasonalCreate.ids.topicNewKind.value,"seasonal","season Category preselects seasonal kind");
  assert.equal(seasonalCreate.calls.filter(x=>x.options.method==="POST").length,0,
    "Create UI entry point does not link silently");
  const inactive=harness();await ready(inactive);await inactive.s.loadManagedCategories();
  assert.equal(inactive.ids.categoriesRows.hidden,true,"unavailable categories hide list");
  assert.equal(inactive.ids.categoriesCreate.hidden,true,"unavailable categories hide creation");
  h.ids.navToggle.onclick();assert.equal(h.ids.primaryNav.dataset.open,"true");assert.equal(h.ids.navToggle.attrs["aria-expanded"],"true");
  h.listeners.keydown({key:"Escape"});assert.equal(h.ids.primaryNav.dataset.open,"false");assert.equal(h.ids.navToggle.focused,true);
  h.ids.navToggle.onclick();h.ids.primaryNav.onclick({target:{closest:()=>({})}});
  assert.equal(h.ids.navToggle.attrs["aria-expanded"],"false");
  h.ids.navToggle.onclick();h.go("catalog");assert.equal(h.ids.primaryNav.dataset.open,"false");
  const opened=[];h.s.window.AdminAnalytics={open:page=>opened.push(page)};
  for(const page of ["overview","upload","catalog","categories","archive","activity","stats","traffic"]){
    h.go(page);assert.deepEqual(h.pages.filter(x=>!x.hidden).map(x=>x.dataset.page),[page]);
    assert.equal(h.navs.find(x=>x.dataset.nav===page).attrs["aria-current"],"page");
    assert.equal(opened.at(-1),page);
  }
  assert.equal(h.navs.some(x=>x.dataset.nav==="topics"),false,"Topics no longer appears in top navigation");
  assert.equal(h.pages.some(x=>x.dataset.page==="topics"),false,"Topics shares Categories view");
  assert.equal(h.navs.some(x=>x.dataset.nav==="origin"),false,"GoatCounter no longer has a separate navigation item");
  assert.equal(h.pages.some(x=>x.dataset.page==="origin"),false,"GoatCounter shares Traffic view");
  const categoryMarkup=html.slice(html.indexOf('data-page="categories"'),html.indexOf('data-page="activity"'));
  assert.match(categoryMarkup,/id="categoriesRows"[\s\S]*id="managedTopicsPanel"[\s\S]*id="topicsRows"/,"Topics follows Categories");
  assert.match(html,/id="categoriesRefresh"[^>]*>↻ Refresh all</,"one refresh for both");
  assert.equal(html.includes('id="topicsRefresh"'),false,"no duplicate Topics refresh");
  h.go("catalog");
  await ready(h);
  const categoryReads=h.calls.filter(x=>x.url==="/api/categories/manage").length;
  const topicReads=h.calls.filter(x=>x.url==="/api/topics/manage").length;
  h.go("categories");
  await ready(h);
  assert.equal(h.calls.filter(x=>x.url==="/api/categories/manage").length,categoryReads+1,"Categories loads on combined route");
  assert.equal(h.calls.filter(x=>x.url==="/api/topics/manage").length,topicReads+1,"Topics loads on combined route");
  await h.ids.categoriesRefresh.onclick();
  assert.equal(h.calls.filter(x=>x.url==="/api/categories/manage").length,categoryReads+2,"refresh Categories");
  assert.equal(h.calls.filter(x=>x.url==="/api/topics/manage").length,topicReads+2,"refresh Topics");
  h.go("catalog");h.go("topics");
  assert.equal(h.s.currentRoute,"categories","old #topics link opens Categories");
  assert.equal(h.s.location.hash,"#categories","old bookmark canonicalized");
  assert.equal(h.ids.managedTopicsHeading.focused,true,"old bookmark focuses Topics heading");
  assert.equal(h.navs.find(x=>x.dataset.nav==="categories").attrs["aria-current"],"page");
  h.go("catalog");h.go("origin");
  assert.equal(h.s.currentRoute,"traffic","old #origin link opens Traffic");
  assert.equal(h.s.location.hash,"#traffic","old GoatCounter bookmark canonicalized");
  assert.equal(h.navs.find(x=>x.dataset.nav==="traffic").attrs["aria-current"],"page");
  assert.equal(opened.at(-1),"traffic");
  h.go("catalog");assert.equal(h.ids.catalogGrid.children.length,24);
  h.ids.catalogNext.onclick();assert.equal(h.ids.catalogPageStatus.textContent,"2 / 3");assert.equal(h.ids.catalogGrid.children.length,24);
  h.ids.catalogNext.onclick();assert.equal(h.ids.catalogGrid.children.length,5);assert.equal(h.ids.catalogNext.disabled,true);
  h.ids.catalogSearch.value="Page 52";h.ids.catalogSearch.oninput();
  assert.equal(h.ids.catalogGrid.children.length,1);assert.equal(h.ids.catalogPageStatus.textContent,"1 / 1");
  h.ids.catalogSearch.value="missing";h.ids.catalogSearch.oninput();assert.match(h.ids.catalogGrid.innerHTML,/No matching/);
  h.ids.catalogSearch.value="";h.ids.catalogSearch.oninput();
  h.go("edit/0000001");assert.equal(h.ids.editTitle.value,"Page 1");assert.equal(h.layout.hidden,false);
  assert.equal(h.navs.find(x=>x.dataset.nav==="catalog").attrs["aria-current"],"page");
  h.ids.editTitle.value="Unsaved";
  const analyticsOpens=opened.length;
  h.go("stats");assert.equal(h.s.location.hash,"#edit/0000001");assert.equal(opened.length,analyticsOpens);
  assert.equal(h.state.confirmText,"You have unsaved changes. Leave this page?");
  h.go("archive");assert.equal(h.s.location.hash,"#edit/0000001");assert.equal(h.ids.editTitle.value,"Unsaved");
  h.state.confirm=true;h.go("archive");assert.equal(h.s.currentRoute,"archive");
  await h.s.deleteCatalogEntry(h.state.entries[0]);assert.match(h.state.prompts.at(-1),/^PERMANENT DELETION/);
  await h.s.restoreArchiveEntry(h.state.entries[0]);assert.match(h.state.prompts.at(-1),/^Restoring returns this entry/);
  h.state.answers=[h.state.entries[0].id,null];
  await h.s.permanentDeleteArchiveEntry(h.state.entries[0]);assert.match(h.state.prompts.at(-2),/^PERMANENT DELETION/);assert.equal(h.state.prompts.at(-1),"Second confirmation: type DELETE exactly");
  assert.equal(h.calls.filter(x=>["/api/catalog/archive","/api/catalog/delete","/api/catalog/restore","/api/archive/delete"].includes(x.url)).length,0,"cancelled confirmations do not write");
  h.go("edit/does-not-exist");assert.equal(h.layout.hidden,true);assert.equal(h.ids.editMissing.hidden,false);
  h.go("unknown");assert.equal(h.s.currentRoute,"overview");
  h.go("catalog");h.skip.onclick({preventDefault(){}});assert.equal(h.s.currentRoute,"catalog");assert.equal(h.ids.main.focused,true);

  h.go("edit/0000001");h.ids.editTitle.value="Changed";h.s.catalogEtag='"new-background-snapshot"';
  await h.ids.editForm.onsubmit({preventDefault(){}});
  const saved=h.calls.find(x=>x.url==="/api/catalog/edit");
  assert.equal(saved.options.headers["If-Match"],'"'+h.state.catalogSha+'"');
  assert.notEqual(saved.options.headers["If-Match"],h.state.etag,"weak edge ETag must not be reused for If-Match");
  assert.equal(saved.options.headers["X-Ausmalwiese-CSRF"],"fixture");
  assert.equal(JSON.parse(saved.options.body).title,"Changed");
  assert.deepEqual(JSON.parse(saved.options.body).categories,["tiere"]);
  assert.equal(JSON.parse(saved.options.body).taxonomy_sha256,"b".repeat(64));
  assert.equal(h.s.location.hash,"catalog");assert.match(h.ids.catalogFeedback.textContent,/saved/);

  h.go("catalog");h.s.err("old catalog error");assert.equal(h.ids.error.style.display,"block");h.state.answers=[h.state.entries[0].id,"DELETE"];await h.s.deleteCatalogEntry(h.state.entries[0]);
  const deleted=h.calls.findLast(x=>x.url==="/api/catalog/delete");assert.equal(deleted.options.headers["If-Match"],'"'+h.state.catalogSha+'"');assert.equal(JSON.parse(deleted.options.body).confirm_phrase,"DELETE");assert.equal(h.ids.error.style.display,"none");
  h.s.err("route-local error");h.go("archive");assert.equal(h.ids.error.style.display,"none");
  h.go("catalog");h.go("edit/0000002");h.ids.editTitle.value="Keep my draft";h.state.status=412;
  await h.ids.editForm.onsubmit({preventDefault(){}});
  assert.equal(h.ids.editTitle.value,"Keep my draft");
  assert.equal(h.ids.editSave.disabled,true);assert.match(h.ids.error.textContent,/The catalog has changed/);
  assert.equal(h.ids.error.focused,true);
  const writes=h.calls.filter(x=>x.url==="/api/catalog/edit").length;
  await h.ids.editForm.onsubmit({preventDefault(){}});
  assert.equal(h.calls.filter(x=>x.url==="/api/catalog/edit").length,writes);
  h.s.clearPublicationErr();assert.equal(h.ids.error.style.display,"block");
  h.go("catalog");h.go("edit/0000002");assert.equal(h.ids.editSave.disabled,false);
  const reload=harness();reload.s.location.hash="#edit/0000003";reload.s.routePage();await ready(reload);
  assert.equal(reload.ids.editTitle.value,"Page 3");
  // #1637: one activity card/entry, every ordered page and shared edit metadata.
  {
    const multi=harness();
    const makePages=(id,n)=>Array.from({length:n},(_,i)=>({preview:"/media/"+id+"/preview-"+(i+1)+".webp",print:"/media/"+id+"/print-"+(i+1)+".png"}));
    for(const [index,count] of [[1,2],[2,3],[3,12]])multi.state.entries[index].pages=makePages(multi.state.entries[index].id,count);
    multi.state.entries[4].activity_preview_error=true;
    multi.state.entries[5].pages=[{preview:"https://evil.invalid/x"},{preview:"/media/0000005/preview-2.webp"}];
    await ready(multi);multi.go("catalog");
    assert.equal(multi.ids.catalogGrid.children.length,24,"activities still occupy one pagination slot");
    const cards=multi.ids.catalogGrid.children;
    assert.equal(cards[0].children[0].tag,"img","legacy cover unchanged");
    for(const [index,count] of [[1,2],[2,3],[3,12]]){
      const card=cards[index],group=card.children[0];
      assert.match(card.className,/activity-card/);
      assert.equal(group.children.length,count);
      assert.equal(card.children[2].textContent,"ID: "+multi.state.entries[index].id+" · "+count+" pages");
      for(let i=0;i<count;i++){
        const [img,caption]=group.children[i].children;
        assert.equal(img.src,"https://ausmalwiese.de"+multi.state.entries[index].pages[i].preview);
        assert.equal(img.loading,"lazy");
        assert.equal(caption.textContent,"Page "+(i+1)+" of "+count);
        assert.match(img.alt,/Page /);
      }
    }
    for(const i of [4,5]){assert.match(cards[i].children[0].textContent,/unavailable/);assert.equal(cards[i].children[0].children.length,0)}
    multi.go("edit/0000002");
    assert.equal(multi.ids.editPreview.hidden,true);
    assert.equal(multi.ids.editActivityPreviews.hidden,false);
    assert.equal(multi.ids.editActivityPreviews.children[0].children.length,3);
    for(let i=0;i<3;i++)assert.equal(multi.ids.editActivityPreviews.children[0].children[i].children[0].src,"https://ausmalwiese.de"+multi.state.entries[2].pages[i].print);
    assert.equal(multi.ids.editReplacementStatus.hidden,false);assert.match(multi.ids.editReplacementStatus.textContent,/not active yet/);
    assert.match(multi.ids.editPreviewCaption.textContent,/3 pages/);
    const values=multi.s.editValues();
    assert.equal(values.id,"0000002");assert.equal(values.title,"Page 2");assert.ok(!("pages" in values));
    multi.go("edit/0000003");assert.equal(multi.ids.editActivityPreviews.children[0].children.length,12);
    multi.go("edit/0000004");assert.match(multi.ids.editActivityPreviews.children[0].textContent,/unavailable/);
    multi.go("edit/0000000");assert.equal(multi.ids.editActivityPreviews.hidden,true);assert.equal(multi.ids.editActivityPreviews.children.length,0);assert.equal(multi.ids.editPreview.hidden,false);assert.equal(multi.ids.editPreview.src,"https://ausmalwiese.de/media/0000000/print.png");assert.equal(multi.ids.editReplacementStatus.hidden,true);
    multi.go("edit/missing");assert.equal(multi.ids.editPreview.hidden,true);assert.equal(multi.ids.editActivityPreviews.children.length,0);
    multi.go("catalog");multi.ids.catalogNext.onclick();assert.equal(multi.ids.catalogGrid.children.length,24);
    assert.match(html,/\.activity-preview-grid\{[^}]*minmax\(min\(100%,72px\),1fr\)/);
    assert.match(html,/\.edit-preview \.activity-preview-grid\{[^}]*minmax\(min\(100%,110px\),1fr\)/);
  }
  // #1639: fixture-only replacement controls and exact confirmation binding.
  {
    const flow=harness(),token="a".repeat(32),prepared="c".repeat(64),requests=[];
    const id=flow.state.entries[1].id,old="/media/"+id+"/preview-2-"+"d".repeat(64)+".webp";
    const print="/media/"+id+"/print-2-"+"e".repeat(64)+".png";
    flow.state.entries[1].pages=[{preview:"/media/"+id+"/preview-1.webp",print:"/media/"+id+"/print-1.png"},{preview:old,print}];
    await ready(flow);flow.go("edit/"+id);
    let button=flow.ids.editActivityPreviews.children[0].children[1].children[2];
    assert.equal(button.textContent,"Replace page");assert.equal(button.disabled,true);
    assert.equal(flow.ids.editActivityPreviews.children[0].children[1].children[0].src,"https://ausmalwiese.de"+print);
    assert.equal(button.attrs["aria-describedby"],"editReplacementStatus");
    assert.match(flow.ids.editReplacementStatus.textContent,/not active yet/);
    assert.equal(flow.s.catalogPrintPath({...flow.state.entries[1],pages:[{print:"/media/"+id+"/print-2.png"}]},1),"");
    assert.equal(flow.s.catalogPrintPath({id,print:"https://evil.invalid/image.png"}),"");
    assert.equal(flow.s.catalogPrintPath({id,print:"/media/"+id+"/print-a4-safe-"+"f".repeat(64)+".png"}),"/media/"+id+"/print-a4-safe-"+"f".repeat(64)+".png");
    flow.s.catalogData.replacement_enabled=true;flow.s.populateEdit();
    button=flow.ids.editActivityPreviews.children[0].children[1].children[2];assert.equal(button.disabled,false);assert.equal(flow.ids.editReplacementStatus.hidden,true);
    let active=null;
    flow.s.adminFetch=async(url,opt)=>{
      requests.push({url,opt});
      if(url.endsWith("/active"))return {active};
      if(url.endsWith("/prepare"))return active={request_id:token,activity_id:id,page_index:2,old_preview:old,catalog_sha256:flow.state.catalogSha,state:"PREPARED",prepared:{sha256:prepared,size_bytes:100}};
      if(url.endsWith("/confirm")){active=null;return {state:"VERIFIED"}}
      if(url.endsWith("/cancel")){active=null;return {state:"CANCELLED"}}
      throw Error(url);
    };
    const originalFetch=flow.s.fetch;
    flow.s.fetch=async(url,opt)=>url.endsWith("/preview")?{ok:true,blob:async()=>({})}:originalFetch(url,opt);
    flow.s.FileReader=class{readAsDataURL(){this.result="data:image/png;base64,AA==";this.onload()}};
    await button.onclick();assert.equal(flow.ids.replaceDialog.open,true);assert.equal(flow.ids.replaceOld.src,"https://ausmalwiese.de"+print);flow.ids.replaceOld.onload();
    assert.equal(flow.ids.replaceTitle.textContent,"Replace page 2");
    assert.equal(flow.ids.replaceMeta.textContent,"ID "+id);
    assert.equal(flow.ids.replaceFilename.textContent,"No file selected");
    assert.equal(flow.ids.replacePrepare.disabled,true);
    // No accept attribute: Android must open the full document picker
    // (Downloads/Files), not only the gallery. Wrong types are rejected
    // in JS with a clear message instead.
    assert.ok(!/<input id="replaceFile"[^>]*accept=/.test(html),"replaceFile must not restrict the Android picker to the gallery");
    flow.ids.replaceFile.files=[{name:"photo.jpg",size:100}];flow.ids.replaceFile.onchange();
    assert.equal(flow.ids.replaceFilename.textContent,"No file selected");assert.equal(flow.ids.replacePrepare.disabled,true);
    assert.match(flow.ids.replaceStatus.textContent,/Choose a PNG file/);
    flow.ids.replaceFile.files=[{name:"corrected.png",size:100}];flow.ids.replaceFile.onchange();
    assert.equal(flow.ids.replaceFilename.textContent,"corrected.png");assert.equal(flow.ids.replacePrepare.disabled,false);
    flow.ids.replaceFile.files=[];flow.ids.replaceFile.onchange();assert.equal(flow.ids.replacePrepare.disabled,true);
    flow.ids.replaceFile.files=[{name:"corrected.png",size:100}];flow.ids.replaceFile.onchange();await flow.ids.replacePrepare.onclick();
    assert.equal(flow.ids.replaceConfirm.disabled,true);flow.ids.replaceNew.onload();assert.equal(flow.ids.replaceConfirm.disabled,false);
    await flow.ids.replaceConfirm.onclick();assert.equal(flow.ids.replaceDialog.open,false);
    assert.equal(flow.ids.replaceFilename.textContent,"No file selected");
    const confirm=requests.find(x=>x.url.endsWith("/confirm"));
    assert.equal(confirm.opt.headers["If-Match"],'"'+flow.state.catalogSha+'"');
    assert.deepEqual(JSON.parse(confirm.opt.body),{activity_id:id,page_index:2,prepared_sha256:prepared});
    flow.s.catalogData.replacement_enabled=true;flow.s.populateEdit();
    await flow.ids.editActivityPreviews.children[0].children[1].children[2].onclick();
    flow.ids.replaceFile.files=[{name:"corrected.png",size:100}];await flow.ids.replacePrepare.onclick();await flow.ids.replaceCancel.onclick();
    assert.equal(flow.ids.replaceDialog.open,false);assert.equal(requests.filter(x=>x.url.endsWith("/confirm")).length,1);assert.equal(requests.filter(x=>x.url.endsWith("/cancel")).length,1);
  }
  // Taxonomy expansion manifest (2026-12-20) stays internally consistent:
// new Topic ids unique, every new link points at a new or known Topic.
{
  const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,"../ops/admin/coloring-pages/taxonomy-expansion-20261220-v1.json"),"utf8"));
  const ids=manifest.new_topics.map(t=>t.id);
  assert.equal(new Set(ids).size,ids.length,"manifest topic ids unique");
  for(const t of manifest.new_topics){
    assert.equal(t.kind,"evergreen");
    assert.ok(t.label&&t.icon&&t.legacy_terms.length,"manifest topic complete: "+t.id);
  }
  const known=new Set([...ids,...Object.keys(manifest.alias_additions),"bauernhof"]);
  for(const link of manifest.new_links)
    assert.ok(known.has(link.topic),"manifest link topic known: "+link.topic);
  for(const id of ["buchstaben","menschen","babys","blockwelt","maerchen"])
    assert.ok(ids.includes(id),"manifest covers cluster topic "+id);
}
console.log("Admin navigation, pagination, deep links, dirty guard, save and stale-write regressions: PASS");
})().catch(error=>{console.error(error);process.exitCode=1});
