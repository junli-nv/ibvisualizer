"use strict";
// Store GUIDs so a reviewed device set survives changes to chassis grouping.
let reviewNodes=new Set(),draftReviewNodes=new Set(),reviewGroupIds=new Set(),reviewSeedIds=new Set(),groupPickerPage=0;
function groupInReview(g){return !reviewNodes.size||reviewGroupIds.has(g.id);}
function linkInReview(link){return !reviewNodes.size||[link.a,link.b].every(e=>reviewGroupIds.has(membership.get(e.node)));}
function buildGroupReview(){
 reviewSeedIds=new Set([...reviewNodes].map(id=>membership.get(id)).filter(id=>id&&groupInPlane(groups.get(id))));
 reviewGroupIds=new Set(reviewSeedIds);
 const queue=[...reviewSeedIds];
 const add=(from,to)=>{
  const a=groups.get(from),b=groups.get(to);if(!b||b.nodes.every(n=>n.internal)||!groupInPlane(b))return;
  const lower=groupLayer(a),upper=groupLayer(b);
  if(!(upper>lower&&upper>=0)&&!(lower===-1&&b.kind==='Switch'))return;
  if(!reviewGroupIds.has(to)){reviewGroupIds.add(to);queue.push(to);}
 };
 for(let i=0;i<queue.length;i++){
  const id=queue[i];
  for(const peer of neighbors.get(id)||[]){
   const bundle=bundles.get(JSON.stringify([id,peer].sort()));
   if(bundle?.links.some(linkInPlane))add(id,peer);
  }
  for(const f of topology.findings||[])if(['unobserved-peer-pattern','parallel-link-deficit'].includes(f.status)){
   const pair=f.nodes.map(n=>membership.get(n));if(pair.includes(id))for(const peer of pair)add(id,peer);
  }
 }
 // Explicit switch selection includes its immediate external neighbors in both directions.
 // Exploring one of those switches exposes its own neighbors, without broadening host-only groups.
 const switchSeeds=[...reviewSeedIds].filter(id=>groups.get(id).kind==='Switch');
 const expandDevice=id=>{
  const addPeer=peer=>{const g=groups.get(peer);if(g&&!g.nodes.every(n=>n.internal)&&groupInPlane(g))reviewGroupIds.add(peer);};
  for(const peer of neighbors.get(id)||[]){
   const bundle=bundles.get(JSON.stringify([id,peer].sort()));
   if(bundle?.links.some(l=>{
    if(!linkInPlane(l))return false;
    const a=T.get(l.a.node),b=T.get(l.b.node);
    return !(a?.chassis&&a.chassis===b?.chassis&&a.layer===b.layer);
   }))addPeer(peer);
  }
  for(const f of topology.findings||[])if(['unobserved-peer-pattern','parallel-link-deficit'].includes(f.status)){
   const pair=f.nodes.map(n=>membership.get(n));
   if(pair.includes(id)&&f.nodes.some(n=>!currentPlane()||T.get(n)?.component===currentPlane()))pair.forEach(addPeer);
  }
 };
 for(const id of switchSeeds)expandDevice(id);
 if(switchSeeds.length&&selected&&groups.has(selected)&&groupInPlane(groups.get(selected))){reviewGroupIds.add(selected);expandDevice(selected);}
}
function switchGroupReview(){return [...reviewSeedIds].some(id=>groups.get(id).kind==='Switch');}
function groupFindingRelation(f){
 if(!reviewNodes.size)return 'all';
 if([...reviewSeedIds].some(id=>groups.get(id).kind==='Switch'&&findingTouchesGroup(f,groups.get(id))))return 'direct';
 const ids=[...new Set(findingNodeIds(f).map(id=>membership.get(id)).filter(Boolean))];
 if(f.host){const host=groups.get('host:'+f.host.toLowerCase());if(host)ids.push(host.id);}
 if(!ids.length)return null;
 const hosts=ids.filter(id=>groups.get(id).kind!=='Switch');
 const relevant=hosts.length?hosts:ids.filter(id=>groupLayer(groups.get(id))===Math.min(...ids.map(k=>groupLayer(groups.get(k)))));
 if(!relevant.some(id=>reviewGroupIds.has(id)))return null;
 return relevant.some(id=>reviewSeedIds.has(id))?'direct':'shared';
}
function drawGroupStatus(){
 const status=$('group-review-status');
 if(!reviewNodes.size){status.textContent='All devices in '+(currentPlane()?(topology.components.find(c=>c.id===currentPlane())?.unit||currentPlane()):'the whole fabric')+'. Choose hosts or switches to review their connections.';return;}
 const items=findings.filter(f=>findingInScope(f)&&groupFindingRelation(f));
 const direct=items.filter(f=>groupFindingRelation(f)==='direct').length;
 const switchScope=switchGroupReview();
 const switches=[...reviewGroupIds].filter(id=>!reviewSeedIds.has(id)&&groups.get(id).kind==='Switch').length;
 if(!reviewSeedIds.size){status.textContent='No selected devices connect in this scope. Change Scope or clear the group filter.';return;}
 status.textContent=reviewSeedIds.size+' selected devices in scope · '+switches+(switchScope?' connected switches · ':' upstream switches · ')+direct+' direct review items · '+(items.length-direct)+(switchScope?' connected-infrastructure review items. Explicitly selected switches show upper and lower neighbors. Click a neighbor to explore further.':' shared upstream review items. Shared-switch findings may affect this group; they are not confirmed faults on the selected hosts. Host–Leaf connections belong to the selected hosts only.')+' Upstream links are shared, not per-host traffic paths. Diagram port counts cover this group; capacity assessments use the whole switch. Unknown roles may limit upstream tracing.';
}
function deviceListInput(value){return /[\[\],;\r\n]/.test(value);}
function deviceMatchesQuery(g,query){return !query||g.label.toLowerCase().includes(query)||g.nodes.some(n=>n.id.toLowerCase().includes(query)||n.description.toLowerCase().includes(query));}
function renderGroupPicker(){
 const value=$('group-device-input').value.trim(),query=deviceListInput(value)?'':value.toLowerCase(),selectedOnly=$('group-list-view').value==='selected';
 $('group-device-list-title').textContent=selectedOnly?'Selected devices':query?'Search results':'All candidate devices';
 const candidates=[...groups.values()].filter(g=>!g.nodes.every(n=>n.internal)&&(!selectedOnly||g.nodes.some(n=>draftReviewNodes.has(n.id)))&&deviceMatchesQuery(g,query))
  .sort((a,b)=>Number(b.kind!=='Switch')-Number(a.kind!=='Switch')||compare(a.label,b.label)||compare(a.id,b.id));
 const root=$('group-device-list');root.replaceChildren();
 if(groupPickerPage>=candidates.length)groupPickerPage=0;
 pager(root,candidates.length,groupPickerPage,40,start=>{groupPickerPage=start;renderGroupPicker();});
 const list=el('div',null,root);list.className='group-device-options';
 for(const g of candidates.slice(groupPickerPage,groupPickerPage+40)){
  const label=el('label',null,list),check=el('input',null,label);check.type='checkbox';check.checked=g.nodes.some(n=>draftReviewNodes.has(n.id));check.setAttribute('data-group',g.id);
  el('span',(g.kind==='Switch'?'Switch · ':'Host / adapter · ')+g.label,label);
  check.onchange=()=>{for(const n of g.nodes)if(check.checked)draftReviewNodes.add(n.id);else draftReviewNodes.delete(n.id);applyDeviceSelection();if(selectedOnly)renderGroupPicker();else updateGroupDraft();};
 }
 if(!candidates.length)el('p',selectedOnly&&!draftReviewNodes.size?(deviceListInput(value)?'List entered. Click Select matches to review these devices.':'No devices selected. Switch to All devices to add devices.'):selectedOnly?'No selected device matches this search.':'No matching device in this snapshot.',root);
 updateGroupDraft();
}
function updateGroupDraft(){
 const count=new Set([...draftReviewNodes].map(id=>membership.get(id)).filter(Boolean)).size;
 $('group-draft-status').textContent=count?count+' devices selected · Diagram and issues updated':'No group filter · Showing all devices in scope';
}
function expandDeviceList(input,limit=10000){
 const tokens=[];let token='',depth=0;
 for(const c of input){
  if(c==='['){if(depth)throw new Error('Nested brackets are not supported.');depth=1;}
  if(c===']'){if(!depth)throw new Error('Unmatched closing bracket.');depth=0;}
  if(!depth&&[',',';','\n'].includes(c)){if(token.trim())tokens.push(token.trim());token='';}else token+=c;
 }
 if(depth)throw new Error('Missing closing bracket.');if(token.trim())tokens.push(token.trim());
 const names=[];
 const expand=value=>{
  const start=value.indexOf('[');
  if(start<0){if(names.length>=limit)throw new Error('Device list exceeds '+limit+' expanded names.');names.push(value);return;}
  const end=value.indexOf(']',start),prefix=value.slice(0,start),suffix=value.slice(end+1);
  for(const part of value.slice(start+1,end).split(',')){
   const match=/^(\d+)(?:\s*-\s*(\d+))?$/.exec(part.trim());
   if(!match)throw new Error('Invalid bracket item: '+part+'. Use numbers or ranges such as HGX[082,138,390-443].');
   if(!match[2]){expand(prefix+match[1]+suffix);continue;}
   const first=Number(match[1]),last=Number(match[2]);
   if(!Number.isSafeInteger(first)||!Number.isSafeInteger(last)||last<first)throw new Error('Invalid numeric range: '+part+'.');
   if(last-first+1>limit-names.length)throw new Error('Device list exceeds '+limit+' expanded names.');
   const width=/^0\d/.test(match[1])||/^0\d/.test(match[2])?Math.max(match[1].length,match[2].length):0;
   for(let number=first;number<=last;number++)expand(prefix+String(number).padStart(width,'0')+suffix);
  }
 };
 for(const token of tokens)expand(token);return [...new Set(names)];
}
function selectDeviceMatches(){
 const value=$('group-device-input').value.trim(),isList=deviceListInput(value);
 let names;
 try{names=expandDeviceList($('group-device-input').value);}catch(error){$('group-name-status').textContent=error.message;return;}
 const resolved=new Set(),unmatched=[],ambiguous=[];
 const index=new Map();
 for(const g of groups.values())if(!g.nodes.every(n=>n.internal))for(const name of new Set([g.label,...g.nodes.flatMap(n=>[n.id,n.description])])){
  const key=name.toLowerCase();if(!index.has(key))index.set(key,new Set());index.get(key).add(g.id);
 }
 for(const name of isList?names:[]){const matches=index.get(name.toLowerCase());if(!matches?.size)unmatched.push(name);else if(matches.size>1)ambiguous.push(name);else for(const n of groups.get([...matches][0]).nodes)resolved.add(n.id);}
 if(!isList&&value){
  for(const g of groups.values())if(!g.nodes.every(n=>n.internal)&&deviceMatchesQuery(g,value.toLowerCase()))for(const n of g.nodes)resolved.add(n.id);
  if(!resolved.size)unmatched.push(value);
 }
 const message=$('group-name-status');
 if(unmatched.length||ambiguous.length||!names.length){message.textContent=[!names.length?'Enter device names, GUIDs or hostlists such as HGX[082,138,390-443].':'',unmatched.length?'Not found: '+unmatched.join(', '):'',ambiguous.length?'Ambiguous; use GUIDs: '+ambiguous.join(', '):''].filter(Boolean).join(' ');return;}
 draftReviewNodes=resolved;groupPickerPage=0;$('group-device-input').value='';$('group-list-view').value='selected';
 const count=new Set([...resolved].map(id=>membership.get(id))).size;
 message.textContent=(isList?'All '+names.length+' entries matched. ':count+' matching devices selected. ')+'Reviewing '+count+' devices now. Diagram and issues updated.';applyDeviceSelection();renderGroupPicker();
}
function applyDeviceSelection(){
 reviewNodes=new Set(draftReviewNodes);topologyHistory.length=0;
 const seeds=[...new Set([...reviewNodes].map(id=>membership.get(id)))];
 selected=seeds.length===1&&groups.get(seeds[0])?.kind==='Switch'?seeds[0]:null;
 $('finding-filter').value='';$('search').value='';$('connection-view').value='all';
 $('evidence-panel').open=false;$('evidence-panel').hidden=true;
 draw();
}
function initializeGroupReview(){
 $('group-list-view').value='all';
 $('group-list-view').onchange=()=>{groupPickerPage=0;renderGroupPicker();};
 $('group-device-input').oninput=()=>{
  groupPickerPage=0;const value=$('group-device-input').value.trim();
  if(value)$('group-list-view').value=deviceListInput(value)?'selected':'all';
  $('group-name-status').textContent=!value?'':deviceListInput(value)?'Device list entered. Click Select matches to validate and review it.':'Search results below. Check devices to add them, or click Select matches to replace the selection with these results.';
  renderGroupPicker();
 };
 $('group-select-names').onclick=selectDeviceMatches;
 $('group-clear-draft').onclick=()=>{draftReviewNodes.clear();$('group-name-status').textContent='';$('group-list-view').value='all';$('group-device-input').value='';groupPickerPage=0;applyDeviceSelection();renderGroupPicker();};
 $('clear-group-review').onclick=()=>{reviewNodes.clear();draftReviewNodes.clear();topologyHistory.length=0;selected=null;$('evidence-panel').hidden=true;$('evidence-panel').open=false;$('group-list-view').value='all';$('group-device-input').value='';groupPickerPage=0;draw();renderGroupPicker();};
 $('group-review').ontoggle=()=>{if($('group-review').open){draftReviewNodes=new Set(reviewNodes);$('group-list-view').value=reviewNodes.size?'selected':'all';$('group-device-input').value='';groupPickerPage=0;renderGroupPicker();}};
}
