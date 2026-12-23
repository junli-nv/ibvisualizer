// Logic-level DOM checks using Node only. This does not replace visual browser QA.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.attrs={};this.textContent='';this.value='';}
 append(e){this.children.push(e);}
 replaceChildren(){this.children=[];}
 setAttribute(k,v){this.attrs[k]=v;}
 getAttribute(k){return this.attrs[k]===undefined?null:String(this.attrs[k]);}
 querySelector(tag){return descendants(this).find(e=>e.tag===tag)||null;}
}
const descendants=e=>e.children.flatMap(c=>[c,...descendants(c)]);
const ids=new Map(),get=id=>{if(!ids.has(id))ids.set(id,new Element(id));return ids.get(id);};
get('plane-filter').value='';
const html=fs.readFileSync(process.argv[2],'utf8');
const declaredIds=new Set([...html.matchAll(/\bid="([^"]+)"/g)].map(match=>match[1]));
const document={getElementById:id=>{assert(declaredIds.has(id)||id==='review-test','script references a removed DOM element: '+id);return get(id);},createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag)};
get('data').textContent=html.split('<script id="data" type="application/json">')[1].split('</script>')[0];
const script=html.split('</script><script>')[1].split('</script>')[0];
const context=vm.createContext({document,setTimeout,clearTimeout,console});
vm.runInContext(script,context);
const run=code=>vm.runInContext(code,context);
const devices=()=>architectureDevices();
const namedCard=name=>devices().find(e=>e.attrs['aria-label']?.endsWith(' '+name));

const rows=()=>descendants(get('detail')).filter(e=>e.tag==='tbody').flatMap(e=>e.children);
const text=e=>[e.textContent,...e.children.map(text)].join(' ');
const architectureDevices=()=>descendants(get('architecture')).filter(e=>e.className?.split(' ').includes('architecture-device'));
// Check combined findings, not only individual warning types. A connection can
// be both non-Active and below the structural-peer parallel-link reference.
run(`{
 const entries=new Map();
 for(const f of findings){
  const c=issueConnection(f);if(!c)continue;
  if(!entries.has(c.id))entries.set(c.id,{...c,items:[]});entries.get(c.id).items.push(f);
 }
 for(const entry of entries.values())for(const owner of [null,...entry.peers]){
  const models=reviewModels(entry.items,owner),expected=new Set();
  for(const f of entry.items){
   for(const observed of f.observed||[])for(const l of D.links)if(l.a.node===observed.a.node&&l.b.node===observed.b.node||l.a.node===observed.b.node&&l.b.node===observed.a.node)expected.add(l.id);
   if(['unobserved-peer-pattern','parallel-link-deficit'].includes(f.status))
    for(const l of D.links)if(f.nodes.includes(l.a.node)&&f.nodes.includes(l.b.node))expected.add(l.id);
  }
  const actual=models.flatMap(m=>m.rows.flatMap(r=>r.actual.map(a=>a.link.id)));
  if(new Set(models.map(m=>m.title)).size!==models.length)throw Error('Repeated connection unit option');
  if(actual.length!==expected.size||new Set(actual).size!==actual.length||actual.some(id=>!expected.has(id)))
   throw Error('Combined findings lost or duplicated observed links');
 }
}`);
const assertFullSwitchNames=()=>{
 for(const card of architectureDevices().filter(e=>e.className.split(' ').includes('architecture-switch-device'))){
  const name=card.children.find(e=>e.className==='architecture-name');
  assert.equal(name.textContent,run('groups.get('+JSON.stringify(card.attrs['data-group'])+').label'),'switch cards retain the full device name');
  assert(card.children.some(e=>e.className==='architecture-model'&&e.textContent.startsWith('Model: ')),
   'overview, center and neighbor switch cards show a separate source-model label');
 }
};
assertFullSwitchNames();
assert.equal(run('selected'),null,'the page must start with the whole architecture, not a selected switch');
assert(get('switch-selection').hidden,'neighbor details start hidden');
assert(!html.includes('Collection info and advanced settings'));
assert.equal((html.match(/id="group-device-input"/g)||[]).length,1,'search and hostlist selection share one input');
assert(!html.includes('id="apply-group-review"'),'no second apply step');
assert(!html.includes('id="group-device-search"')&&!html.includes('id="group-device-names"'));
for(const id of ['advanced-view','search','chassis','meta','stats','state-summary','check-coverage','connection-view','focus-switch','simple-graph','selection-sketch','connectivity','reset','group-clear-draft','graph','hierarchy','expand-hosts','fit-graph','zoom-graph','show-nonactive','all-layers'])assert(!html.includes('id="'+id+'"'),'removed duplicate control '+id);
const expectedLayers=process.argv[3]==='ambiguous-access'?[1,0,-1,-2]:
 ['layers','navigation','group','switch-group'].includes(process.argv[3])?[2,1,0,-1]:
 ['simple','field','lateral','host-count','pair-issues','parallel','peer-gap','models','ibdiagnet','state-review','partial-access','fnm-management','name-inferred'].includes(process.argv[3])||process.argv[3].startsWith('capacity-')?[1,0,-1]:[0,-1];
