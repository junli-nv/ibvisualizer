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
  if(!m.rows.has(key))m.rows.set(key,{local,actual:[],reference:null,gap:null});return m.rows.get(key);
 };
 const addActual=(row,remote,link)=>{if(!row.actual.some(a=>a.link.id===link.id))row.actual.push({end:remote,link});};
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
    const m=model('wiring','host:'+f.host+':'+unit,unit+" · Adapter wiring",'Peer majority '+f.votes+'/'+f.total+'; not an approved plan');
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
   const m=model('wiring','gap:'+unit,unit+" · Possible missing connections",'Dashed links are peer-pattern suggestions; missing port numbers are unknown');
   const row=rowFor(m,a,a.node+':gap:'+b.node);row.gap=b;
   row.gapCount=f.status==='parallel-link-deficit'?Math.max(...f.topology_evidence.support.map(s=>s.reference-s.observed)):1;
   if(f.status==='parallel-link-deficit')for(const link of D.links.filter(l=>[l.a.node,l.b.node].includes(a.node)&&[l.a.node,l.b.node].includes(b.node)))addActual(row,link.a.node===a.node?link.b:link.a,link);
   continue;
  }
  if(f.expected){
   const [a,b]=orient(f.expected.a,f.expected.b),unit=reviewUnit([a.node,b.node]);
   const earlier=f.category==='baseline';
   const m=model('wiring',(earlier?'baseline:':'plan:')+unit,unit+" · Observed and reference wiring",earlier?'Earlier scan is history, not approved wiring intent':'Reference from the supplied wiring plan');
   m.referenceTitle=earlier?'Earlier snapshot':'Declared wiring plan';
   rowFor(m,a).reference=b;
   const links=[...(f.observed||[]),...(linksByPort.get(endpointKey(a))||[])];
   for(const link of links){const [local,remote]=orient(link.a,link.b);addActual(rowFor(m,local),remote,link);}
   continue;
  }
  if(f.observed?.length){
   for(const link of f.observed){
    if(!linkInPlane(link))continue;
    const [a,b]=orient(link.a,link.b),unit=reviewUnit([a.node,b.node]);
    const m=model('wiring',f.status+':'+unit,unit+" · "+issueLabel(f),'Solid lines are reported connections; click a line for the endpoint records');
    addActual(rowFor(m,a),b,link);
    if(f.status==='module-port-pattern-outlier')for(const support of f.topology_evidence.support||[]){
     if(support.node!==a.node||support.port!==a.port)continue;
     const ch=chassis.get(support.reference_chassis),unit=T.get(a.node)?.unit;
     const peers=(ch?.nodes||[]).filter(id=>T.get(id)?.unit===unit);
     rowFor(m,a).reference={node:peers.length===1?peers[0]:support.reference_chassis,port:support.reference_peer_port};
     m.referenceTitle='Repeated-module reference';m.basis='Module peer majority; not an approved plan';
    }
   }
   continue;
  }
  if(f.category==='identity'){
   const m=model('identity',f.host_candidate||f.message,'Same name, separate device identities','These IDs cannot safely be merged into one host');m.nodes=f.nodes||[];continue;
  }
  if(f.node&&f.port!==undefined){
   const local={node:f.node,port:f.port},m=model('wiring','integrity:'+reviewUnit([f.node]),'Port evidence to verify','Unknown peers remain unknown');
   const row=rowFor(m,local);for(const link of linksByPort.get(endpointKey(local))||[])addActual(row,link.a.node===local.node&&link.a.port===local.port?link.b:link.a,link);
   continue;
  }
  const m=model('input','records','Input evidence incomplete','This record does not establish a physical connection');m.notes=m.notes||[];m.notes.push(f.message);
 }
 return [...models.values()].map(m=>({...m,rows:[...m.rows.values()].sort((a,b)=>
  compare(N.get(a.local.node)?.adapter||reviewNodeLabel(a.local.node),N.get(b.local.node)?.adapter||reviewNodeLabel(b.local.node))||
  (a.local.port??Infinity)-(b.local.port??Infinity)||compare(a.gap?.node||'',b.gap?.node||''))}));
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
function reviewWiring(parent,m,rows){
 const reference=rows.some(r=>r.reference),panels=reference?2:1,panelWidth=reference?570:1100;
 const targetIds=[...new Set(rows.flatMap(r=>[...r.actual.map(a=>a.end.node),r.reference?.node,r.gap?.node]).filter(Boolean))].sort((a,b)=>compare(reviewNodeLabel(a),reviewNodeLabel(b))||compare(a,b));
 const slots=new Map();
 for(const id of targetIds){
  const observed=rows.reduce((n,r)=>n+r.actual.filter(a=>a.end.node===id).length+(r.gap?.node===id?1:0),0);
  const refs=rows.filter(r=>r.reference?.node===id).length;slots.set(id,Math.max(1,observed,refs));
 }
 const height=Math.max(235,105+rows.length*66,80+targetIds.reduce((n,id)=>n+40+slots.get(id)*45+14,0));
 const svg=reviewSvg(parent,panels*panelWidth,height,m.title);
 const targetY=new Map();let y=70;
 for(const id of targetIds){targetY.set(id,y);y+=40+slots.get(id)*45+14;}
 for(let panel=0;panel<panels;panel++){
  const ref=panel===1,offset=panel*panelWidth,lx=offset+12,lw=panels===2?175:300,rx=offset+(panels===2?335:740),rw=panelWidth-(rx-offset)-12;
  reviewBox(svg,offset+2,2,panelWidth-4,height-4,'#f8fbfd','#dde7ed');
  reviewText(svg,offset+16,27,ref?(m.referenceTitle||'Reference'):'Observed wiring','review-panel-title');
  const targets=[];
  for(const row of rows){
   if(ref){if(row.reference)targets.push({row,end:row.reference,kind:'reference'});}
   else{for(const actual of row.actual)targets.push({row,end:actual.end,link:actual.link,kind:'observed'});if(row.gap)targets.push({row,end:row.gap,kind:'gap'});}
  }
  const ty=new Map();
  for(const id of targetIds){
   const group=targets.filter(t=>t.end.node===id).sort((a,b)=>(a.end.port??Infinity)-(b.end.port??Infinity)||rows.indexOf(a.row)-rows.indexOf(b.row));
   group.forEach((t,i)=>ty.set(t,targetY.get(id)+44+i*45));
  }
  for(const target of targets){
   const sy=89+rows.indexOf(target.row)*66,ey=ty.get(target);
   const difference=!ref&&target.row.reference&&(target.row.reference.node!==target.end.node||target.row.reference.port!==null&&target.row.reference.port!==target.end.port);
   const color=ref?'#3b76bb':target.kind==='gap'?'#b87e25':difference?'#bd5146':target.link&&(!target.link.active||!target.link.reciprocal||target.link.conflict)?'#c08b29':'#3c8c79';
   const line=shape('path',{d:`M${lx+lw},${sy} C${lx+lw+55},${sy} ${rx-55},${ey} ${rx},${ey}`,fill:'none',stroke:color,'stroke-width':2.5,'stroke-dasharray':ref||target.kind==='gap'?'7 5':'none',class:'review-wire','data-kind':target.kind},undefined,svg);
   reviewTitle(line,`${reviewNodeLabel(target.row.local.node)} / port ${target.row.local.port??'?'} → ${reviewNodeLabel(target.end.node)} / port ${target.end.port??'?'} · ${ref?'reference only':target.kind==='gap'?'not observed':'observed'}`);
   if(target.link){const open=()=>{$('detail-title').textContent='Observed endpoint records';showLinks([target.link]);};line.onclick=open;line.setAttribute('role','button');line.setAttribute('tabindex',0);line.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}};}
  }
  for(let i=0;i<rows.length;i++){
   const row=rows[i],yy=65+i*66;
   reviewBox(svg,lx,yy,lw,49,'#fff');
   const name=reviewNodeLabel(row.local.node),short=name.length>25?name.slice(0,24)+'…':name;
   const label=reviewText(svg,lx+9,yy+18,short,'review-device-label');
   reviewTitle(label,reviewNodeLabel(row.local.node));
   reviewText(svg,lx+9,yy+36,(N.get(row.local.node)?.adapter||row.local.adapter||T.get(row.local.node)?.unit||'')+' · Port '+(row.local.port??'unknown'),'review-port');
  }
  for(const id of targetIds){
   const yy=targetY.get(id),group=targets.filter(t=>t.end.node===id);
   reviewBox(svg,rx,yy,rw,30+slots.get(id)*45,'#fff');
   const name=reviewNodeLabel(id),short=name.length>29?name.slice(0,28)+'…':name;
   const caption=reviewText(svg,rx+9,yy+19,short,'review-device-label');reviewTitle(caption,N.get(id)?.description||chassis.get(id)?.label||id);
   for(const target of group){
    const ey=ty.get(target);
    reviewText(svg,rx+9,ey+4,'Port '+(target.end.port??'unknown'),'review-port');
    if(target.kind==='gap')reviewText(svg,rx+9,ey+20,(target.row.gapCount||1)+' suggested, not observed','review-small');
   }
  }
  if(!targets.length)reviewText(svg,rx,100,ref?'No reference supplied':'Peer not verified','review-small');
 }
}
function reviewCapacity(parent,m){
 const c=m.capacity,s=reviewSvg(parent,1000,360,m.title),high=c.risk_level==='high',color=high?'#c85547':'#bd8a31';
 const ratio=c.reported_capacity_ratio,downWidth=ratio==null?360:Math.min(610,Math.max(180,360*ratio));
 shape('path',{d:'M500,100 L500,140 M500,215 L500,265',stroke:color,'stroke-width':4,fill:'none'},undefined,s);
 reviewBox(s,320,22,360,78,'#eef5fc');reviewText(s,340,49,'UP: '+c.active_uplink_ports+' Active ports','review-panel-title');
 reviewText(s,340,76,c.role==='spine'?'Toward Core / higher tier':'Toward Spine / higher tier','review-text');
 reviewBox(s,250,140,500,75,high?'#fff0ed':'#fff7e5',color);
 reviewText(s,270,168,reviewNodeLabel(c.node),'review-panel-title');
 reviewText(s,270,193,ratio==null?'Capacity ratio unknown':`Reported down / up capacity: ${ratio.toFixed(2)}:1`,'review-port');
 reviewBox(s,500-downWidth/2,265,downWidth,78,'#eef8f4');
 reviewText(s,515-downWidth/2,293,'DOWN: '+c.active_downlink_ports+' Active ports','review-panel-title');
 reviewText(s,515-downWidth/2,319,c.role==='spine'?'Toward Leaf / lower tier':'Toward hosts / lower tier','review-text');
}
function drawReviewDiagrams(parent,items,owner){
 const models=reviewModels(items,owner);parent.replaceChildren();
 const controls=el('div',null,parent);controls.className='review-diagram-controls';
 const select=el('select',null,controls);select.setAttribute('aria-label','Review diagram / unit');
 models.forEach((m,i)=>{const o=el('option',m.title,select);o.value=String(i);});select.value='0';
 const legend=el('p','Solid = observed. Dashed = reference or suggested connection; missing port numbers stay unknown.',parent);legend.className='note';
 const body=el('div',null,parent);body.className='review-diagram-body';
 const draw=(index,start=0)=>{
  body.replaceChildren();const m=models[index];if(!m)return;
  el('p',m.basis,body).className='review-basis';
  if(m.kind==='wiring'){
   pager(body,m.rows.length,start,8,offset=>draw(index,offset));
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
