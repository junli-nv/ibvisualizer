"use strict";
// Port-level review drawings, built only when a review explanation is opened.
function reviewNodeLabel(id){
 const n=N.get(id);if(!n)return chassis.get(id)?.label||id||"Unknown device";
 if(n.adapter)return (n.host||n.host_candidate||n.description)+" / "+n.adapter;
 const name=n.description.replace(/^MF0;/,"").split(':')[0];
 const unit=T.get(id)?.unit;return (name.length>28?name.split('-').slice(-4).join('-'):name)+(unit?" / "+unit:"");
}
function reviewUnit(ids){
 const units=[...new Set(ids.map(id=>T.get(id)?.unit).filter(Boolean))];
 return units.length===1?units[0]:units.length?"Mixed units":"Ports";
}
function reviewPortLabel(id,port){
 const node=N.get(id),model=reportedSwitchModel(node);
 if(node?.kind==='Switch')return (model?model+' · ':'')+(typeof port==='string'?'Port label ':'IB port ')+(port??'unknown');
 return (node?.adapter?node.adapter+' · ':'')+'Port '+(port??'unknown');
}
function reviewModels(items,owner){
 const models=new Map();
 const model=(kind,key,title,basis)=>{
  const id=kind+":"+key;if(!models.has(id))models.set(id,{kind,title,basis,rows:new Map()});return models.get(id);
 };
 const orient=(a,b)=>{
  if(owner&&membership.get(b.node)===owner.id&&membership.get(a.node)!==owner.id)return [b,a];
  if(owner&&membership.get(a.node)===owner.id)return [a,b];
  return (nodeLayer(a.node)??99)<=(nodeLayer(b.node)??99)?[a,b]:[b,a];
 };
 const rowFor=(m,local,key=endpointKey(local))=>{
  if(!m.rows.has(key))m.rows.set(key,{local,actual:[],reference:null});return m.rows.get(key);
 };
 const addActual=(row,remote,link)=>{if(!row.actual.some(a=>a.link.id===link.id))row.actual.push({end:remote,link});};
 const connectionModel=unit=>model('wiring','connection:'+unit,unit+' · Connection evidence',
  'Solid lines retain reported connections and states. Dashed candidates compare peer patterns only; missing cables and ports remain unconfirmed.');
 const addState=(m,f,ids)=>{
  m.stateEvidence=m.stateEvidence||new Map();m.stateNotes=m.stateNotes||new Set();
  for(const r of f.state_evidence||[])if(ids.includes(r.node))m.stateEvidence.set(JSON.stringify([r.node,r.port,r.port_context,r.state,r.physical_state]),r);
  for(const note of f.state_notes||[])m.stateNotes.add(note);
 };
 for(const f of items){
  if(f.topology_evidence?.active_uplink_ports!==undefined){
   const c=f.topology_evidence,m=model('capacity',c.node,reviewUnit([c.node])+" · Up / down capacity","Capacity comparison, not measured congestion");m.capacity=c;continue;
  }
  const differences=hostMappingDifferences(f).filter(a=>!currentPlane()||[a.switch,a.reference].some(id=>T.get(id)?.component===currentPlane()));
  if(differences.length){
   for(const a of differences){
    const candidates=D.nodes.filter(n=>n.host?.toLowerCase()===f.host.toLowerCase()&&n.adapter?.toLowerCase()===a.adapter.toLowerCase());
    const local={node:candidates.length===1?candidates[0].id:"host:"+f.host+":"+a.adapter,port:a.port,adapter:a.adapter};
    const unit=reviewUnit([a.switch,a.reference]);
    const m=model('wiring','host:'+f.host+':'+unit,unit+" · Adapter wiring",'Peer majority '+f.votes+'/'+f.total+'; inferred comparison only');
    m.referenceTitle='Peer-majority reference';m.sourceTitle=f.host;
    const row=rowFor(m,local);row.reference={node:a.reference,port:null};
    const links=(linksByPort.get(endpointKey(local))||[]).filter(l=>[l.a,l.b].some(e=>e.node===a.switch));
    for(const link of links)addActual(row,link.a.node===local.node?link.b:link.a,link);
    if(!links.length)row.actual.push({end:{node:a.switch,port:null},link:null});
   }
   continue;
  }
  if(['unobserved-peer-pattern','parallel-link-deficit'].includes(f.status)){
   const [a,b]=orient({node:f.nodes[0],port:null},{node:f.nodes[1],port:null});
   const unit=reviewUnit([a.node,b.node]);
   const m=connectionModel(unit);
   m.comparisons=m.comparisons||[];
   const links=D.links.filter(l=>l.a.node===a.node&&l.b.node===b.node||l.a.node===b.node&&l.b.node===a.node);
   m.comparisons.push({a:a.node,b:b.node,observed:links.filter(l=>l.reciprocal&&!l.conflict).length,
    references:f.status==='parallel-link-deficit'?[...new Set(f.topology_evidence.support.map(s=>s.reference))].sort((a,b)=>a-b):null});
   for(const link of links){
    const [local,remote]=link.a.node===a.node?[link.a,link.b]:[link.b,link.a];
    addActual(rowFor(m,local),remote,link);
   }
   continue;
  }
  if(f.observed?.length){
   for(const link of f.observed){
    if(!linkInPlane(link))continue;
    const [a,b]=orient(link.a,link.b),unit=reviewUnit([a.node,b.node]);
    const m=f.status==='module-port-pattern-outlier'?
     model('wiring',f.status+':'+unit,unit+" · "+issueLabel(f),'Solid lines are reported connections; click a line for the endpoint records'):connectionModel(unit);
    m.observationNotes=m.observationNotes||new Set();
    m.observationNotes.add(issueLabel(f)+': '+[...new Set(link.observations.map(r=>[r.state,r.physical_state].filter(Boolean).join(' / ')))].join('; '));
    addState(m,f,[a.node,b.node]);
    const pairLinks=f.status==='module-port-pattern-outlier'?[link]:D.links.filter(l=>linkInPlane(l)&&
     (l.a.node===a.node&&l.b.node===b.node||l.a.node===b.node&&l.b.node===a.node));
    for(const actual of pairLinks){
     const [local,remote]=orient(actual.a,actual.b);addActual(rowFor(m,local),remote,actual);
    }
    if(f.status==='module-port-pattern-outlier')for(const support of f.topology_evidence.support||[]){
     if(support.node!==a.node||support.port!==a.port)continue;
     const ch=chassis.get(support.reference_chassis),unit=T.get(a.node)?.unit;
     const peers=(ch?.nodes||[]).filter(id=>T.get(id)?.unit===unit);
     rowFor(m,a).reference={node:peers.length===1?peers[0]:support.reference_chassis,port:support.reference_peer_port};
     m.referenceTitle='Repeated-module reference';m.basis='Module peer majority; inferred comparison only';
    }
   }
   continue;
  }
  if(f.category==='identity'){
   const m=model('identity',f.host_candidate||f.message,'Same name, separate device identities','These IDs cannot safely be merged into one host');m.nodes=f.nodes||[];continue;
  }
  if(f.node&&f.port!==undefined){
   const local={node:f.node,port:f.port,...(f.port_context?{port_context:f.port_context}:{})},m=model('wiring','integrity:'+reviewUnit([f.node]),'Port evidence to verify','Unknown peers remain unknown');
   addState(m,f,[f.node]);
   const row=rowFor(m,local);for(const link of linksByPort.get(endpointKey(local))||[])addActual(row,link.a.node===local.node&&link.a.port===local.port?link.b:link.a,link);
   continue;
  }
  const m=model('input','records','Input evidence incomplete','This record does not establish a physical connection');m.notes=m.notes||[];m.notes.push(f.message);
 }
 return [...models.values()].map(m=>({...m,rows:[...m.rows.values()].sort((a,b)=>
  compare(N.get(a.local.node)?.adapter||reviewNodeLabel(a.local.node),N.get(b.local.node)?.adapter||reviewNodeLabel(b.local.node))||
  comparePort(a.local.port,b.local.port))}));
}
function reviewSvg(parent,width,height,label){
 const s=shape('svg',{xmlns:ns,viewBox:`0 0 ${width} ${height}`,role:'img','aria-label':label},undefined,parent);s.setAttribute('class','review-svg');return s;
}
function reviewText(parent,x,y,value,cls='review-text'){
 return shape('text',{x,y,class:cls},String(value),parent);
}
function reviewBox(parent,x,y,w,h,fill='#fff',stroke='#bbcfda'){
 return shape('rect',{x,y,width:w,height:h,rx:8,fill,stroke},undefined,parent);
}
function reviewTitle(parent,value){shape('title',{},value,parent);}
function reviewPairSummary(m){
 const pairs=new Map(),seen=new Set();
 for(const row of m.rows)for(const {link} of row.actual){
  if(!link)continue;
  if(seen.has(link.id))continue;seen.add(link.id);
  const ids=[link.a.node,link.b.node].sort(),key=JSON.stringify(ids);
  if(!pairs.has(key))pairs.set(key,{ids,observed:0,ready:0});
  const pair=pairs.get(key);pair.observed++;if(linkReady(link))pair.ready++;
 }
 return [...pairs.values()];
}
function reviewWiring(parent,m,rows){
 const comparisons=m.comparisons||[];
 // Candidates are display rows only: never add them to the observed-port model
 // or its pagination/counts. A candidate represents a device-pair hypothesis.
 rows=[...comparisons.map(c=>({local:{node:c.a,port:null},actual:[],candidate:c})),...rows];
 const reference=rows.some(r=>r.reference),panels=reference?2:1,panelWidth=reference?570:1100;
 const targetIds=[...new Set(rows.flatMap(r=>[...r.actual.map(a=>a.end.node),r.reference?.node,r.candidate?.b]).filter(Boolean))].sort((a,b)=>compare(reviewNodeLabel(a),reviewNodeLabel(b))||compare(a,b));
 const slots=new Map();
 for(const id of targetIds){
  const displayed=rows.reduce((n,r)=>n+r.actual.filter(a=>a.end.node===id).length+(r.candidate?.b===id?1:0),0);
  const refs=rows.filter(r=>r.reference?.node===id).length;slots.set(id,Math.max(1,displayed,refs));
 }
 const height=Math.max(235,105+rows.length*66,80+targetIds.reduce((n,id)=>n+40+slots.get(id)*45+14,0));
 const svg=reviewSvg(parent,panels*panelWidth,height,m.title);
 if(comparisons.length)svg.setAttribute('data-evidence','mixed');
 const targetY=new Map();let y=70;
 for(const id of targetIds){targetY.set(id,y);y+=40+slots.get(id)*45+14;}
 for(let panel=0;panel<panels;panel++){
  const ref=panel===1,offset=panel*panelWidth,lx=offset+12,lw=panels===2?175:300,rx=offset+(panels===2?335:740),rw=panelWidth-(rx-offset)-12;
  reviewBox(svg,offset+2,2,panelWidth-4,height-4,'#f8fbfd','#dde7ed');
  reviewText(svg,offset+16,27,ref?(m.referenceTitle||'Reference'):comparisons.length?'Connection evidence':'Observed wiring','review-panel-title');
  if(comparisons.length)reviewText(svg,offset+16,49,'Solid = observed · dashed amber = inferred, excluded from observed counts','review-small');
  const targets=[];
  for(const row of rows){
   if(ref){if(row.reference)targets.push({row,end:row.reference,kind:'reference'});}
   else{
    if(row.candidate)targets.push({row,end:{node:row.candidate.b,port:null},kind:'inferred-gap'});
    for(const actual of row.actual)targets.push({row,end:actual.end,link:actual.link,kind:'observed'});
   }
  }
  const ty=new Map();
  for(const id of targetIds){
   const group=targets.filter(t=>t.end.node===id).sort((a,b)=>Number(!!b.row.candidate)-Number(!!a.row.candidate)||
    comparePort(a.end.port,b.end.port)||rows.indexOf(a.row)-rows.indexOf(b.row));
   group.forEach((t,i)=>ty.set(t,targetY.get(id)+44+i*45));
  }
  for(const target of targets){
   const sy=89+rows.indexOf(target.row)*66,ey=ty.get(target);
   const difference=!ref&&target.row.reference&&(target.row.reference.node!==target.end.node||target.row.reference.port!==null&&target.row.reference.port!==target.end.port);
   const candidate=target.row.candidate;
   const color=ref?'#3b76bb':candidate?'#b87e25':difference?'#bd5146':target.link&&(!linkReady(target.link))?'#c08b29':'#3c8c79';
   const line=shape('path',{d:`M${lx+lw},${sy} C${lx+lw+55},${sy} ${rx-55},${ey} ${rx},${ey}`,fill:'none',stroke:color,'stroke-width':2.5,'stroke-dasharray':ref||candidate?'7 5':'none',class:candidate?'review-candidate-wire':'review-wire','data-kind':target.kind},undefined,svg);
   const states=target.link?[...new Set(target.link.observations.map(r=>r.state+' / '+r.physical_state))].join('; '):'';
   reviewTitle(line,`${reviewNodeLabel(target.row.local.node)} / port ${target.row.local.port??'?'} → ${reviewNodeLabel(target.end.node)} / port ${target.end.port??'?'} · ${ref?'reference only':candidate?'inferred only; not an observed cable':'observed · '+states}`);
   if(!ref&&!candidate&&target.link){
    const value=(target.link.conflict?'Conflicting records · ':!target.link.reciprocal?'One-sided · ':'')+states;
    const caption=reviewText(svg,(lx+lw+rx)/2,(sy+ey)/2-9,value.length>45?value.slice(0,44)+'…':value,'review-small');
    caption.style.fill=color;
    caption.setAttribute('text-anchor','middle');reviewTitle(caption,value);
   }
   if(candidate){
    const counts=candidate.references?[...new Set(candidate.references.map(n=>n-candidate.observed))].join(' / '):null;
    const label=reviewText(svg,(lx+lw+rx)/2,sy-10,counts?counts+' fewer than peer reference':'Peer connection suggested · count unknown','review-small');
    label.setAttribute('text-anchor','middle');
   }
   if(target.link){const open=()=>{$('detail-title').textContent='Observed endpoint records';showLinks([target.link]);};line.onclick=open;line.setAttribute('role','button');line.setAttribute('tabindex',0);line.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}};}
  }
  for(let i=0;i<rows.length;i++){
   const row=rows[i],yy=65+i*66;
   reviewBox(svg,lx,yy,lw,49,row.candidate?'#fff8e9':'#fff');
   const name=reviewNodeLabel(row.local.node),short=name.length>25?name.slice(0,24)+'…':name;
   const label=reviewText(svg,lx+9,yy+18,short,'review-device-label');
   reviewTitle(label,reviewNodeLabel(row.local.node));
   reviewText(svg,lx+9,yy+36,row.candidate?'Port unknown · inferred endpoint':
    reviewPortLabel(row.local.node,row.local.port),'review-port');
  }
  for(const id of targetIds){
   const yy=targetY.get(id),group=targets.filter(t=>t.end.node===id);
   reviewBox(svg,rx,yy,rw,30+slots.get(id)*45,'#fff');
   const name=reviewNodeLabel(id),short=name.length>29?name.slice(0,28)+'…':name;
   const caption=reviewText(svg,rx+9,yy+19,short,'review-device-label');reviewTitle(caption,N.get(id)?.description||chassis.get(id)?.label||id);
   for(const target of group){
    const ey=ty.get(target);
    reviewText(svg,rx+9,ey+4,target.row.candidate?'Port unknown · inferred endpoint':reviewPortLabel(target.end.node,target.end.port),'review-port');
   }
  }
  if(!targets.length)reviewText(svg,rx,100,ref?'No reference supplied':'Peer not verified','review-small');
 }
}
function reviewCapacity(parent,m){
 const c=m.capacity,s=reviewSvg(parent,1000,360,m.title),high=c.risk_level==='high',color=high?'#c85547':'#bd8a31';
 const ratio=c.reported_capacity_ratio,downWidth=ratio==null?360:Math.min(610,Math.max(180,360*ratio));
 shape('path',{d:'M500,100 L500,140 M500,215 L500,265',stroke:color,'stroke-width':4,fill:'none'},undefined,s);
 reviewBox(s,320,22,360,78,'#eef5fc');reviewText(s,340,49,'UP: '+c.active_uplink_ports+' ready ports','review-panel-title');
 reviewText(s,340,76,c.role==='spine'?'Toward Core / higher tier':'Toward Spine / higher tier','review-text');
 reviewBox(s,250,140,500,75,high?'#fff0ed':'#fff7e5',color);
 reviewText(s,270,168,reviewNodeLabel(c.node),'review-panel-title');
 reviewText(s,270,193,ratio==null?'Capacity ratio unknown':`Reported down / up capacity: ${ratio.toFixed(2)}:1`,'review-port');
 reviewBox(s,500-downWidth/2,265,downWidth,78,'#eef8f4');
 reviewText(s,515-downWidth/2,293,'DOWN: '+c.active_downlink_ports+' ready ports','review-panel-title');
 reviewText(s,515-downWidth/2,319,c.role==='spine'?'Toward Leaf / lower tier':'Toward hosts / lower tier','review-text');
}
function drawReviewDiagrams(parent,items,owner){
 const models=reviewModels(items,owner);parent.replaceChildren();
 const controls=el('div',null,parent);controls.className='review-diagram-controls';
 const select=el('select',null,controls);select.setAttribute('aria-label','Review diagram / unit');
 models.forEach((m,i)=>{const o=el('option',m.title,select);o.value=String(i);});select.value='0';
 const legend=el('p','Solid = observed. Dashed = mapping reference or inferred candidate; candidates are excluded from observed cable counts.',parent);legend.className='note';
 const body=el('div',null,parent);body.className='review-diagram-body';
 const draw=(index,start=0)=>{
  body.replaceChildren();const m=models[index];if(!m)return;
  el('p',m.basis,body).className='review-basis';
  if(m.kind==='wiring'){
   if(m.observationNotes?.size)el('p',[...m.observationNotes].join(' · '),body).className='review-observation-note';
   if(m.stateNotes?.size)el('p',[...m.stateNotes].join(' '),body).className='note';
   if(m.stateEvidence?.size)table(['Endpoint','Port','Logical state','Physical state','Interpretation','What to verify','Source lines'],[...m.stateEvidence.values()].map(r=>[
    reviewNodeLabel(r.node),r.port,r.state,r.physical_state,r.interpretation,r.guidance,r.lines.join(', ')]),body);
   const pairs=reviewPairSummary(m);
   if(pairs.length)table(['Device pair','Observed connections','Ready (Active / LinkUp)','State / evidence review'],pairs.map(p=>[
    p.ids.map(reviewNodeLabel).join(' ↔ '),p.observed,p.ready,p.observed-p.ready]),body);
   if(m.comparisons?.length)table(['Device pair','Observed reciprocal links','Peer reference','Interpretation'],m.comparisons.map(c=>[
    reviewNodeLabel(c.a)+' ↔ '+reviewNodeLabel(c.b),c.observed,c.references?c.references.join(' / '):'Peer connection pattern',
    'Inferred comparison only; missing cable count and port mapping are unconfirmed']),body);
   if(m.rows.length)pager(body,m.rows.length,start,8,offset=>draw(index,offset));
   const holder=el('div',null,body);holder.className='review-diagram-canvas';reviewWiring(holder,m,m.rows.slice(start,start+8));
  }else if(m.kind==='capacity')reviewCapacity(body,m);
  else{
   const nodes=m.nodes||[],s=reviewSvg(body,1000,Math.max(180,80+nodes.length*66),m.title);
   reviewText(s,24,32,m.title,'review-panel-title');
   if(nodes.length)nodes.forEach((id,i)=>{reviewBox(s,24,55+i*66,952,52);reviewText(s,40,76+i*66,N.get(id)?.description||id);reviewText(s,40,97+i*66,id,'review-port');});
   else reviewText(s,24,90,'Connection cannot be established from these records. Open Raw evidence for the source.');
  }
 };
 select.onchange=()=>draw(Number(select.value));draw(0);
}