assert.deepEqual(get('architecture').children.filter(e=>e.className==='architecture-tier').map(e=>e.attrs['data-layer']),expectedLayers);
const widths=get('architecture').children.filter(e=>e.className==='architecture-tier'&&e.attrs['data-layer']!==-2).map(e=>Number.parseFloat(e.style.width));
assert(widths.every((width,i)=>width>=60&&width<=100&&(!i||width>widths[i-1])),'tiers retain a wider trapezoid, increasing toward the bottom');
// Slurm-style input expands before matching, preserving zero padding and rejecting invalid ranges.
assert.deepEqual(Array.from(run('expandDeviceList("HGX[082,138,609,619,654],HGX[390-443]")')),['HGX082','HGX138','HGX609','HGX619','HGX654',...Array.from({length:54},(_,i)=>'HGX'+(390+i))]);
assert.deepEqual(Array.from(run('expandDeviceList("HGX[008-010],HGX009")')),['HGX008','HGX009','HGX010']);
assert.deepEqual(Array.from(run('expandDeviceList("rack[1-2]node[01-02]")')),['rack1node01','rack1node02','rack2node01','rack2node02']);
for(const invalid of ['HGX[082','HGX082]','HGX[[082]]','HGX[9-2]','HGX[082,,138]','HGX[x-y]','HGX[1-10001]'])assert.throws(()=>run('expandDeviceList('+JSON.stringify(invalid)+')'));
// Hosts are browsable from the overview, with bounded rendering and reversible navigation.
const hostToggle=()=>descendants(get('architecture')).find(e=>e.className==='architecture-host-toggle');
const hostCards=()=>architectureDevices().filter(e=>e.className.split(' ').includes('architecture-host-device'));
assert(hostToggle());assert.equal(hostCards().length,0);
hostToggle().onclick();assert(hostCards().length>0&&hostCards().length<=48);
const allHostCount=run('[...groups.values()].filter(g=>g.kind!=="Switch"&&!g.nodes.every(n=>n.internal)&&groupInPlane(g)).length');
assert.equal(hostCards().length,Math.min(48,allHostCount));
const firstHost=hostCards()[0],hostId=firstHost.attrs['data-group'];
assert.match(text(firstHost),/\d+ adapters · \d+ switches/);
firstHost.onclick();assert.equal(run('selected'),hostId);
assert.equal(get('architecture').children.find(e=>e.attrs['data-position']==='center').attrs['data-layer'],-1);
get('architecture-back').onclick();assert.equal(run('selected'),null);assert(hostCards().some(e=>e.attrs['data-group']===hostId));
assert(!descendants(get('architecture')).some(e=>e.tag==='input'),'expanded Hosts uses the unified selector, with no second search box');
hostToggle().onclick();assert.equal(hostCards().length,0);
// Review diagrams are lazy, draw every available unit/model, and retain raw evidence separately.
for(const explanation of descendants(get('findings')).filter(e=>e.tag==='details'&&e.children[0]?.textContent==='Why this needs review')){
 assert(!explanation.querySelector('svg'));explanation.open=true;explanation.ontoggle();
 assert(explanation.querySelector('svg'));
 const selector=explanation.querySelector('select');
 for(const option of selector.children){selector.value=option.value;selector.onchange();assert(explanation.querySelector('svg'));}
}
// Reference-only endpoints must never invent a physical remote port.
assert(run('reviewModels(findings,null).every(m=>m.rows.every(r=>(!r.gap||r.gap.port===null)&&(!m.referenceTitle?.startsWith("Peer-majority")||r.reference.port===null)))'));
// Exercise all model types even if their owners are beyond the first issue page.
run('drawReviewDiagrams(document.getElementById("review-test"),findings,null)');
const reviewSelect=get('review-test').querySelector('select');
for(const option of reviewSelect.children){reviewSelect.value=option.value;reviewSelect.onchange();assert(get('review-test').querySelector('svg'));}
if(process.argv[3]==='name-inferred'){
 const card=namedCard('box-LF-00:model/U1');
 assert(card);assert.equal(card.attrs['data-layer'],0);
 assert.match(text(card),/Role inferred from name · user accepted · unverified/);
 assert.match(card.title,/original structural role unresolved/);
 assert.match(card.title,/candidate layers 0 \/ 2/);
 assert.match(text(get('scan-source-note')),/1 switch GUID roles use user-accepted name hypotheses, not verified design/);
 assert.equal(run('Object.keys(D.role_overrides).length'),0,'name acceptance is not a manual role assignment');
 assert.equal(run('topology.switches.filter(r=>r.role_source==="name-inferred").length'),1);
 assert(!architectureDevices().some(e=>e.attrs['data-layer']===2),'name acceptance does not invent a Core');
 card.onclick();
 assert.match(text(architectureDevices().find(e=>e.className.includes('selected'))),/Role inferred from name/);
 get('show-selected-ports').onclick();assert(rows().length>0);
 get('architecture-overview').onclick();
 assert.match(text(namedCard('box-LF-00:model/U1')),/Role inferred from name/);
}else if(process.argv[3]==='fnm-management'){
 assert.equal(run('managementLinks.size'),2);assert.equal(run('D.links.length'),9);
 const leaf=namedCard('demo-leaf');assert(leaf);assert(!leaf.className.includes('high-risk'));
 leaf.onclick();
 assert.equal(run('switchPortCounts(groups.get(selected)).up'),2);
 assert.equal(run('switchPortCounts(groups.get(selected)).down'),2);
 assert.equal(run('switchPortCounts(groups.get(selected)).management'),2);
 assert.match(text(get('selection-counts')),/2 FNM management ports \(excluded\)/);
 assert.match(text(get('selected-neighbors')),/FNM management connections are excluded/);
 assert.equal(run('[...focusNeighbors(groups.get(selected)).other.values()].flatMap(i=>i.links).length'),2);
 assert.equal(run('[...focusNeighbors(groups.get(selected)).down.values()].some(i=>i.g.label==="controller")'),false);
 get('show-selected-ports').onclick();
 assert.match(text(get('capacity')),/Excluded FNM management ports/);
 assert.match(text(get('capacity')),/within-reported-capacity/);
 assert.match(text(get('detail')),/FNM1/,'raw management records remain available');
 const other=descendants(get('selected-neighbors')).find(e=>e.className==='connection-review-action'&&e.attrs['data-direction']==='other');
 other.onclick();assert.equal(rows().length,2);assert.match(text(get('detail')),/controller HCA-7/);
}else if(['partial-access','ambiguous-access'].includes(process.argv[3])){
 const card=namedCard('wrong-SPINE-0'),partial=process.argv[3]==='partial-access';
 assert(card);assert.equal(card.attrs['data-layer'],partial?0:-2);
 assert.match(text(card),partial?/Role inferred · alternative retained/:/Role unresolved · review layer evidence/);
 assert(!architectureDevices().some(e=>e.attrs['data-layer']===2),'hop distance must not create a false Core row');
 assert.match(card.title,/candidate layers 0 \/ 2/);
 assert.match(text(card),/Name suggests Spine · source-name clue only/,'name hints prompt review without overriding structural evidence');
 if(partial)assert.match(card.title,/support 3\/3/);
 card.onclick();
 const center=architectureDevices().find(e=>e.className.includes('selected'));
 assert.match(text(center),partial?/Role inferred/:/Role unresolved/);
 assert(!architectureDevices().some(e=>e.attrs['data-layer']===2));
 assert.equal(run('(topology.capacity||[]).filter(c=>c.role==="spine").length'),0,'an ambiguous upper role cannot create top-Spine capacity risks');
}else if(process.argv[3]==='ibdiagnet'){
 assert.equal(run('D.ports.length'),16);assert.equal(run('D.links.length'),7);
 assert.match(text(get('scan-source-note')),/2026-12-01T07:41:12\+00:00/);
 assert.match(text(get('scan-source-note')),/Physical port\/cable mapping across units remains unverified/);
 assert(!/NaN|Infinity/.test(text(get('switch-model-guide'))));
 assert.match(text(get('switch-model-guide')),/sw1p1/);
 assert.equal(run('reviewPortLabel("0x0000000000000001","sw37p1")'),'Q3400_RA · Port label sw37p1');
 assert(run('comparePort("sw2p1","sw10p1")<0'));
 assert.equal(run('hostConnections(groups.get("host:demo-01")).adapters.length'),1);
 assert.equal(run('hostConnections(groups.get("host:demo-01")).links.length'),2);
 for(const unit of ['U1','U2']){
  run('document.getElementById("plane-filter").value=topology.components.find(c=>c.unit==="'+unit+'").id; draw();');
  assert.equal(run('hostConnections(groups.get("host:demo-01")).links.length'),1);
  run('showPorts(new Set(["0x0000000000000011"]),"Adapter source")');
  assert.equal(rows().length,1,'same CA label must resolve only to the current unit record');
  assert.match(text(rows()[0]),new RegExp('/'+unit));
  assert.match(text(rows()[0]),/ibB3D0F0HCA0p1s3/);
 }
 run('document.getElementById("plane-filter").value=""; draw();showPorts(new Set(["0x0000000000000011"]),"All units")');
 assert.equal(rows().length,2);
 run('var labelLinks=D.links.filter(l=>[l.a.node,l.b.node].includes("0x0000000000000011")); var labelFinding={status:"not-active",observed:labelLinks}; var labelModels=reviewModels([labelFinding],groups.get("host:demo-01"));');
 assert.equal(run('labelModels.reduce((n,m)=>n+m.rows.length,0)'),2);
 for(let index=0;index<run('labelModels.length');index++){
  get('review-test').replaceChildren();run('reviewWiring(document.getElementById("review-test"),labelModels['+index+'],labelModels['+index+'].rows)');
  assert.match(text(get('review-test')),/Port label sw1p1/);
 }
}else if(process.argv[3]==='state-review'){
 const guide=text(get('port-state-guide'));
 for(const name of ['Down','Initialize','Armed','Active','Sleep','Polling','Disabled','PortConfigurationTraining','LinkUp','LinkErrorRecovery','PhyTest','Disabled by chassis manager','NoChange','Unknown / ?(n)'])assert(guide.includes(name));
 run('var stateProblem=findings.find(f=>["not-active","physical-state-review"].includes(f.status));var stateOwner=groups.get(membership.get("0x0000000000000001"));');
 for(const owner of ['null','stateOwner','groups.get(membership.get("0x0000000000000003"))']){
  run('var stateModels=reviewModels([stateProblem],'+owner+');');
  assert.equal(run('stateModels.length'),1);
  assert.equal(run('stateModels[0].rows.flatMap(r=>r.actual).length'),2,'state review must include the healthy parallel connection');
  assert.equal(run('reviewPairSummary(stateModels[0])[0].observed'),2);
  assert.equal(run('reviewPairSummary(stateModels[0])[0].ready'),1);
  run('drawReviewDiagrams(document.getElementById("review-test"),[stateProblem],'+owner+')');
  assert.equal(get('review-test').querySelector('select').children.length,1);
  const paths=descendants(get('review-test')).filter(e=>e.attrs.class==='review-wire');
  assert.equal(paths.length,2);
  assert.equal(paths.filter(p=>p.attrs.stroke==='#3c8c79').length,1);
  assert.equal(paths.filter(p=>p.attrs.stroke==='#c08b29').length,1);
  assert(!descendants(get('review-test')).some(e=>e.attrs.class==='review-candidate-wire'),'an observed non-ready connection must not become a missing candidate');
  assert.match(text(get('review-test')),/What to verify/);
  assert.match(text(get('review-test')),/Ready \(Active \/ LinkUp\)/);
  assert(run('[...stateModels[0].stateEvidence.values()].every(r=>document.getElementById("review-test").children.length&&r.interpretation&&r.guidance)'));
  for(const path of paths){path.onclick();assert.equal(rows().length,1);assert.match(text(rows()[0]),/LinkUp/);}
 }
 run('document.getElementById("plane-filter").value=topology.components.find(c=>c.unit==="U2").id;draw();');
 assert(!run('findingInScope(stateProblem)'));
 assert(!text(get('findings')).includes('physical-state concerns'));
}else if(process.argv[3]==='models'){
 const guide=text(get('switch-model-guide'));
 assert.match(guide,/144 native 800 Gb\/s data ports over 72 OSFP cages/);
 assert.match(guide,/64 native 400 Gb\/s data ports over 32 OSFP cages/);
 for(const name of ['Q9999','constructor','Q3400_RA_FAKE','Not reported']){
  const card=get('switch-model-guide').children.find(e=>e.attrs['data-model']===name);
  assert(card);assert.match(text(card),/Hardware specification unknown/);
  assert(!card.querySelector('svg'),'unknown models must not inherit a known panel sketch');
 }
 assert.match(guide,/observed IB port IDs: 1–108/);
 assert.match(guide,/not OSFP cage numbers/);
 assert.equal(run('reviewPortLabel("0x0000000000000001",108)'),'Q3400_RA · IB port 108');
 assert.equal(run('switchModelReference("Q3400_RA").ports'),144);
 assert.equal(run('switchModelReference("QM9700").ports'),64);
 assert.equal(run('reportedSwitchModel({kind:"CA",description:"host:Q3400_RA/U4"})'),null);
 assert.match(text(namedCard('MF0;guide-leaf-0:Q3400_RA/U4'.replace('MF0;',''))),/Model: Q3400_RA/);
 architectureDevices().find(e=>e.attrs['data-layer']===0).onclick();assertFullSwitchNames();
 assert(architectureDevices().some(e=>e.className.includes('selected')));
}else if(['parallel','peer-gap'].includes(process.argv[3])){
 const expected=process.argv[3]==='parallel'?15:0;
 for(const owner of ['null', 'groups.get(membership.get("0x0000000000000001"))', 'groups.get(membership.get("0x0000000000000005"))']){
  run('var comparisonFinding=findings.find(f=>f.status==="'+(expected?'parallel-link-deficit':'unobserved-peer-pattern')+'"); var countModel=reviewModels([comparisonFinding],'+owner+')[0];');
  assert.equal(run('countModel.comparisons[0].observed'),expected);
  if(expected)assert.deepEqual(Array.from(run('countModel.comparisons[0].references')),[16]);
  assert.equal(run('countModel.rows.reduce((n,r)=>n+r.actual.length,0)'),expected);
  assert(run('countModel.rows.every(r=>Number.isInteger(r.local.port)&&r.actual.every(a=>Number.isInteger(a.end.port)))'));
  get('review-test').replaceChildren();run('reviewWiring(document.getElementById("review-test"),countModel,countModel.rows)');
  const wires=descendants(get('review-test')).filter(e=>e.attrs.class==='review-wire');
  assert.equal(wires.length,expected,'draw exactly the observed links, without an additional suggested cable');
  assert(wires.every(w=>w.attrs['data-kind']==='observed'));
  for(const wire of wires){wire.onclick();assert.equal(rows().length,1,'a wire opens only its own endpoint records');}
  run('drawReviewDiagrams(document.getElementById("review-test"),[comparisonFinding],'+owner+')');
  assert.match(text(get('review-test')),/missing cable count and port mapping are unconfirmed/);
  assert(!descendants(get('review-test')).some(e=>e.attrs['data-kind']==='gap'));
  const candidates=descendants(get('review-test')).filter(e=>e.attrs.class==='review-candidate-wire');
  assert.equal(candidates.length,1,'one device-pair suggestion, distinguished from the observed cables');
  assert.equal(candidates[0].attrs['data-kind'],'inferred-gap');
  assert.equal(candidates[0].attrs['stroke-dasharray'],'7 5');
  assert.equal(candidates[0].onclick,undefined,'a hypothesis cannot open fabricated endpoint records');
  assert.match(text(get('review-test')),/Port unknown · inferred endpoint/);
  assert.match(text(get('review-test')),expected?/1 fewer than peer reference/:/count unknown/);
  assert.equal(descendants(get('review-test')).filter(e=>e.tag==='svg').length,1,'one combined evidence diagram, without a second empty observed diagram');
  assert.match(text(get('review-test')),/Connection evidence/);
  assert(!text(get('review-test')).includes('Observed wiring'));
  assert.equal(descendants(get('review-test')).filter(e=>e.attrs.class==='review-wire').length,Math.min(expected,8),
   'the candidate does not change the number of observed wires on the page');
  if(expected){
   descendants(get('review-test')).find(e=>e.tag==='button'&&e.textContent==='Next').onclick();
   assert.equal(descendants(get('review-test')).filter(e=>e.attrs.class==='review-wire').length,7);
   assert.equal(descendants(get('review-test')).filter(e=>e.attrs.class==='review-candidate-wire').length,1);
   assert.match(text(get('review-test')),/9–15 of 15/,'candidate rows do not inflate the observed pagination');
  }else assert(!text(get('review-test')).includes('0 results'),'candidate-only evidence must not show an empty observed result panel');
  if(expected){
   run('var mixedLink=countModel.rows[0].actual[0].link; mixedLink.active=false; mixedLink.observations.forEach(r=>r.state="Initialize"); var stateFinding={status:"not-active",observed:[mixedLink]};');
   for(const order of ['[stateFinding,comparisonFinding]','[comparisonFinding,stateFinding]']){
    run('var mixedModels=reviewModels('+order+','+owner+');');
    assert.equal(run('mixedModels.length'),1,'one unit must combine observed state and peer-count issues');
    assert.equal(run('mixedModels[0].rows.reduce((n,r)=>n+r.actual.length,0)'),expected,'the same observed link is drawn only once across findings');
    assert.equal(run('mixedModels[0].comparisons.length'),1);
    run('drawReviewDiagrams(document.getElementById("review-test"),'+order+','+owner+')');
    assert.equal(get('review-test').querySelector('select').children.length,1,'no duplicate unit option');
    assert.match(text(get('review-test')),/Initialize/,'state evidence survives merging');
    assert.equal(descendants(get('review-test')).filter(e=>e.attrs.class==='review-candidate-wire').length,1);
   }
  }
 }
}else if(process.argv[3]==='pair-issues'){
 const entries=()=>get('findings').children.filter(e=>e.className?.includes('issue-group'));
 const assertPair=()=>{
  assert.equal(entries().length,1,'all unit warnings belong to one connection entry');
  assert.equal(entries()[0].children[0].textContent,'leaf-0 ↔ spine-0');
  assert.match(text(entries()[0]),/1 connections seen but not Active/);
  assert.match(text(entries()[0]),/3 possible missing connections/);
  assert.equal(run('findings.filter(f=>findingInScope(f)&&groupFindingRelation(f)&&(!selected||findingTouchesGroup(f,groups.get(selected)))).length'),4);
 };
 assertPair();
 get('group-device-input').value='host-0';run('selectDeviceMatches()');assertPair();
 namedCard('leaf-0').onclick();assertPair();
 const explanation=entries()[0].children.find(e=>e.tag==='details');explanation.open=true;explanation.ontoggle();
 const selector=explanation.querySelector('select');
 assert.equal(selector.children.length,4,'all four unit evidence models remain available');
 get('finding-filter').value='observation';run('showFindings()');
 assert.equal(entries().length,1);assert(!text(entries()[0]).includes('possible missing'));
 get('finding-filter').value='inferred';run('showFindings()');
 assert.equal(entries().length,1);assert(!text(entries()[0]).includes('not Active'));
 get('finding-filter').value='';run('showFindings()');assertPair();
 entries()[0].children.find(e=>e.tag==='button'&&e.textContent==='Explore spine-0').onclick();
 assert.match(text(get('issues-title')),/spine-0/);assertPair();
 get('architecture-back').onclick();assert.match(text(get('issues-title')),/leaf-0/);assertPair();
}else if(process.argv[3].startsWith('capacity-')){
 const leaf=architectureDevices().find(e=>e.attrs['aria-label'].endsWith(' capacity-leaf'));
 const spine=architectureDevices().find(e=>e.attrs['aria-label'].endsWith(' capacity-spine'));
 assert(!spine.className.includes('high-risk'),'a top-tier Spine without Core must not be called a capacity bottleneck');
 if(process.argv[3]==='capacity-high'){
  assert(leaf.className.includes('high-risk'));assert.match(text(leaf),/bottleneck/);
  assert.match(text(get('issues-summary')),/potential capacity bottlenecks/);
 }else if(process.argv[3]==='capacity-balanced'){
  assert(!leaf.className.includes('review'));assert(!leaf.className.includes('high-risk'));
  assert.match(text(get('issues-summary')),/No reportable issue/);
 }else{
  assert(leaf.className.includes('review'));assert(!leaf.className.includes('high-risk'));
  assert.match(text(get('issues-summary')),/more down ports than up ports/);
 }
 spine.onclick();
 const leafPeer=namedCard('capacity-leaf');assert(leafPeer);assert.equal(leafPeer.attrs['data-review-scope'],'connection');
 assert(!leafPeer.className.includes('review'),'unrelated whole-switch capacity must not mark this healthy pair');assert(!leafPeer.className.includes('high-risk'));
 assert.equal(leafPeer.attrs['data-connection-status'],'observed-active');assert.match(text(leafPeer),/Connections here: Active/);
 if(process.argv[3]==='capacity-high'){
  assert.match(text(leafPeer),/Device-wide capacity risk/);leafPeer.onclick();
  const center=architectureDevices().find(e=>e.attrs['data-basis']==='focus');assert(center.className.includes('high-risk'));
  assert.match(text(get('issues-summary')),/potential capacity bottlenecks/);
 }
 }else if(process.argv[3]==='connection-conflict'){
 namedCard('Leaf-1').onclick();
 const changed=namedCard('demo-03'),unchanged=namedCard('demo-01');
 assert(changed.className.includes('high-risk'));assert.match(text(changed),/state \/ evidence review/);
 assert(!unchanged.className.includes('review'));assert.equal(unchanged.attrs['data-connection-status'],'observed-active');
}else if(process.argv[3]==='lateral'){
 const card=architectureDevices().find(e=>e.attrs['aria-label'].endsWith(' wrong-SPINE-0'));card.onclick();
 const other=get('architecture').children.find(e=>e.attrs['data-position']==='other');
 assert(other);assert.match(text(other),/wrong-SPINE-1/);
 assert.match(text(get('issues-summary')),/outside the inferred layer pattern/);
 const peer=descendants(other).find(e=>e.tag==='button');assert(peer.className.includes('review'),'a same-layer link warning belongs to this pair');
 const lateralRecord=descendants(get('selected-neighbors')).find(e=>e.attrs['data-peer']===peer.attrs['data-group']);assert(lateralRecord);lateralRecord.onclick();assert.equal(rows().length,1);
 peer.onclick();
 assert.match(text(get('architecture-title')),/wrong-SPINE-1/);get('architecture-back').onclick();
 assert.match(text(get('architecture-title')),/wrong-SPINE-0/);
 }else if(process.argv[3]==='host-count'){
 hostToggle().onclick();namedCard('HGX082').onclick();
 const assertHost=(connections,connected,unready)=>{
  assert.match(text(get('selection-counts')),new RegExp('8 network adapters · '+connected+' with observed connections.*'+connections+' reported connection records'));
  assert.match(text(get('selection-counts')),new RegExp(unready+' state / evidence review'));
  assert(!text(get('selection-counts')).includes('down'));assert(!html.includes('id="selection-sketch"'));
  const center=get('architecture').children.find(e=>e.attrs['data-position']==='center');assert.match(text(center),/8 adapters/);assert(!text(center).includes('↓'));
  assert.equal(get('selected-neighbors').children.length,1);
 };
 assertHost(29,8,1);get('show-selected-ports').onclick();assert.equal(rows().length,29);
 assert.equal(descendants(get('host-adapters')).filter(e=>e.tag==='tbody').flatMap(e=>e.children).length,8);
 const row=()=>descendants(get('host-adapters')).find(e=>e.tag==='tr'&&text(e).includes('rdma_7'));
 assert.match(text(row()),/Initialize/);assert.equal((text(row()).match(/Not observed/g)||[]).length,3);
 get('plane-filter').value=run('topology.components.find(c=>c.unit==="U1").id');get('plane-filter').onchange();assertHost(8,8,1);get('show-selected-ports').onclick();assert.equal(rows().length,8);
 get('plane-filter').value=run('topology.components.find(c=>c.unit==="U2").id');get('plane-filter').onchange();assertHost(7,7,0);get('show-selected-ports').onclick();assert.equal(rows().length,7);assert(!text(get('detail')).includes('/U1'));assert.match(text(row()),/Not observed/);
 const connectedLeaf=architectureDevices().find(e=>e.attrs['data-layer']===0);connectedLeaf.onclick();get('show-selected-ports').onclick();
 const capacityRows=descendants(get('capacity')).filter(e=>e.tag==='tbody').flatMap(e=>e.children);assert.equal(capacityRows.length,1);assert.match(text(capacityRows[0]),/U2/);

}else if(process.argv[3]==='simple'){
 assert(!get('evidence-panel').open);
 namedCard('wrong-SPINE-0').onclick();
 const missingPeer=namedCard('wrong-LEAF-0'),inactivePeer=namedCard('wrong-LEAF-1');
 assert(missingPeer.className.includes('review'));assert.match(text(missingPeer),/possible gaps/);
 assert(inactivePeer.className.includes('review'));assert.match(text(inactivePeer),/state \/ evidence review/);
 assert(!get('evidence-panel').open,'choosing a switch must not expose full port tables');
 const action=direction=>descendants(get('selected-neighbors')).find(e=>e.className==='connection-review-action'&&e.attrs['data-direction']===direction);
 assert.match(text(action('up')),/flagged connections \(2\)/);
 action('up').onclick();assert(get('evidence-panel').open);
 assert.equal(rows().length,2,'show one non-Active circuit and one gap, not healthy circuits');
 const all=descendants(get('detail')).find(e=>e.tag==='button'&&e.textContent==='Show all 3 observed connections');
 assert(all);all.onclick();assert.equal(rows().length,4);
 action('down').onclick();assert.equal(rows().length,1);
}else if(process.argv[3]==='layers'){
 assert.equal(architectureDevices().length,10);
 const coreCard=architectureDevices().find(e=>e.attrs['data-layer']===2),spineCard=architectureDevices().find(e=>e.attrs['data-layer']===1);
 assert.equal(coreCard.attrs['data-up'],0);assert.equal(coreCard.attrs['data-down'],4);
 assert.equal(spineCard.attrs['data-up'],2);assert.equal(spineCard.attrs['data-down'],4);
 const card=architectureDevices().find(e=>e.attrs['data-layer']===0);
 assert.equal(card.attrs['data-up'],4);assert.equal(card.attrs['data-down'],2);
 card.onclick();assert(!get('switch-selection').hidden);
 assert.equal(architectureDevices().length,7,'selecting a Leaf must show its four Spines, itself and its two hosts');
 assert.match(text(get('selected-neighbors')),/box-b-/);assert.match(text(get('selected-neighbors')),/host-/);
 get('architecture-overview').onclick();assert(get('switch-selection').hidden);
 assert.equal(devices().length,10);
 namedCard('box-a-0').onclick();assert(get('evidence-panel').hidden);get('show-selected-ports').onclick();
 assert.equal(rows().length,6,'source records include both uplinks and downlinks');
 assert.match(text(get('capacity')),/0.50:1/);
 namedCard('box-b-0').onclick();get('show-selected-ports').onclick();
 assert.equal(rows().length,6,'Spine source records include both directions');
 const up=descendants(get('selected-neighbors')).find(e=>e.className==='connection-review-action'&&e.attrs['data-direction']==='up');
 up.onclick();assert.equal(rows().length,1,'direction review shows only the non-Active uplink');
 get('architecture-overview').onclick();assert.equal(devices().length,10);
 }else if(process.argv[3]==='group'){
 const before=run('findings.filter(f=>findingInScope(f)).length');
 get('group-review').open=true;get('group-review').ontoggle();
 get('group-device-input').value='host-0';get('group-device-input').oninput();
 const check=descendants(get('group-device-list')).find(e=>e.tag==='input');assert(check);check.checked=true;check.onchange();
 assert.equal(run('reviewNodes.size'),1);
 get('group-device-input').value='host-';get('group-device-input').oninput();assert.equal(get('group-list-view').value,'all');
 assert.equal(descendants(get('group-device-list')).filter(e=>e.tag==='input').length,8);
 get('group-select-names').onclick();assert.equal(run('reviewNodes.size'),8);assert.equal(get('group-list-view').value,'selected');assert.match(text(get('group-name-status')),/8 matching devices selected/);
 assert.equal(run('reviewSeedIds.size'),8);
 get('group-device-input').value='host-0';get('group-device-input').oninput();get('group-select-names').onclick();assert.equal(run('reviewNodes.size'),1);
 get('group-device-input').value='host-[0-1],not-a-device';get('group-select-names').onclick();
 assert.match(text(get('group-name-status')),/Not found: not-a-device/);assert.equal(run('reviewNodes.size'),1,'unmatched lists must not silently select a subset');
 get('group-device-input').value='host-[0-1]';get('group-select-names').onclick();
 assert.equal(get('group-list-view').value,'selected');assert.equal(get('group-device-input').value,'');
 const selectedChecks=()=>descendants(get('group-device-list')).filter(e=>e.tag==='input');
 assert.equal(selectedChecks().length,2);assert(selectedChecks().every(e=>e.checked));
 assert.equal(run('reviewSeedIds.size'),2,'matching a list immediately updates the topology');
 assert.match(text(get('group-name-status')),/Reviewing 2 devices now/);
 selectedChecks()[1].checked=false;selectedChecks()[1].onchange();assert.equal(selectedChecks().length,1);
 assert.equal(run('reviewSeedIds.size'),1);assert(!run('reviewGroupIds.has("host:host-1")'),'other hosts on the same Leaf are excluded');
 const hostEdge=get('architecture').children.find(e=>e.attrs['data-link-scope']==='selected-host');assert.equal(hostEdge.attrs['data-count'],1);assert.match(text(hostEdge),/Selected-host connections/);
 assert(get('architecture').children.some(e=>e.attrs['data-link-scope']==='shared-upstream'&&text(e).includes('Shared upstream links')));
 assert(run('topology.capacity.find(c=>N.get(c.node).description==="box-a-0").downlink_ports===2'),'shared-switch capacity keeps the unselected host contribution');
 assert(run('reviewSwitch([...groups.values()].find(g=>g.label==="box-a-0")).down.length===1'),'diagram downlinks contain selected-host connections only');

 get('group-list-view').value='all';get('group-list-view').onchange();assert(selectedChecks().length>2);
 get('group-device-input').value='host-1';get('group-device-input').oninput();assert.equal(selectedChecks().length,1);
 selectedChecks()[0].checked=true;selectedChecks()[0].onchange();
 get('group-device-input').value='';get('group-list-view').value='selected';get('group-list-view').onchange();assert.equal(selectedChecks().length,2);assert(selectedChecks().every(e=>e.checked));
 assert.equal(run('reviewNodes.size'),2);
 assert.equal(run('reviewSeedIds.size'),2);assert.equal(run('reviewGroupIds.size'),9,'two hosts, their Leaf, four Spines and two Cores');assert.equal(architectureDevices().length,7);hostToggle().onclick();assert.equal(hostCards().length,2);hostToggle().onclick();
 assert.match(text(get('group-review-status')),/2 selected devices.*1 direct review items/);
 assert.match(text(get('group-review-status')),/shared upstream review items/);
 assert.match(text(get('issues-title')),/selected group/);
 assert(run('findings.filter(f=>groupFindingRelation(f)).length')<before);
 assert(!namedCard('box-a-3'));assert(!namedCard('host-7'));
 assert(run('findings.filter(f=>f.status==="not-active"&&findingNodeIds(f).some(id=>N.get(id)?.host==="host-7")).every(f=>!groupFindingRelation(f))'));
 assert(run('findings.some(f=>f.risk_level==="high"&&groupFindingRelation(f)==="shared")'),'shared-switch capacity is assessed using its full port capacity');
 const groupItems=run('findings.filter(f=>groupFindingRelation(f)).length');namedCard('box-a-0').onclick();
 assert(!namedCard('host-7'));get('architecture-back').onclick();assert.equal(run('findings.filter(f=>groupFindingRelation(f)).length'),groupItems);
 get('clear-group-review').onclick();assert.equal(run('reviewNodes.size'),0);assert.equal(architectureDevices().length,10);assert.equal(run('findings.filter(f=>groupFindingRelation(f)).length'),before);
 }else if(process.argv[3]==='switch-group'){
 const pick=value=>{get('group-device-input').value=value;get('group-select-names').onclick();};
 const center=()=>get('architecture').children.find(e=>e.attrs['data-position']==='center');
 const down=()=>get('architecture').children.find(e=>e.attrs['data-position']==='down');
 const up=()=>get('architecture').children.find(e=>e.attrs['data-position']==='up');
 get('group-review').open=true;get('group-review').ontoggle();pick('box-b-0');
 assert.match(text(center()),/box-b-0/);assert(up());assert(down());
 assert.equal(architectureDevices().length,7,'selected Spine shows itself, two Cores and four Leaves');
 assert.equal(run('[...focusNeighbors(groups.get(selected)).down.values()].length'),4);
 assert.match(text(get('group-review-status')),/upper and lower neighbors/);
 const seed=run('selected');namedCard('box-a-0').onclick();assert(up());assert(down());assert.match(text(down()),/host-0/);
 assert.equal(architectureDevices().length,7,'Leaf drill-down shows its four Spines and two hosts');
 get('architecture-back').onclick();assert.equal(run('selected'),seed);assert.equal(architectureDevices().length,7);
 get('architecture-overview').onclick();run('selectArchitectureSwitch(groups.get('+JSON.stringify(seed)+'))');assert.equal(architectureDevices().length,7);
 pick('box-c-0');assert(!up());assert(down());assert.equal(architectureDevices().length,5,'top Core still shows its four Spines');
 namedCard('box-b-0').onclick();assert(up());assert(down());namedCard('box-a-0').onclick();assert(up());assert(down());assert.match(text(down()),/host-0/);
 namedCard('host-0').onclick();assert(up());assert.match(text(get('selection-counts')),/1 network adapters · 1 with observed connections/);
 get('architecture-back').onclick();assert.match(text(center()),/box-a-0/);assert(down());get('architecture-back').onclick();assert.match(text(center()),/box-b-0/);assert(down());

 pick('box-a-0');assert(up());assert(down());assert.equal(architectureDevices().length,7,'selected Leaf includes hosts as well as Spines');
 assert.match(text(get('selected-neighbors')),/Connected-host connections/);
 pick('host-0');assert.equal(run('selected'),null,'host-only groups preserve the overview');
 assert(!run('reviewGroupIds.has("host:host-1")'),'switch exploration does not leak into a later host-only selection');
 get('clear-group-review').onclick();
}else if(process.argv[3]==='navigation'){
 const cards=architectureDevices;
 const named=name=>cards().find(e=>e.attrs['aria-label'].endsWith(' '+name));
 const center=()=>get('architecture').children.find(e=>e.attrs['data-position']==='center');
 assert.match(text(get('issues-title')),/whole fabric/);
 const globalIssues=text(get('issues-summary'));assert.match(globalIssues,/2 connections seen but not Active/);
 const core=named('box-c-0');assert(core.className.includes('review'));assert.match(text(core),/not Active/);
 core.onclick();assert.equal(cards().length,5);assert.match(text(center()),/box-c-0/);
 assert.match(text(get('issues-title')),/box-c-0/);assert.match(text(get('issues-summary')),/1 connections seen but not Active/);
 run('showLinks(D.links.filter(l=>!l.active).filter(l=>linkInScope(l)&&[l.a,l.b].some(e=>membership.get(e.node)===selected)))');assert.equal(rows().length,1);
 get('plane-filter').value=run('topology.components[0].id');get('plane-filter').onchange();
 named('box-b-0').onclick();assert.equal(cards().length,7);assert.match(text(center()),/box-b-0/);
 assert(cards().find(e=>e.attrs['data-basis']==='focus').className.includes('high-risk'),'Spine oversubscription with Core must be high priority');
 assert.equal(get('architecture').children.find(e=>e.attrs['data-position']==='up').attrs['data-layer'],2);
 assert.equal(get('architecture').children.find(e=>e.attrs['data-position']==='down').attrs['data-layer'],0);
 assert.match(text(get('issues-title')),/box-b-0/);assert.match(text(get('issues-summary')),/not Active/);
 named('box-a-0').onclick();assert.equal(cards().length,7);assert.match(text(center()),/box-a-0/);
 assert.match(text(get('issues-title')),/box-a-0/);assert.match(text(get('issues-summary')),/No reportable issue/);
 named('host-0').onclick();assert.equal(cards().length,2);assert.match(text(center()),/host-0/);
 assert.equal(get('architecture').children.filter(e=>e.className==='architecture-tier').length,2,'host endpoints must not get a fabricated lower tier');
 assert.match(text(get('architecture-trail')),/box-c-0.*box-b-0.*box-a-0.*host-0/);
 get('architecture-back').onclick();assert.match(text(center()),/box-a-0/);
 get('architecture-back').onclick();assert.match(text(center()),/box-b-0/);
 assert.equal(get('plane-filter').value,run('topology.components[0].id'));
 const ancestor=get('architecture-trail').children.find(e=>e.tag==='button'&&e.title==='box-c-0');assert(ancestor);ancestor.onclick();
 assert.match(text(center()),/box-c-0/);get('architecture-back').onclick();
 assert.equal(cards().length,10);assert.equal(run('selected'),null);assert.equal(get('plane-filter').value,'');assert(get('architecture-back').disabled);
 assert.match(text(get('issues-title')),/whole fabric/);
 assert.equal(text(get('issues-summary')),globalIssues);
 named('box-c-0').onclick();named('box-b-0').onclick();named('box-a-0').onclick();get('architecture-overview').onclick();
 assert.equal(cards().length,10);assert(get('architecture-back').disabled);assert(get('switch-selection').hidden);
}else if(process.argv[3]==='field'){
 get('group-review').open=true;get('group-review').ontoggle();get('group-device-input').value='MY-CBJ4-AI-BE-R065-SPINE-71';get('group-select-names').onclick();
 const spineId=run('selected');assert(spineId);assert.match(text(get('architecture-title')),/SPINE-71/);
 const healthyCapacityPeer=architectureDevices().find(e=>e.attrs['aria-label'].includes('R080-P02-LEAF-07'));
 assert(healthyCapacityPeer);assert.equal(healthyCapacityPeer.attrs['data-up'],4);assert.equal(healthyCapacityPeer.attrs['data-down'],0);
 assert(!healthyCapacityPeer.className.includes('review'));assert(!healthyCapacityPeer.className.includes('high-risk'));
 assert.equal(healthyCapacityPeer.attrs['data-connection-status'],'observed-active');assert.match(text(healthyCapacityPeer),/Device-wide capacity risk/);
 healthyCapacityPeer.onclick();assert(architectureDevices().find(e=>e.attrs['data-basis']==='focus').className.includes('high-risk'));
 get('architecture-back').onclick();assert.equal(run('selected'),spineId);
 assert(!architectureDevices().find(e=>e.attrs['aria-label'].includes('R080-P02-LEAF-07')).className.includes('high-risk'));

 const spineDown=()=>get('architecture').children.find(e=>e.attrs['data-position']==='down');
 assert(spineDown());assert.match(text(spineDown()),/LEAF/);assert(architectureDevices().length>1);
 const observedLeafPeers=run('[...focusNeighbors(groups.get(selected)).down.values()].filter(p=>p.links.length).length');
 const rawSpinePeerCount=run('new Set(D.links.filter(l=>linkInPlane(l)&&[l.a,l.b].some(e=>membership.get(e.node)===selected)).flatMap(l=>[l.a,l.b]).filter(e=>membership.get(e.node)!==selected&&N.get(e.node).kind==="Switch").map(e=>membership.get(e.node))).size');
 assert.equal(observedLeafPeers,rawSpinePeerCount,'explicit Spine selection must retain all observed Leaf peers in scope');
 const childLeaf=architectureDevices().find(e=>e.attrs['data-layer']===0);childLeaf.onclick();assert(get('architecture').children.some(e=>e.attrs['data-position']==='down'&&e.attrs['data-layer']===-1));
 get('architecture-back').onclick();assert.equal(run('selected'),spineId);assert(spineDown());
 get('architecture-overview').onclick();run('selectArchitectureSwitch(groups.get('+JSON.stringify(spineId)+'))');assert(spineDown());
 get('clear-group-review').onclick();get('group-review').open=false;
 get('group-review').open=true;get('group-review').ontoggle();get('group-device-input').value='HGX[390-443]';get('group-select-names').onclick();
 const rangeStats=descendants(get('architecture')).find(e=>e.className==='architecture-tier-ports architecture-host-stats');
 assert.equal(rangeStats.attrs['data-hosts'],54);assert.match(text(rangeStats),/Selected group/);assert.match(text(hostToggle()),/Expand hosts \(54\)/);
 assert(!text(get('architecture')).includes('639 named hosts'));assert(!text(get('architecture')).includes('ungrouped adapters'));
 const rangeHosts=run('[...groups.values()].filter(g=>g.kind!=="Switch"&&groupInReview(g)).map(g=>g.label)');assert.equal(rangeHosts.length,54);assert(rangeHosts.every(name=>/^HGX(39\d|4[0-3]\d|44[0-3])$/.test(name)));
 const rangeNodes=run('[...reviewNodes]');const rangeSet=new Set(rangeNodes);
 const pairEntries=()=>get('findings').children.filter(e=>e.className?.includes('issue-group'));
 const assertRangePairs=()=>{
  assert.equal(pairEntries().length,8,'all eight yellow Spine connections have visible issue entries');
  for(const entry of pairEntries()){
   assert.match(entry.children[0].textContent,/LEAF-03 ↔ .*SPINE-/);
   assert.match(text(entry),/1 connections seen but not Active/);
   assert.match(text(entry),/3 possible missing connections/);
  }
 };
 assertRangePairs();namedCard('MY-CBJ5-AI-BE-R241-P04-LEAF-03').onclick();assertRangePairs();assertFullSwitchNames();
 assert.match(text(get('selection-counts')),/264 observed up ports.*216 observed down ports/);
 get('architecture-back').onclick();assertRangePairs();
 const rangeData=run('D.links');const rangePorts=new Set(),rangeAdapters=new Set();for(const link of rangeData)for(const end of [link.a,link.b])if(rangeSet.has(end.node)){rangeAdapters.add(end.node);rangePorts.add(end.node+':'+end.port);}
 assert.equal(rangeStats.attrs['data-adapters'],rangeAdapters.size);assert.equal(rangeStats.attrs['data-ports'],rangePorts.size);
 get('clear-group-review').onclick();get('group-review').open=false;
 get('group-review').open=true;get('group-review').ontoggle();
 get('group-device-input').value='__stale_search__';get('group-device-input').oninput();run('groupPickerPage=80');
 get('group-device-input').value='HGX[082,138,609,619,654],HGX[390-443]';get('group-select-names').onclick();
 assert.equal(get('group-list-view').value,'selected');assert.equal(get('group-device-input').value,'');assert.equal(run('groupPickerPage'),0);
 const previewChecks=()=>descendants(get('group-device-list')).filter(e=>e.tag==='input');
 assert.equal(run('new Set([...reviewNodes].map(id=>membership.get(id))).size'),59);assert.equal(previewChecks().length,40);assert(previewChecks().every(e=>e.checked));
 const previewNext=descendants(get('group-device-list')).find(e=>e.tag==='button'&&e.textContent==='Next');previewNext.onclick();assert.equal(previewChecks().length,19);assert(previewChecks().every(e=>e.checked));
 previewChecks()[0].checked=false;previewChecks()[0].onchange();assert.equal(previewChecks().length,18);assert.match(text(get('group-selection-status')),/58 devices selected/);
 assert.equal(run('reviewSeedIds.size'),58);get('clear-group-review').onclick();assert.equal(run('reviewNodes.size'),0);assert.equal(get('group-list-view').value,'all');assert.equal(run('reviewNodes.size'),0);get('group-review').open=false;
 get('group-review').open=true;get('group-review').ontoggle();get('group-device-input').value='HGX082';get('group-select-names').onclick();
 hostToggle().onclick();assert.equal(hostCards().length,1);assert(!descendants(get('architecture')).some(e=>e.tag==='input'));
 namedCard('HGX082').onclick();assert.match(text(get('selection-counts')),/8 network adapters.*29 reported connection records \(28 ready, 1 state \/ evidence review/);
 assert(!text(get('selection-counts')).includes('down'));assert(!html.includes('id="selection-sketch"'));
 assert.equal(descendants(get('host-adapters')).filter(e=>e.tag==='tbody').flatMap(e=>e.children).length,8);
 const rdma7=descendants(get('host-adapters')).find(e=>e.tag==='tr'&&text(e).includes('rdma_7'));assert(rdma7);assert.match(text(rdma7),/Initialize/);assert.equal((text(rdma7).match(/Not observed/g)||[]).length,3);
 assert(!text(get('selected-neighbors')).includes('Down connections'));
 get('plane-filter').value=run('topology.components.find(c=>c.unit==="U2").id');get('plane-filter').onchange();
 assert.match(text(get('selection-counts')),/8 network adapters · 7 with observed connections.*7 reported connection records/);
 get('show-selected-ports').onclick();assert.equal(rows().length,7,'source port records respect unit scope');
 get('architecture-overview').onclick();get('plane-filter').value='';get('plane-filter').onchange();
 get('clear-group-review').onclick();hostToggle().onclick();
 const anomalousHosts=run('[...new Set(findings.filter(f=>f.host).map(f=>f.host))]');
 get('group-review').open=true;get('group-review').ontoggle();
 get('group-device-input').value=anomalousHosts.slice(0,2).join('\n');get('group-select-names').onclick();
 assert.equal(run('reviewSeedIds.size'),2);assert.match(text(get('issues-title')),/selected group/);
 assert(run('findings.filter(f=>f.host&&groupFindingRelation(f)).every(f=>reviewSeedIds.has("host:"+f.host.toLowerCase()))'));
 assert(architectureDevices().length<152,'selected host group excludes unrelated Leaf branches');
 get('plane-filter').value=run('topology.components.find(c=>c.unit==="U1").id');get('plane-filter').onchange();
 assert.equal(run('reviewSeedIds.size'),2);assert.match(text(get('group-review-status')),/2 selected devices/);
 get('clear-group-review').onclick();get('plane-filter').value='';get('plane-filter').onchange();
 const hostStats=()=>descendants(get('architecture')).find(e=>e.className==='architecture-tier-ports architecture-host-stats');
 assert.equal(hostStats().attrs['data-hosts'],639);assert.equal(hostStats().attrs['data-ports'],20452);
 get('plane-filter').value=run('topology.components.find(c=>c.unit==="U1").id');get('plane-filter').onchange();
 assert.equal(hostStats().attrs['data-hosts'],639);assert.equal(hostStats().attrs['data-ports'],5114);assert.equal(hostStats().attrs['data-total-ports'],20452);
 assert.match(text(hostStats()),/U1 connections only/);assert.match(text(get('architecture')),/host count may stay the same/);
 hostToggle().onclick();assert(hostCards().length);assert(hostCards().every(e=>text(e).includes('U1 only')));
 const scopedHost=hostCards()[0];scopedHost.onclick();
 assert(run('[...focusNeighbors(groups.get(selected)).up.values()].every(p=>p.links.every(linkInPlane))'));
 get('architecture-back').onclick();assert.equal(hostStats().attrs['data-ports'],5114);
 hostToggle().onclick();get('plane-filter').value='';get('plane-filter').onchange();
 assert.equal(hostStats().attrs['data-ports'],20452);
 assert.equal(architectureDevices().length,152);
 assert(architectureDevices().find(e=>e.attrs['aria-label'].includes('R080-P02-LEAF-07')).className.includes('high-risk'));
 assert(architectureDevices().filter(e=>e.attrs['data-layer']===1).every(e=>!e.className.includes('high-risk')));
 assert(!get('architecture').children.some(e=>e.attrs['data-layer']===2),'no Core tier is rendered when none was identified');
 const major=architectureDevices().find(e=>e.attrs['aria-label'].includes('R241-P04-LEAF-03'));
 assert(major);assert.equal(major.attrs['data-up'],264);assert.equal(major.attrs['data-down'],216);
 assert(!get('evidence-panel').open);
 major.onclick();assert(!get('switch-selection').hidden);
 assert.match(text(get('selected-neighbors')),/SPINE-35/);
 assert.equal(architectureDevices().length,127,'focused Leaf has 72 Spines, 54 hosts and itself');
 assert.match(text(get('issues-title')),/R241-P04-LEAF-03/);
 get('plane-filter').value=run('topology.components.find(c=>c.unit==="U1").id');get('plane-filter').onchange();
 assert.match(text(get('selected-neighbors')),/flagged connections \(8\)/);
 assert(!get('evidence-panel').open);
 const action=direction=>descendants(get('selected-neighbors')).find(e=>e.className==='connection-review-action'&&e.attrs['data-direction']===direction);
 action('up').onclick();assert.equal(rows().length,8,'start with the eight gap candidates only');
 get('plane-filter').value=run('topology.components.find(c=>c.unit==="U3").id');get('plane-filter').onchange();
 assert.match(text(get('selected-neighbors')),/not Active/);
 action('up').onclick();assert.equal(rows().length,8,'U3 shows eight non-Active paired circuits');
 get('plane-filter').value=run('topology.components.find(c=>c.unit==="U1").id');get('plane-filter').onchange();
 get('architecture-overview').onclick();
 assert.equal(devices().length,152);
 const spines=devices().filter(e=>e.attrs['data-layer']===1),leaves=devices().filter(e=>e.attrs['data-layer']===0);
 assert.equal(spines.length,72);assert.equal(leaves.length,80);
 spines[0].onclick();assert(get('evidence-panel').hidden);get('show-selected-ports').onclick();assert(rows().length>0&&rows().length<=100);
 assert.deepEqual(get('architecture').children.filter(e=>e.className==='architecture-tier').map(e=>e.attrs['data-position']),['center','down'],'a Spine without Core neighbors must not get an empty upper tier');
 const leaf=devices().find(e=>e.attrs['data-layer']===0);leaf.onclick();get('show-selected-ports').onclick();
 assert.match(text(get('capacity')),/Active uplinks/);
 run('showLinks(D.links.filter(l=>!l.active).filter(linkInScope))');assert.equal(rows().length,run('D.links.filter(l=>!l.active).filter(linkInScope).length'));assert.match(text(get('detail')),/Initialize/);
}else if(process.argv[3]==='large'){
 devices()[0].onclick();get('show-selected-ports').onclick();assert.equal(rows().length,100,'source ports must be paged');
 const next=descendants(get('detail')).find(e=>e.tag==='button'&&e.textContent==='Next');
 assert(next&&!next.disabled);const first=text(rows()[0]);next.onclick();assert.notEqual(text(rows()[0]),first);
 get('architecture-overview').onclick();hostToggle().onclick();assert.equal(hostCards().length,48);
 const hostsLayer=get('architecture').children.find(e=>e.attrs['data-layer']===-1);
 const hostNext=descendants(hostsLayer).find(e=>e.tag==='button'&&e.textContent==='Next');
 const oldHost=hostCards()[0].attrs['data-group'];hostNext.onclick();assert.notEqual(hostCards()[0].attrs['data-group'],oldHost);
 namedCard('Leaf-1').onclick();get('show-selected-ports').onclick();assert.equal(rows().length,100);assert(get('evidence-panel').open);
 assert.match(text(get('detail')),/Both ends observed/);
 let sourceNext;while((sourceNext=descendants(get('detail')).find(e=>e.tag==='button'&&e.textContent==='Next'))&&!sourceNext.disabled)sourceNext.onclick();
 const down=descendants(get('portmap')).find(e=>e.className==='down');assert(down,'unassigned Down ports remain available through source records');down.onclick();assert.equal(rows().length,1);assert.match(text(rows()[0]),/Polling/);
}else{
 hostToggle().onclick();assert.equal(hostCards().length,3);
 namedCard('demo-03').onclick();assert(get('evidence-panel').hidden);assert.equal(rows().length,0);get('show-selected-ports').onclick();assert.equal(rows().length,2);
 assert(get('evidence-panel').open);
 run('showLinks(D.links.slice(0,1))');
 assert.equal(rows().length,1);assert.match(text(get('detail')),/Endpoint A/);assert.match(text(get('detail')),/Endpoint B/);
 get('portmap').children[0].onclick();assert.equal(rows().length,2,'both raw endpoint observations remain available');
}
console.log(JSON.stringify({mode:process.argv[3],devices:devices().length,rows:rows().length}));
