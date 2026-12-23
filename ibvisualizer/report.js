"use strict";
const D=JSON.parse(document.getElementById("data").textContent);
const observations=[...D.ports,...(D.extra_observations||[])];
for(const link of D.links)link.observations=link.observations.map(r=>typeof r==="number"?observations[r]:r);
const $=id=>document.getElementById(id);
const N=new Map(D.nodes.map(n=>[n.id,n]));
const compare=(a,b)=>a.localeCompare(b,undefined,{numeric:true});
const comparePort=(a,b)=>a==null?(b==null?0:1):b==null?-1:compare(String(a),String(b));
const label=n=>n.description.replace(/^MF0;/,"");
function recordReady(r){return String(r.state).toLowerCase()==='active'&&String(r.physical_state).replace(/[\s_-]+/g,'').toLowerCase()==='linkup';}
function linkReady(l){return l.active&&l.reciprocal&&!l.conflict&&(l.state_ready??(l.observations.length>0&&l.observations.every(recordReady)));}
const endpointKey=e=>e.node+":"+e.port+(e.port_context?'@'+e.port_context:'');
const topology=D.topology||{switches:[],chassis:[],components:[],findings:[]};
const managementLinks=new Set(topology.management_links||[]);
const isManagementLink=link=>managementLinks.has(link.id);
const T=new Map(topology.switches.map(n=>[n.node,n]));
const chassis=new Map(topology.chassis.map(c=>[c.id,c]));
const groups=new Map(),membership=new Map(),portsByNode=new Map(),linksByPort=new Map();
for(const n of D.nodes)portsByNode.set(n.id,[]);
for(const p of observations)portsByNode.get(p.node).push(p);
for(const l of D.links){
 for(const e of [l.a,l.b]){
  const k=endpointKey(e);if(!linksByPort.has(k))linksByPort.set(k,[]);linksByPort.get(k).push(l);
 }
}
const bundles=new Map(),neighbors=new Map();
function regroup(){
 groups.clear();membership.clear();bundles.clear();neighbors.clear();
 const chassisLayers=new Map();
 for(const n of topology.switches)if(n.chassis){
  if(!chassisLayers.has(n.chassis))chassisLayers.set(n.chassis,new Set());chassisLayers.get(n.chassis).add(n.layer);
 }
 for(const n of D.nodes){
  const candidate=T.get(n.id)?.chassis;
  const id=candidate?(chassisLayers.get(candidate).size>1?candidate+"|layer:"+T.get(n.id).layer:candidate):(n.host?"host:"+n.host.toLowerCase():n.id);
  if(!groups.has(id))groups.set(id,{id,label:chassis.get(candidate)?.label||n.host||label(n),nodes:[],kind:n.host?"Host":n.kind});
  groups.get(id).nodes.push(n);membership.set(n.id,id);
 }
 for(const g of groups.keys())neighbors.set(g,new Set());
 for(const l of D.links){
  const pair=[membership.get(l.a.node),membership.get(l.b.node)].sort(),k=JSON.stringify(pair);
  if(pair[0]===pair[1])continue;
  if(!bundles.has(k))bundles.set(k,{pair,links:[]});bundles.get(k).links.push(l);
  neighbors.get(pair[0]).add(pair[1]);neighbors.get(pair[1]).add(pair[0]);
 }
}
regroup();
let selected=null;
let overviewHostsExpanded=false,overviewHostPage=0;
const topologyHistory=[];
function navigationState(){
 return {selected,plane:currentPlane(),findingFilter:$("finding-filter").value,overviewHostsExpanded,overviewHostPage};
}
function restoreNavigation(state){
 $("plane-filter").value=state.plane;
 $("finding-filter").value=state.findingFilter||"";
 selected=groups.has(state.selected)?state.selected:null;
 overviewHostsExpanded=!!state.overviewHostsExpanded;overviewHostPage=state.overviewHostPage||0;
 closeEvidence();
 draw();
}
function navigateBack(){if(topologyHistory.length)restoreNavigation(topologyHistory.pop());}
function navigateHistory(index){const state=topologyHistory[index];if(!state)return;topologyHistory.splice(index);restoreNavigation(state);}
function returnOverview(){
 topologyHistory.length=0;
 restoreNavigation({...navigationState(),selected:null,findingFilter:""});
}
function drawNavigation(){
 $("architecture-back").disabled=!topologyHistory.length;
 $("architecture-overview").disabled=!selected;$("architecture-overview").textContent=reviewNodes.size?"Group overview":"Full overview";
 const trail=$("architecture-trail");trail.replaceChildren();
 el("span","Overview",trail);
 if(!selected)return;
 for(let i=0;i<topologyHistory.length;i++){
  const g=groups.get(topologyHistory[i].selected);if(!g)continue;
  el("span","›",trail);const button=el("button",briefName(g),trail);button.title=g.label;button.onclick=()=>navigateHistory(i);
 }
 const g=groups.get(selected);if(g){el("span","›",trail);const label=el("span",briefName(g),trail);label.className="current";label.title=g.label;}
}
function closeEvidence(){
 const panel=$("evidence-panel");panel.open=false;panel.hidden=true;
 for(const id of ["detail","portmap","capacity"])$(id).replaceChildren();
}
function openEvidence(){
 const panel=$("evidence-panel");panel.hidden=false;panel.open=true;drawCapacity();
}
const PORT_PAGE=100;
const el=(tag,text,parent)=>{const e=document.createElement(tag);if(text!==null)e.textContent=text;if(parent)parent.append(e);return e};
function table(headers,rows,parent){
 const t=el("table",null,parent),h=el("tr",null,el("thead",null,t));
 headers.forEach(v=>el("th",v,h));const b=el("tbody",null,t);
 for(const values of rows){const r=el("tr",null,b);values.forEach(v=>el("td",String(v??"—"),r));}
}
function pager(parent,total,start,size,change){
 const bar=el("div",null,parent);bar.className="pager";
 el("span",total?`${start+1}–${Math.min(total,start+size)} of ${total}`:"0 results",bar);
 if(total<=size)return;
 const prev=el("button","Previous",bar),next=el("button","Next",bar);
 prev.disabled=start===0;next.disabled=start+size>=total;
 prev.onclick=()=>change(Math.max(0,start-size));next.onclick=()=>change(start+size);
}
function showPorts(ids,title){
 $("detail-title").textContent=title;
 const ports=(ids?[...ids].flatMap(id=>portsByNode.get(id)||[]):observations).filter(p=>!reviewNodes.size||reviewGroupIds.has(membership.get(p.node)));
 showRows(ports.filter(p=>portInScope(p)));
}
function showRows(ports,start=0){
 openEvidence();
 $("detail").replaceChildren();$("portmap").replaceChildren();
 pager($("detail"),ports.length,start,PORT_PAGE,offset=>showRows(ports,offset));
 const page=ports.slice(start,start+PORT_PAGE);
 for(const p of page){
  const button=el("button",p.port+" · "+p.state,$("portmap"));
  button.className=recordReady(p)?"":"down";
  button.title=N.get(p.node).description+" / "+p.port;
  button.onclick=()=>showRows([p]);
 }
 table(["Device / GUID","Port","State","Width / reported rate","Peer / LID / port","Evidence"],page.map(p=>{
  const links=linksByPort.get(endpointKey(p))||[];
  const evidence=links.some(l=>l.conflict)?"Conflicting peers · ":
   links.some(l=>l.reciprocal)?"Both ends observed · ":"Not confirmed by both ends · ";
  return [N.get(p.node).description+"\n"+p.node,p.port,p.state+" / "+p.physical_state,
   (p.width===null?"—":p.width+"X")+" / "+(p.reported_rate_gbps??"—")+" Gbps",
   p.remote_description+" / "+(p.remote_lid??"—")+" / "+(p.remote_port??"—"),
   evidence+"line "+p.line+" · "+p.raw];
 }),$("detail"));
}
function showLinks(links,start=0){
 openEvidence();
 $("detail").replaceChildren();$("portmap").replaceChildren();
 pager($("detail"),links.length,start,PORT_PAGE,offset=>showLinks(links,offset));
 const page=links.slice(start,start+PORT_PAGE);
 const side=(link,end)=>link.observations.filter(r=>r.node===end.node&&r.port===end.port);
 const state=records=>records.length?records.map(r=>r.state+" / "+r.physical_state).join("; "):"Not observed";
 for(const link of page){
  const button=el("button",link.a.port+" ↔ "+link.b.port+" · raw evidence",$("portmap"));
  button.title=N.get(link.a.node).description+" ↔ "+N.get(link.b.node).description;
  button.onclick=()=>showRows(link.observations);
 }
 table(["Endpoint A / GUID","A port / state","Endpoint B / GUID","B port / state","Width / reported rate","Evidence"],page.map(link=>{
  const a=side(link,link.a),b=side(link,link.b);
  const rate=records=>records.length?records.map(r=>(r.width??"—")+"X / "+(r.reported_rate_gbps??"—")+" Gbps").join("; "):"Unknown";
  return [N.get(link.a.node).description+"\n"+link.a.node,link.a.port+" · "+state(a),
   N.get(link.b.node).description+"\n"+link.b.node,link.b.port+" · "+state(b),
   "A: "+rate(a)+"\nB: "+rate(b),
   (link.conflict?"Conflicting peers":link.reciprocal?"Both ends observed":"One-sided evidence")+
   " · source lines "+link.observations.map(r=>r.line).join(", ")];
 }),$("detail"));
}
const ns="http://www.w3.org/2000/svg";
function shape(tag,attrs,text,parent){
 const e=document.createElementNS(ns,tag);
 Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));
 if(text!==undefined)e.textContent=text;parent.append(e);return e;
}
const findingPriority=f=>f.status==="layer-link-outlier"||f.status==="module-port-pattern-outlier"?1:
 f.status==="unobserved-peer-pattern"||f.status==="parallel-link-deficit"?2:f.category==="observation"?3:f.nodes?.some(n=>T.has(n))?4:5;
const findings=[...D.issues,...(D.checks||[])].sort((a,b)=>findingPriority(a)-findingPriority(b));
const currentPlane=()=>$("plane-filter").value||"";
function nodeLayer(node){
 const n=N.get(node);
 if(!n)return null;
 return n.kind==="Switch"?T.get(node)?.layer:n.kind==="CA"&&!n.internal?-1:-3;
}
function portInScope(p){
 const links=linksByPort.get(endpointKey(p))||[];
 if(currentPlane()&&T.get(p.node)?.component!==currentPlane()&&!links.some(linkInPlane))return false;
 return true;
}
const linkInPlane=l=>!currentPlane()||[l.a,l.b].some(e=>T.get(e.node)?.component===currentPlane());
const linkInScope=l=>linkInPlane(l)&&linkInReview(l);
function groupNodes(g){
 const plane=currentPlane();
 return plane&&g.kind==="Switch"?g.nodes.filter(n=>T.get(n.id)?.component===plane):g.nodes;
}
function groupInPlane(g){
 if(!currentPlane())return true;
 if(g.kind==="Switch")return groupNodes(g).length>0;
 return [...neighbors.get(g.id)].some(k=>groups.get(k).nodes.some(n=>T.get(n.id)?.component===currentPlane()));
}
function groupLayer(g){
 if(g.kind!=="Switch")return g.nodes.every(n=>n.internal)?-3:-1;
 const layers=new Set(groupNodes(g).map(n=>T.get(n.id)?.layer).filter(v=>v!==null&&v!==undefined));
 return layers.size===1?[...layers][0]:-2;
}
function selectArchitectureSwitch(g){
 if(selected!==g.id)topologyHistory.push(navigationState());
 if(!groupInPlane(g))$("plane-filter").value="";
 selected=g.id;closeEvidence();draw();
}
function draw(){
 for(const cache of [reviewCache,issueCache,neighborCache,connectionCache,hostConnectionCache])cache.clear();
 buildGroupReview();drawGroupStatus();$("clear-group-review").hidden=!reviewNodes.size;
 showFindings();drawArchitecture();drawSelectedNeighbors();
}
function drawCapacity(){
 $("capacity").replaceChildren();
 const all=topology.capacity||[],g=groups.get(selected);
 const ids=g?new Set(groupNodes(g).map(n=>n.id)):null;
 const rows=all.filter(c=>(!currentPlane()||T.get(c.node)?.component===currentPlane())&&groupInReview(groups.get(membership.get(c.node)))&&(ids?ids.has(c.node):["high","review"].includes(c.risk_level)));
 if(!rows.length)return;
 el("h3",g?"Switch up / down capacity by module":"Potential switch capacity bottlenecks",$("capacity"));
 table(["Switch / module","Observed data uplinks","Observed data downlinks","Ready data uplinks","Ready data downlinks","Excluded FNM management ports","Port-count ratio","Reported capacity ratio","Assessment"],rows.map(c=>[
  N.get(c.node).description,c.uplink_ports,c.downlink_ports,c.active_uplink_ports,c.active_downlink_ports,
  c.management_ports||0,
  c.active_port_ratio===null?"Unknown":c.active_port_ratio.toFixed(2)+":1",
  c.reported_capacity_ratio==null?"Unknown":c.reported_capacity_ratio.toFixed(2)+":1",c.status]),$("capacity"));
 el("p","Capacity ratios compare width × reported rate on ready data links: Active / LinkUp at both ends, reciprocal and conflict-free. This is not measured throughput or congestion. FNM management connections are counted separately and excluded, using reported labels or the Q3400_RA port-145 model reference. Unknown rates keep the assessment tentative.",$("capacity"));
}
function findingNodeIds(f){
 return [...new Set([f.node,...(f.nodes||[]),
  ...(f.observed||[]).flatMap(l=>[l.a.node,l.b.node])].filter(Boolean))];
}
function hostMappingDifferences(f){
 if(!f.reference||!f.actual)return [];
 const ref=new Map(f.reference.map(r=>[r.adapter+":"+r.port,r.switch]));
 return f.actual.filter(a=>a.switch!==ref.get(a.adapter+":"+a.port)).map(a=>({...a,reference:ref.get(a.adapter+":"+a.port)}));
}
function findingInScope(f){
 if(!currentPlane())return true;
 if(f.observed?.length)return f.observed.some(linkInPlane);
 const differences=hostMappingDifferences(f);
 if(differences.length)return differences.some(a=>T.get(a.switch)?.component===currentPlane()||T.get(a.reference)?.component===currentPlane());
 const ids=findingNodeIds(f);
 if(!ids.length)return true;
 return ids.some(n=>T.has(n)?T.get(n).component===currentPlane():membership.has(n)&&groupInPlane(groups.get(membership.get(n))));
}
function findingTouchesGroup(f,g){
 if(findingNodeIds(f).some(n=>membership.get(n)===g.id))return true;
 if(f.host&&g.nodes.some(n=>n.host?.toLowerCase()===f.host.toLowerCase()))return true;
 return hostMappingDifferences(f).some(a=>membership.get(a.switch)===g.id||membership.get(a.reference)===g.id);
}
function issuesFor(g){
 if(!issueCache.has(g.id))issueCache.set(g.id,findings.filter(f=>findingInScope(f)&&groupFindingRelation(f)&&findingTouchesGroup(f,g)));
 return issueCache.get(g.id);
}
function issueLabel(f){
 const labels={"not-active":"connections seen but not Active","physical-state-review":"connections with physical-state concerns","port-state-review":"ports with unresolved state evidence","unobserved-peer-pattern":"possible missing connections",
  "parallel-link-deficit":"parallel-link count discrepancies","suspected":"host mappings to review",
  "host-neighborhood-outlier":"host mappings to review","downlink-port-excess":"units with more down ports than up ports",
  "potential-oversubscription":"units with potential capacity bottlenecks",
  "no-active-uplink":"units with no ready up connection","module-port-pattern-outlier":"port mappings to review",
  "layer-link-outlier":"connections outside the inferred layer pattern","host-on-upper-tier":"host connections to an upper tier",
  "ambiguous-host":"device names with uncertain identity"};
 return labels[f.status]||"evidence records to review";
}
function issueSummary(items){
 const counts=new Map();for(const f of items){const label=issueLabel(f);counts.set(label,(counts.get(label)||0)+1);}
 return [...counts].map(([label,count])=>label==='parallel-link count discrepancies'?
  count+' parallel-link count '+(count===1?'discrepancy':'discrepancies'):count+" "+label).join("; ");
}
function reviewReason(g){return reviewReasonFor(issuesFor(g));}
function reviewReasonFor(source){
 const counts=new Map();
 const short={"not-active":"not Active","physical-state-review":"physical state to review","port-state-review":"port state to review","unobserved-peer-pattern":"possible gaps","parallel-link-deficit":"parallel-link warnings",
  "suspected":"host mappings to review","host-neighborhood-outlier":"host mappings to review","downlink-port-excess":"port-count warnings",
  "no-active-uplink":"units without ready up links","module-port-pattern-outlier":"port mappings to review",
  "layer-link-outlier":"unusual layer connections","host-on-upper-tier":"unusual host connections","ambiguous-host":"identity questions"};
 short['potential-oversubscription']='unit capacity bottleneck risks';
 const items=[...source].sort((a,b)=>Number(b.risk_level==='high')-Number(a.risk_level==='high'));
 for(const f of items){
  const label=short[f.status]||"evidence warnings";
  counts.set(label,(counts.get(label)||0)+1);
 }
 return (items.some(f=>f.risk_level==='high')?'High: ':'')+[...counts].map(([label,count])=>count+" "+label).join(" · ");
}
function highCapacityRisk(g){return issuesFor(g).some(f=>f.risk_level==='high');}
function issueOwner(f){
 if(f.category==="identity")return {id:"identity:"+(f.host_candidate||f.message),label:"Device identity · "+(f.host_candidate||"unknown name"),g:null};
 if(f.host){const g=groups.get("host:"+f.host.toLowerCase());return {id:"host:"+f.host,label:f.host,g};}
 const involved=[...new Set(findingNodeIds(f).map(n=>membership.get(n)).filter(Boolean))].map(id=>groups.get(id));
 const host=involved.find(g=>g.kind!=="Switch"&&!g.nodes.every(n=>n.internal));
 const g=host||involved.filter(g=>g.kind==="Switch").sort((a,b)=>groupLayer(a)-groupLayer(b)||compare(a.label,b.label))[0]||involved[0];
 return g?{id:g.id,label:g.label,g}:{id:"source:"+f.category,label:"Input evidence",g:null};
}
function issueConnection(f){
 if(!['not-active','physical-state-review','unobserved-peer-pattern','parallel-link-deficit','layer-link-outlier'].includes(f.status))return null;
 const peers=[...new Set(findingNodeIds(f).map(n=>membership.get(n)).filter(Boolean))].map(id=>groups.get(id));
 if(peers.length!==2||peers.some(g=>g.kind!=='Switch'))return null;
 peers.sort((a,b)=>groupLayer(a)-groupLayer(b)||compare(a.label,b.label)||compare(a.id,b.id));
 return {id:'connection:'+JSON.stringify(peers.map(g=>g.id)),label:peers.map(g=>g.label).join(' ↔ '),g:peers[0],peers};
}
function showFindings(start=0){
 const focus=groups.get(selected);
 const scoped=findings.filter(f=>findingInScope(f)&&groupFindingRelation(f)&&(!focus||findingTouchesGroup(f,focus)));
 const filtered=scoped.filter(f=>!$("finding-filter").value||f.category===$("finding-filter").value);
 const scopeLabel=reviewNodes.size?(switchGroupReview()?"selected switches and connected devices":"selected group and upstream switches"):currentPlane()?"all devices in "+(topology.components.find(c=>c.id===currentPlane())?.unit||currentPlane()):"whole fabric";
 $("issues-title").textContent=focus?"Potential issues · "+focus.label:"Potential issues · "+scopeLabel;
 $("issues-summary").textContent=scoped.length?issueSummary(scoped)+". These are review items, not all confirmed faults.":
  focus?"No reportable issue is associated with this device in the selected scope.":"No reportable issue in the selected scope.";
 const buckets=new Map();
 for(const f of filtered){
  const owner=issueConnection(f)||(focus?{id:issueLabel(f),label:issueLabel(f),g:focus}:issueOwner(f));
  if(!buckets.has(owner.id))buckets.set(owner.id,{...owner,items:[]});buckets.get(owner.id).items.push(f);
 }
 const entries=[...buckets.values()].sort((a,b)=>Number(b.items.some(f=>f.risk_level==='high'))-Number(a.items.some(f=>f.risk_level==='high'))||b.items.filter(f=>f.category==="observation").length-
  a.items.filter(f=>f.category==="observation").length||b.items.length-a.items.length||compare(a.label,b.label));
 $("findings").replaceChildren();pager($("findings"),entries.length,start,12,showFindings);
 for(const entry of entries.slice(start,start+12)){
  const box=el("div",null,$("findings"));box.className="finding "+(entry.items.some(f=>f.severity==="error")?"error":entry.items.some(f=>f.severity==="warning")?"warning":"info")+" issue-group";
  el("strong",entry.label,box);
  if(reviewNodes.size)el("p",entry.items.some(f=>groupFindingRelation(f)==='direct')?"Directly related to selected devices":(switchGroupReview()?"Connected infrastructure · review in context":"Shared upstream infrastructure · may affect the selected group"),box).className="group-issue-relation";
  el("p",issueSummary(entry.items),box);
  if(entry.peers){
   for(const peer of entry.peers.filter(g=>g.id!==focus?.id)){
    const inspect=el("button","Explore "+peer.label,box);inspect.onclick=()=>selectArchitectureSwitch(peer);
   }
  }else if(!focus&&entry.g){const inspect=el("button","Explore this device",box);inspect.onclick=()=>selectArchitectureSwitch(entry.g);}
  const explanation=el("details",null,box);el("summary","Why this needs review",explanation);
  const diagrams=el("div",null,explanation);diagrams.className="review-diagrams";
  let loaded=false;
  explanation.ontoggle=()=>{if(explanation.open&&!loaded){drawReviewDiagrams(diagrams,entry.items,entry.g);loaded=true;}};
  const raw=el("details",null,box);el("summary","Raw evidence",raw);
  raw.ontoggle=()=>{if(raw.open&&!raw.querySelector("pre"))el("pre",JSON.stringify(entry.items,null,2),raw);};
 }
}
const reviewCache=new Map(),issueCache=new Map(),neighborCache=new Map(),connectionCache=new Map();
const briefName=g=>g.label.length>34?g.label.split('-').slice(-4).join('-'):g.label;
function reviewSwitch(g){
 if(reviewCache.has(g.id))return reviewCache.get(g.id);
 const layer=groupLayer(g),up=[],down=[],management=[],upGaps=[],downGaps=[],mappingUp=new Set(),mappingDown=new Set();
 for(const peerId of neighbors.get(g.id)||[]){
  const bundle=bundles.get(JSON.stringify([g.id,peerId].sort()));
  for(const link of bundle?.links||[]){
   if(!linkInScope(link))continue;
   if(isManagementLink(link)){management.push(link);continue;}
   const local=membership.get(link.a.node)===g.id?link.a:link.b,peer=local===link.a?link.b:link.a;
   if(N.get(peer.node).internal)continue;
   if(g.kind!=="Switch"&&N.get(peer.node).kind==="Switch"){up.push(link);continue;}
   const peerLayer=nodeLayer(peer.node);
   if(peerLayer===null||peerLayer===undefined||layer===-2)continue;
   if(peerLayer>layer)up.push(link);else if(peerLayer<layer)down.push(link);
  }
 }
 const hostMappings=new Set();
 for(const f of findings){
  if(!groupFindingRelation(f))continue;
  if(["unobserved-peer-pattern","parallel-link-deficit"].includes(f.status)){
   const own=f.nodes.find(n=>membership.get(n)===g.id&&(!currentPlane()||T.get(n)?.component===currentPlane()));
   if(!own)continue;
   const peer=f.nodes.find(n=>n!==own);
   const delta=f.status==="parallel-link-deficit"?Math.max(...f.topology_evidence.support.map(s=>s.reference-s.observed)):1;
   const entry={finding:f,peer,count:delta};
   if(nodeLayer(peer)>layer)upGaps.push(entry);else if(nodeLayer(peer)<layer)downGaps.push(entry);
  }
  if(f.status==="module-port-pattern-outlier")for(const link of f.observed||[]){
   if(!linkInScope(link))continue;
   if(up.some(l=>l.id===link.id))mappingUp.add(link.id);
   if(down.some(l=>l.id===link.id))mappingDown.add(link.id);
  }
  if(f.host&&f.reference&&f.actual){
   const reference=new Map(f.reference.map(r=>[r.adapter+":"+r.port,r.switch]));
   if(f.actual.some(a=>a.switch!==reference.get(a.adapter+":"+a.port)&&membership.get(a.switch)===g.id&&
    (!currentPlane()||T.get(a.switch)?.component===currentPlane())))hostMappings.add(f.host);
  }
 }
 const working=l=>linkReady(l);
 const upBad=up.filter(l=>!working(l)),downBad=down.filter(l=>!working(l));
 const upMissing=upGaps.reduce((n,g)=>n+g.count,0),downMissing=downGaps.reduce((n,g)=>n+g.count,0);
 const upRisk=upBad.length+upMissing+mappingUp.size,downRisk=downBad.length+downMissing+hostMappings.size+mappingDown.size;
 const review={g,layer,up,down,management,upGaps,downGaps,hostMappings,upRisk,downRisk};
 reviewCache.set(g.id,review);return review;
}
function switchPortCounts(g){
 const r=reviewSwitch(g);
 const localPorts=links=>new Set(links.map(l=>endpointKey(membership.get(l.a.node)===g.id?l.a:l.b))).size;
 return {up:localPorts(r.up),down:localPorts(r.down),management:localPorts(r.management),review:r};
}
function appendSwitchRoleEvidence(parent,g){
 if(g.kind!=='Switch')return;
 const records=groupNodes(g).map(n=>T.get(n.id)).filter(Boolean);
 parent.title+='\n'+records.map(r=>(r.unit||r.node)+': '+r.role_source+' · '+r.basis+
  (r.layer_support?' · support '+r.layer_support.votes+'/'+r.layer_support.total:'')+
  (r.layer_alternatives.length?' · candidate layers '+r.layer_alternatives.join(' / '):'')).join('\n');
 const named=records.filter(r=>r.role_source==='name-inferred');
 if(named.length){
  el('span','Role inferred from name · user accepted · unverified',parent).className='architecture-role-evidence';
  parent.title+='\n'+named.map(r=>(r.unit||r.node)+': original structural role unresolved · '+r.name_role_evidence.structural_basis).join('\n');
 }
 const roleLayers={leaf:0,spine:1,core:2};
 const conflicts=records.filter(r=>r.name_role_hint&&r.layer!==roleLayers[r.name_role_hint]);
 if(conflicts.length){
  const hints=[...new Set(conflicts.map(r=>r.name_role_hint))].map(s=>s[0].toUpperCase()+s.slice(1));
  el('span','Name suggests '+hints.join(' / ')+' · source-name clue only',parent).className='architecture-role-evidence';
  parent.title+='\nSource name and structural role differ; verify naming/design. Name hints do not override evidence or specified roles.';
 }
 if(records.some(r=>r.layer_alternatives.length)){
  const unresolved=records.some(r=>r.layer==null);
  el('span',unresolved?'Role unresolved · review layer evidence':'Role inferred · alternative retained',parent).className='architecture-role-evidence';
 }
}
function sizeArchitecture(root){
 const rows=[...root.children].filter(row=>row.className==="architecture-tier");
 const layers=rows.filter(row=>row.getAttribute("data-layer")!=="-2");
 layers.forEach((row,i)=>{row.style.width=(layers.length===1?80:60+40*i/(layers.length-1))+"%";});
 for(const row of rows)if(row.getAttribute("data-layer")==="-2")row.style.width="94%";
}
function drawArchitecture(){
 const root=$("architecture");root.replaceChildren();
 drawNavigation();
 if(selected&&groups.has(selected)){root.className="focused";drawFocusedArchitecture(groups.get(selected));return;}
 root.className="";$("architecture-title").textContent=reviewNodes.size?(switchGroupReview()?"Selected switches · connected architecture":"Selected group · upstream architecture"):"Fabric architecture";
 const switches=[...groups.values()].filter(g=>g.kind==="Switch"&&groupInPlane(g)&&groupInReview(g));
 const byLayer=new Map();
 for(const g of switches){const layer=groupLayer(g);if(!byLayer.has(layer))byLayer.set(layer,[]);byLayer.get(layer).push(g);}
 const type=layer=>layer===2?"Core":layer===1?"Spine":layer===0?"Leaf":layer===-2?"Unresolved switches":"Upper tier "+layer;
 const tier=layer=>{
  const devices=(byLayer.get(layer)||[]).slice().sort((a,b)=>compare(a.label,b.label)||compare(a.id,b.id));
  const row=el("div",null,root);row.className="architecture-tier";row.setAttribute("data-layer",layer);
  const title=el("div",null,row);title.className="architecture-tier-title";
  el("h3",type(layer),title);
  el("span",devices.length+" switches",title).title=devices.reduce((n,g)=>n+groupNodes(g).length,0)+" reported GUIDs; chassis grouping is inferred from structured descriptions";
  const counts=devices.map(switchPortCounts);
  const totals=el("div",layer===-2?"Up / down direction unknown":
   "↑ Up ports: "+counts.reduce((n,c)=>n+c.up,0).toLocaleString()+"     ↓ Down ports: "+counts.reduce((n,c)=>n+c.down,0).toLocaleString(),row);
  totals.className="architecture-tier-ports";
  if(!devices.length){const empty=el("div","Not identified in this scan",row);empty.className="architecture-empty";return;}
  const cards=el("div",null,row);cards.className="architecture-devices";
  for(let i=0;i<devices.length;i++){
   const g=devices[i],c=counts[i];
   const button=el("button",null,cards);
   const reason=reviewReason(g),high=highCapacityRisk(g);
   button.className="architecture-device architecture-switch-device"+(reason?" review":"")+(high?" high-risk":"")+(selected===g.id?" selected":"");
   button.setAttribute("data-group",g.id);button.setAttribute("data-layer",layer);
   button.setAttribute("data-up",layer===-2?"unknown":c.up);button.setAttribute("data-down",layer===-2?"unknown":c.down);
   button.setAttribute("aria-label",type(layer)+" "+g.label);
   button.title=g.label+"\n"+groupNodes(g).map(n=>n.id).join("\n")+"\n"+(layer===-2?"Role unresolved":"Observed up ports: "+c.up+"; down ports: "+c.down);
   el("span",g.label,button).className="architecture-name";
   appendSwitchModel(button,g);
   appendSwitchRoleEvidence(button,g);
   el("span",layer===-2?"↑ ?     ↓ ?":"↑ "+c.up+"     ↓ "+c.down,button).className="architecture-ports";
   if(reason){el("span",reason,button).className="architecture-review-reason";button.title+=(high?"\nHigh-priority potential capacity bottleneck: ":"\nReview suggested, not confirmed fault: ")+reason;}
   button.onclick=()=>selectArchitectureSwitch(g);
  }
 };
 const edgeCounts=new Map();
 for(const l of D.links){
  if(!linkInScope(l))continue;
  const a=nodeLayer(l.a.node),b=nodeLayer(l.b.node);
  if(a===null||a===undefined||b===null||b===undefined)continue;
  const key=[a,b].sort((x,y)=>y-x).join(":");edgeCounts.set(key,(edgeCounts.get(key)||0)+1);
 }
 const connector=(upper,lower)=>{
  const row=el("div",null,root);row.className="architecture-connector";
  el("span","↓",row).className="architecture-arrow";
  const count=edgeCounts.get(upper+":"+lower)||0;
  const kind=lower===-1?(switchGroupReview()?'switch-host':'selected-host'):'shared-upstream';
  if(reviewNodes.size){row.setAttribute("data-link-scope",kind);row.setAttribute("data-count",count);}
  el("span",(count?count.toLocaleString()+" observed connections":"No connection observed")+(reviewNodes.size?(lower===-1?(switchGroupReview()?" · Connected-host connections":" · Selected-host connections"):" · Shared upstream links"):""),row);
 };
 const allHosts=[...groups.values()].filter(g=>g.kind!=="Switch"&&!g.nodes.every(n=>n.internal));
 const hosts=allHosts.filter(g=>groupInPlane(g)&&groupInReview(g));
 const layers=[...byLayer.keys()].filter(n=>n>=0).sort((a,b)=>b-a);
 for(let i=0;i<layers.length;i++){
  tier(layers[i]);
  if(i+1<layers.length)connector(layers[i],layers[i+1]);
 }
 if(layers.length&&hosts.length)connector(layers[layers.length-1],-1);
 const named=hosts.filter(g=>g.kind==="Host").length;
 const hostPorts=new Set(),allHostPorts=new Set(),hostAdapterIds=new Set();
 const hostScope=currentPlane()?(topology.components.find(c=>c.id===currentPlane())?.unit||currentPlane()):"";
 for(const l of D.links){
  const inScope=linkInScope(l);
  for(const e of [l.a,l.b])if(N.get(e.node).kind==="CA"&&!N.get(e.node).internal){
   allHostPorts.add(endpointKey(e));if(inScope){hostPorts.add(endpointKey(e));hostAdapterIds.add(e.node);}
  }
 }
 if(hosts.length){
  const row=el("div",null,root);row.className="architecture-tier";row.setAttribute("data-layer",-1);
  const title=el("div",null,row);title.className="architecture-tier-title";el("h3","Hosts",title);
  el("span",named.toLocaleString()+" named hosts"+(hosts.length>named?" · "+(hosts.length-named)+" ungrouped adapters":""),title);
  const totalNamed=allHosts.filter(g=>g.kind==="Host").length;
  const stats=el("div",(hostScope?hostScope+" connections only"+(reviewNodes.size?" · Selected group":""):reviewNodes.size?"Selected group · all units":"All observed connections")+" · "+hostAdapterIds.size.toLocaleString()+" connected adapters · "+hostPorts.size.toLocaleString()+" reported port connections"+(hostScope?" of "+allHostPorts.size.toLocaleString()+" overall":""),row);
  stats.className="architecture-tier-ports architecture-host-stats";
  stats.setAttribute("data-adapters",hostAdapterIds.size);stats.setAttribute("data-hosts",named);stats.setAttribute("data-ports",hostPorts.size);stats.setAttribute("data-total-ports",allHostPorts.size);
  if(hostScope)el("p",named.toLocaleString()+" of "+totalNamed.toLocaleString()+" named hosts connect here. A host can connect to multiple units, so the host count may stay the same. Cards and connections below show "+hostScope+" only.",row).className="architecture-host-scope";
  const toggle=el("button",overviewHostsExpanded?"Collapse hosts":"Expand hosts ("+hosts.length+")",row);
  toggle.setAttribute("aria-expanded",String(overviewHostsExpanded));toggle.className="architecture-host-toggle";
  toggle.onclick=()=>{overviewHostsExpanded=!overviewHostsExpanded;drawArchitecture();};
  if(overviewHostsExpanded){
   const content=el("div",null,row);
   const renderHosts=()=>{
    content.replaceChildren();
    const visible=hosts.slice().sort((a,b)=>compare(a.label,b.label)||compare(a.id,b.id));
    if(overviewHostPage>=visible.length)overviewHostPage=0;
    pager(content,visible.length,overviewHostPage,48,start=>{overviewHostPage=start;renderHosts();});
    const cards=el("div",null,content);cards.className="architecture-devices architecture-host-cards";
    for(const g of visible.slice(overviewHostPage,overviewHostPage+48)){
     const peers=focusNeighbors(g),up=[...peers.up.values()],count=up.reduce((n,p)=>n+p.links.length,0);
     const button=el("button",null,cards);button.className="architecture-device architecture-host-device";
     button.setAttribute("data-group",g.id);button.setAttribute("data-layer",-1);button.setAttribute("data-adapters",hostConnections(g).adapters.length);button.setAttribute("data-reported-connections",count);button.setAttribute("aria-label","Host "+g.label);
     button.title=g.label+(hostScope?"\n"+hostScope+" connections only":"")+"\n"+up.map(p=>p.g.label+": "+p.links.length+" connections").join("\n");
     el("span",g.label,button).className="architecture-name";
     el("span",hostCardLabel(g),button).className="architecture-ports";
     if(hostScope)el("span",hostScope+" only",button).className="architecture-focus-ports";
     button.onclick=()=>selectArchitectureSwitch(g);
    }
    if(!visible.length)el("p","No matching host in this scope.",content);
   };
   renderHosts();
  }
 }
 if(byLayer.has(-2))tier(-2);
 sizeArchitecture(root);
 $("architecture-summary").textContent=switches.length+" switches · "+(currentPlane()?(topology.components.find(c=>c.id===currentPlane())?.unit||currentPlane()):"all units / components")+
  ". Each switch shows its observed up and down port counts"+(!currentPlane()?", totaled across units":"")+". Scroll inside a layer to see all switches.";
}
function focusNeighbors(g){
 if(neighborCache.has(g.id))return neighborCache.get(g.id);
 const result={up:new Map(),down:new Map(),other:new Map()},layer=groupLayer(g);
 const direction=peer=>{
  const peerLayer=groupLayer(peer);
  if(g.kind!=="Switch"&&peer.kind==="Switch")return "up";
  return layer===-2||peerLayer===-2||peerLayer===layer?"other":peerLayer>layer?"up":"down";
 };
 const entry=(peer,link=null)=>{
  const row=result[link&&isManagementLink(link)?'other':direction(peer)];
  if(!row.has(peer.id))row.set(peer.id,{g:peer,links:[],missing:0});
  return row.get(peer.id);
 };
 for(const peerId of neighbors.get(g.id)||[]){
  const peer=groups.get(peerId);
  if(peer.nodes.every(n=>n.internal)||!groupInReview(peer))continue;
  const bundle=bundles.get(JSON.stringify([g.id,peerId].sort()));
  for(const link of bundle?.links||[]){
   if(!linkInScope(link))continue;
   const a=T.get(link.a.node),b=T.get(link.b.node);
   if(a?.chassis&&a.chassis===b?.chassis&&a.layer===b.layer)continue;
   entry(peer,link).links.push(link);
  }
 }
 const r=reviewSwitch(g);
 for(const gap of [...r.upGaps,...r.downGaps]){
  const peer=groups.get(membership.get(gap.peer));if(peer&&peer.id!==g.id&&groupInReview(peer))entry(peer).missing+=gap.count;
 }
 neighborCache.set(g.id,result);return result;
}
function connectionReview(focus,item){
 const cacheKey=JSON.stringify([focus.id,item.g.id]);if(connectionCache.has(cacheKey))return connectionCache.get(cacheKey);
 const peer=item.g,ids=new Set([focus.id,peer.id]);
 const pair=(a,b)=>ids.has(membership.get(a.node))&&ids.has(membership.get(b.node))&&membership.get(a.node)!==membership.get(b.node);
 const matches=f=>{
  if(f.topology_evidence?.active_uplink_ports!==undefined||f.category==='identity')return false;
  if(f.observed?.some(l=>linkInPlane(l)&&pair(l.a,l.b)))return true;
  const involved=new Set((f.nodes||[]).map(n=>membership.get(n)));
  if(involved.size===2&&[...ids].every(id=>involved.has(id)))return true;
  if(f.host){
   const host='host:'+f.host.toLowerCase();
   if(ids.has(host)&&hostMappingDifferences(f).some(a=>ids.has(membership.get(a.switch))||ids.has(membership.get(a.reference))))return true;
  }
  if(f.node&&f.port!==undefined)return item.links.some(l=>[l.a,l.b].some(e=>e.node===f.node&&e.port===f.port));
  return false;
 };
 const items=findings.filter(f=>findingInScope(f)&&groupFindingRelation(f)&&matches(f));
 const bad=item.links.filter(l=>!linkReady(l)).length;
 const other=items.filter(f=>f.category!=='observation'&&!['unobserved-peer-pattern','parallel-link-deficit'].includes(f.status));
 const parts=[bad?bad+' state / evidence review':'',item.missing?item.missing+' possible gaps':'',reviewReasonFor(other)].filter(Boolean);
 const high=items.some(f=>f.severity==='error'||f.risk_level==='high')||item.links.some(l=>l.conflict);
 const reason=parts.join(' · ')||(!item.links.length?'Connection state unknown':'');
 const result={items,reason,high,status:reason?'review':'observed-active'};connectionCache.set(cacheKey,result);return result;
}
function drawFocusedArchitecture(g){
 const root=$("architecture"),near=focusNeighbors(g),layer=groupLayer(g);
 const type=n=>n===2?"Core":n===1?"Spine":n===0?"Leaf":n===-1?"Hosts":n===-4?"End of path":n===-3?"Aggregation nodes":n===-2?"Unresolved switches":"Upper tier "+n;
 $("architecture-title").textContent=briefName(g)+" · connected topology";
 const heading=items=>{
  const layers=[...new Set(items.map(item=>groupLayer(item.g)))].sort((a,b)=>b-a);
  return layers.map(type).join(" / ");
 };
 const card=(item,cards,center=false)=>{
  const peer=item.g,c=switchPortCounts(peer);
  const button=el("button",null,cards);
  const connection=center?null:connectionReview(g,item);
  const reason=center?reviewReason(peer):connection.reason,high=center?highCapacityRisk(peer):connection.high;
  button.className="architecture-device"+(peer.kind==="Switch"?" architecture-switch-device":"")+(reason?" review":"")+
   (high?" high-risk":"")+
   (center?" selected":"")+(!center&&!item.links.length?" inferred-peer":"");
  button.setAttribute("data-group",peer.id);button.setAttribute("data-layer",groupLayer(peer));
  if(peer.kind==="Switch"){button.setAttribute("data-up",groupLayer(peer)===-2?"unknown":c.up);button.setAttribute("data-down",groupLayer(peer)===-2?"unknown":c.down);}
  else button.setAttribute("data-adapters",hostConnections(peer).adapters.length);
  button.setAttribute("data-basis",center?"focus":item.links.length?"observed":"inferred");
  button.setAttribute("data-review-scope",center?"device":"connection");
  if(connection)button.setAttribute("data-connection-status",connection.status);
  button.setAttribute("aria-label",type(groupLayer(peer))+" "+peer.label);
  button.title=peer.label+"\n"+groupNodes(peer).map(n=>n.id).join("\n")+(center?"\nSelected device":"\nClick to explore this device's own connections");
  el("span",peer.label,button).className="architecture-name";
  appendSwitchModel(button,peer);
  appendSwitchRoleEvidence(button,peer);
  el("span",peer.kind!=="Switch"?hostCardLabel(peer):groupLayer(peer)===-2?"↑ ?     ↓ ?":"↑ "+c.up+"     ↓ "+c.down,button).className="architecture-ports";
  if(!center){
   const ports=new Set(item.links.map(l=>endpointKey(membership.get(l.a.node)===peer.id?l.a:l.b))).size;
   el("span",(peer.kind!=="Switch"?new Set(item.links.map(l=>membership.get(l.a.node)===peer.id?l.a.node:l.b.node)).size+" adapters to selected":ports+" reported connections to selected")+(item.missing?" · "+item.missing+" possible gaps":""),button).className="architecture-focus-ports";
  }
  if(reason){el("span",reason,button).className="architecture-review-reason";button.title+=(center?(high?"\nHigh-priority device risk: ":"\nDevice review: "):(high?"\nHigh-priority connection review: ":"\nConnection review: "))+reason;}
  if(connection){
   if(!reason)el("span","Connections here: Active / LinkUp, both ends observed",button).className="architecture-connection-ok";
   const elsewhere=issuesFor(peer).filter(f=>!connection.items.includes(f));
   if(elsewhere.length){
    const deviceHigh=elsewhere.some(f=>f.risk_level==='high');
    el("span",deviceHigh?"Device-wide capacity risk · open device":"Other device issues · open device",button).className="architecture-device-context";
    button.setAttribute("data-other-device-issues",elsewhere.length);
   }
  }
  button.onclick=()=>selectArchitectureSwitch(peer);
 };
 const tier=(position,title,items,role)=>{
  const row=el("div",null,root);row.className="architecture-tier";row.setAttribute("data-position",position);row.setAttribute("data-layer",role);
  const h=el("div",null,row);h.className="architecture-tier-title";el("h3",title,h);
  if(position==="center")el("span","Selected "+(g.kind==="Switch"?"switch":"host / adapter"),h);
  else{
   const observed=items.filter(item=>item.links.length).length,suggested=items.length-observed;
   el("span",observed+" connected devices"+(suggested?" · "+suggested+" suggested peers":""),h);
  }
  if(!items.length){el("div",role===-4?"Host endpoint; no lower tier":"No connection observed in this direction",row).className="architecture-empty";return;}
  const cards=el("div",null,row);cards.className="architecture-devices";
  for(const item of items.slice().sort((a,b)=>compare(a.g.label,b.g.label)||compare(a.g.id,b.g.id)))card(item,cards,position==="center");
 };
 const connector=items=>{
  const row=el("div",null,root);row.className="architecture-connector";el("span","↓",row).className="architecture-arrow";
  const count=new Set(items.flatMap(item=>item.links.map(link=>link.id))).size;
  const missing=items.reduce((n,item)=>n+item.missing,0);
  const hostLinks=items.some(item=>item.links.some(l=>[l.a,l.b].some(e=>N.get(e.node)?.kind==='CA'&&!N.get(e.node)?.internal)));
  const label=reviewNodes.size?(hostLinks?(switchGroupReview()?' · Connected-host connections':' · Selected-host connections'):' · Shared upstream links'):'';
  el("span",count+" observed connections"+label+(missing?" · "+missing+" possible gaps":""),row);
 };
 const up=[...near.up.values()],down=[...near.down.values()],other=[...near.other.values()];
 if(up.length){tier("up",heading(up),up,groupLayer(up[0].g));connector(up);}
 tier("center",type(layer),[{g,links:[],missing:0}],layer);
 if(down.length){connector(down);tier("down",heading(down),down,groupLayer(down[0].g));}
 if(other.length)tier("other","Other / same-layer connections",other,-2);
 sizeArchitecture(root);
 $("architecture-summary").textContent="Centered on "+g.label+" · "+(currentPlane()?(topology.components.find(c=>c.id===currentPlane())?.unit||currentPlane()):"all units / components")+
  ". Neighbor colors describe connections to this device; other device-wide risks are listed separately. The center card shows device-wide issues. Counts refer to the current scope. Click a neighbor to continue, or use Back.";
}
function drawSelectedNeighbors(upStart=0,downStart=0,otherStart=0){
 const panel=$("switch-selection"),g=groups.get(selected);
 panel.hidden=!g;$("host-adapters").hidden=!g||g.kind==="Switch";$("host-adapters").replaceChildren();
 $("selected-neighbors").replaceChildren();
 if(!g)return;
 const counts=switchPortCounts(g),r=counts.review,near=focusNeighbors(g);
 $("selection-title").textContent=g.label;
 const isHost=g.kind!=="Switch",host=isHost?hostConnections(g):null;
 $("selection-counts").textContent=isHost?host.adapters.length+" network adapters · "+host.connected+" with observed connections in scope · "+host.peers+" connected switches. "+host.links.length+" reported connection records ("+host.active+" ready, "+host.unready+" state / evidence review).":
  "↑ "+counts.up+" observed up ports · ↓ "+counts.down+" observed down ports"+(counts.management?" · "+counts.management+" FNM management ports (excluded)":"")+". Select a neighbor for exact connections.";
 if(isHost)drawHostAdapters(g,host);
 const columns=$("selected-neighbors");columns.className="neighbor-columns"+(isHost?" host-neighbors":"");
 const column=(direction,start)=>{
  const up=direction==="up",other=direction==="other";
  const items=[...near[direction].values()].sort((a,b)=>(b.missing+b.links.filter(l=>!linkReady(l)).length)-
   (a.missing+a.links.filter(l=>!linkReady(l)).length)||compare(a.g.label,b.g.label));
  if(!items.length)return;
  const links=items.flatMap(item=>item.links);
  const container=el("div",null,columns);container.className="neighbor-column"+(other?" other-neighbors":"");
  const observed=items.filter(item=>item.links.length).length,suggested=items.length-observed;
  el("h3",(other?"Other / same-layer / management connections":isHost?"Connected Leaf / switches":reviewNodes.size?(up?"↑ Shared upstream connections":groupLayer(g)===0?(switchGroupReview()?"↓ Connected-host connections":"↓ Selected-host connections"):"↓ Shared downstream connections"):up?"↑ Up connections":"↓ Down connections")+" · "+observed+" observed devices"+(suggested?" · "+suggested+" suggested peers":""),container);
  if(links.some(isManagementLink))el('p','FNM management connections are excluded from data up/down counts and capacity assessment.',container).className='note';
  const risk=other?items.filter(item=>connectionReview(g,item).reason).length:up?r.upRisk:r.downRisk;
  const inspect=el("button",risk?"Review flagged connections ("+risk+")":"View connections ("+links.length+")",container);
  inspect.className="connection-review-action";inspect.setAttribute("data-direction",direction);inspect.onclick=()=>{if(other){$("detail-title").textContent="Other connections · "+g.label;showLinks(links);}else showConnectionEvidence(r,direction);};
  pager(container,items.length,start,12,offset=>drawSelectedNeighbors(up?offset:upStart,!up&&!other?offset:downStart,other?offset:otherStart));
  const cards=el("div",null,container);cards.className="neighbor-cards";
  for(const item of items.slice(start,start+12)){
   const peer=item.g,bad=item.links.filter(l=>!linkReady(l)).length,assessment=connectionReview(g,item);
   const button=el("button",peer.label,cards);button.className="neighbor-card"+(assessment.reason?" review":"")+(assessment.high?" high-risk":"");
   button.setAttribute("data-peer",peer.id);
   const ports=new Set(item.links.map(l=>endpointKey(membership.get(l.a.node)===g.id?l.a:l.b))).size;
   el("span",(isHost?new Set(item.links.map(l=>membership.get(l.a.node)===g.id?l.a.node:l.b.node)).size+" adapters · "+item.links.length+" reported connections":ports+" observed ports")+(bad?" · "+bad+" state / evidence review":"")+(item.missing?" · "+item.missing+" possible gaps":""),button);
   button.onclick=()=>{
    $("detail-title").textContent=g.label+" ↔ "+peer.label;showLinks(item.links);
    if(item.missing)el("p",item.missing+" additional connections are suggested by peer patterns; missing port numbers are unknown.",$("detail"));
   };
  }
 };
 column("up",upStart);if(!isHost)column("down",downStart);if(near.other.size)column("other",otherStart);
}
function showConnectionEvidence(review,direction,all=false){
 const g=review.g;
 openEvidence();
 const up=direction==="up",links=up?review.up:review.down,gaps=up?review.upGaps:review.downGaps;
 const flagged=links.filter(l=>!linkReady(l)||
  !up&&[l.a,l.b].some(e=>review.hostMappings.has(N.get(e.node).host?.toLowerCase()))||
  (topology.findings||[]).some(f=>f.status==="module-port-pattern-outlier"&&f.observed.some(o=>o.id===l.id)));
 const problems=(up?review.upRisk:review.downRisk)>0;
 $("detail-title").textContent=(up?"Up connections": "Down connections")+(problems&&!all?" to check · ":" · ")+g.label;
 if(all||!problems||flagged.length)showLinks(all||!problems?links:flagged);
 else{$("detail").replaceChildren();$("portmap").replaceChildren();}
 if(problems&&!all){const button=el("button","Show all "+links.length+" observed connections",$("detail"));button.onclick=()=>showConnectionEvidence(review,direction,true);}
 if(gaps.length){
  el("h3","Peer-pattern comparisons — unconfirmed",$("detail"));
  table(["Other device","What was seen","Why check"],gaps.map(item=>[
   N.get(item.peer)?.description||item.peer,item.finding.status==="parallel-link-deficit"?
    item.finding.topology_evidence.support[0].observed+' reciprocal links; peer reference '+
    [...new Set(item.finding.topology_evidence.support.map(s=>s.reference))].join(' / '):'No reciprocal connection observed',
   item.finding.status==="parallel-link-deficit"?"Similar switches have more parallel links":"Similar switches connect here; the port number is unknown"]),$("detail"));
 }
 if(!up&&review.hostMappings.size){
  el("h3","Host mappings to review",$("detail"));
  const rows=[];
  for(const f of findings)if(review.hostMappings.has(f.host))for(const a of hostMappingDifferences(f))
   if(membership.get(a.switch)===g.id&&(!currentPlane()||T.get(a.switch)?.component===currentPlane()))
    rows.push([f.host,a.adapter+" / "+a.port,N.get(a.switch)?.description||a.switch,N.get(a.reference)?.description||a.reference||"Unknown"]);
  table(["Host","Adapter / port","Connected Leaf","Usual Leaf among comparable hosts"],rows,$("detail"));
 }
 $("evidence-panel").scrollIntoView?.({behavior:"smooth",block:"start"});
}
function populateScopes(){
 for(const c of topology.components){
  const option=el("option",(c.unit||c.id)+" · "+c.nodes.length+" switch GUIDs",$("plane-filter"));option.value=c.id;
 }
}
$("finding-filter").onchange=()=>showFindings();
$("plane-filter").onchange=()=>{closeEvidence();draw();};
$("architecture-back").onclick=navigateBack;
$("architecture-overview").onclick=returnOverview;
$("show-selected-ports").onclick=()=>{const g=groups.get(selected);if(g)showPorts(new Set(groupNodes(g).map(n=>n.id)),g.label+" · Source port records");};
const sourceNotes=[];
const nameInferredCount=topology.switches.filter(r=>r.role_source==='name-inferred').length;
if(nameInferredCount)sourceNotes.push(nameInferredCount+' switch GUID roles use user-accepted name hypotheses, not verified design. Original structural evidence is retained on their cards.');
if(D.collected_at)sourceNotes.push('Capture started (source header): '+D.collected_at+'; per-port observation times are unknown.');
if(D.ports.some(p=>p.port_context))sourceNotes.push('Repeated adapter port labels retain separate peer-unit records. Physical port/cable mapping across units remains unverified.');
if(Object.values(topology.management_evidence||{}).some(e=>e.basis==='Q3400_RA-model-reference'))sourceNotes.push('FNM classification uses the verified Q3400_RA port-145 model reference; this numeric-only source does not report the FNM label directly.');
$('scan-source-note').textContent=sourceNotes.join(' ');$('scan-source-note').hidden=!sourceNotes.length;
function drawStateGuide(){
 const root=$('port-state-guide');
 el('p','Logical and physical fields describe different layers. Ready means Active / LinkUp with reciprocal, conflict-free evidence. Unknown and NoChange do not establish a current state. Idle Down ports alone are not faults. A snapshot cannot establish persistence, transition order or a root cause.',root).className='note';
 table(['Field','Reported state','Interpretation','What to verify'],(D.state_reference||[]).map(r=>[r.kind,r.name,r.interpretation,r.guidance]),root);
}
populateScopes();initializeGroupReview();drawSwitchModelGuide();drawStateGuide();
draw();
