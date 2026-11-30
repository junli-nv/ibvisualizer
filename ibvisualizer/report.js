"use strict";
const D=JSON.parse(document.getElementById("data").textContent);
const $=id=>document.getElementById(id);
const N=new Map(D.nodes.map(n=>[n.id,n]));
const compare=(a,b)=>a.localeCompare(b,undefined,{numeric:true});
const label=n=>n.description.replace(/^MF0;/,"").replace(/:.*$/,"");
const groups=new Map(), membership=new Map();
for(const n of D.nodes){
 const id=n.host?"host:"+n.host.toLowerCase():n.id;
 if(!groups.has(id))groups.set(id,{id,label:n.host||label(n),nodes:[],kind:n.host?"Host":n.kind});
 groups.get(id).nodes.push(n);membership.set(n.id,id);
}
let selected=null;
const el=(tag,text,parent)=>{const e=document.createElement(tag);if(text!==null)e.textContent=text;if(parent)parent.append(e);return e};
function table(headers,rows,parent){
 const t=el("table",null,parent),h=el("tr",null,el("thead",null,t));
 headers.forEach(v=>el("th",v,h));const b=el("tbody",null,t);
 for(const values of rows){const r=el("tr",null,b);values.forEach(v=>el("td",String(v??"—"),r));}
}
function showPorts(ids,title){
 $("detail-title").textContent=title;$("detail").replaceChildren();$("portmap").replaceChildren();
 const query=$("search").value.toLowerCase();
 const ports=D.ports.filter(p=>ids.has(p.node)&&JSON.stringify([N.get(p.node),p]).toLowerCase().includes(query));
 for(const p of ports){
  const button=el("button",p.port+" · "+p.state,$("portmap"));
  button.className=p.state==="Active"?"":"down";
  button.title=N.get(p.node).description+" / "+p.port;
  button.onclick=()=>{showRows([p]);};
 }
 showRows(ports);
}
function showRows(ports){
 $("detail").replaceChildren();
 table(["Device / GUID","Port","State","Width / reported rate","Peer / LID / port","Evidence"],ports.map(p=>[
  N.get(p.node).description+"\n"+p.node,p.port,p.state+" / "+p.physical_state,
  (p.width===null?"—":p.width+"X")+" / "+(p.reported_rate_gbps??"—")+" Gbps",
  p.remote_description+" / "+(p.remote_lid??"—")+" / "+(p.remote_port??"—"),
  (D.links.some(l=>l.observations.some(r=>r.node===p.node&&r.port===p.port)&&l.reciprocal)?"Both ends observed · ":"Not confirmed by both ends · ")+
  "line "+p.line+" · "+p.raw]),$("detail"));
}
const svg=$("graph"),ns="http://www.w3.org/2000/svg";
function shape(tag,attrs,text,parent=svg){
 const e=document.createElementNS(ns,tag);
 Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));
 if(text!==undefined)e.textContent=text;parent.append(e);return e;
}
const findings=[...D.issues,...D.checks], marked=new Set();
for(const f of findings){
 if(f.node)marked.add(membership.get(f.node));
 if(f.host)marked.add("host:"+f.host.toLowerCase());
 for(const e of [f.expected?.a,f.expected?.b])if(e)marked.add(membership.get(e.node));
}
function draw(){
 svg.replaceChildren();
 const visible=[...groups.values()].filter(g=>$("internal").checked||!g.nodes.every(n=>n.internal));
 const allowed=new Set(visible.map(g=>g.id)),adj=new Map();
 for(const g of visible)if(g.kind==="Switch")adj.set(g.id,new Set());
 for(const l of D.links){
  const a=membership.get(l.a.node),b=membership.get(l.b.node);
  if(adj.has(a)&&adj.has(b)){adj.get(a).add(b);adj.get(b).add(a);}
 }
 const levels=new Map();
 for(const root of [...adj.keys()].sort((a,b)=>adj.get(b).size-adj.get(a).size||compare(a,b))){
  if(levels.has(root))continue;
  levels.set(root,0);const queue=[root];
  for(let i=0;i<queue.length;i++)for(const next of adj.get(queue[i])){
   if(!levels.has(next)){levels.set(next,levels.get(queue[i])+1);queue.push(next);}
  }
 }
 const last=Math.max(0,...levels.values())+1,rows=new Map();
 for(const g of visible){
  const rank=levels.get(g.id)??last;
  if(!rows.has(rank))rows.set(rank,[]);rows.get(rank).push(g);
 }
 const pos=new Map();let y=55;
 for(const [rank,row] of [...rows].sort((a,b)=>a[0]-b[0])){
  row.sort((a,b)=>compare(a.label,b.label));
  const cols=Math.min(8,row.length);
  row.forEach((g,i)=>pos.set(g.id,{x:(1250-cols*155)/2+77.5+(i%cols)*155,y:y+Math.floor(i/cols)*80}));
  y+=Math.ceil(row.length/cols)*80+65;
 }
 svg.setAttribute("viewBox","0 0 1250 "+y);
 const bundles=new Map();
 for(const l of D.links){
  const pair=[membership.get(l.a.node),membership.get(l.b.node)].sort();
  if(!pair.every(v=>allowed.has(v)))continue;
  const k=JSON.stringify(pair);
  if(!bundles.has(k))bundles.set(k,{pair,links:[]});bundles.get(k).links.push(l);
 }
 for(const bundle of bundles.values()){
  const [a,b]=bundle.pair.map(k=>pos.get(k));
  const line=shape("path",{d:"M"+a.x+","+a.y+" L"+b.x+","+b.y,
   class:"edge"+(selected&&!bundle.pair.includes(selected)?" dim":""),"stroke-width":Math.min(10,2+Math.log2(bundle.links.length))});
  if(bundle.links.some(l=>!l.active||!l.reciprocal||l.conflict))line.style.stroke="#c47a28";
  shape("title",{},bundle.links.length+" links; click for ports",line);
  const open=()=>{
   selected=null;$("detail-title").textContent=bundle.pair.map(k=>groups.get(k).label).join(" ↔ ")+" · "+bundle.links.length+" links";
   $("portmap").replaceChildren();showRows(bundle.links.flatMap(l=>l.observations));
  };line.onclick=open;
  const count=shape("text",{x:(a.x+b.x)/2+5,y:(a.y+b.y)/2-5},String(bundle.links.length));
  count.style.cursor="pointer";count.onclick=open;
 }
 const query=$("search").value.toLowerCase();
 for(const g of visible){
  const p=pos.get(g.id),match=JSON.stringify(g).toLowerCase().includes(query);
  const cell=shape("g",{class:"device"+(query&&!match?" dim":""),tabindex:0,role:"button"});
  shape("rect",{x:p.x-72,y:p.y-23,width:144,height:46,rx:8,
   fill:marked.has(g.id)?"#fff0d6":g.kind==="Switch"?"#d7efed":"#edf3f8",
   stroke:marked.has(g.id)?"#c77e1c":"#95b8c7"},undefined,cell);
  shape("text",{x:p.x,y:p.y-2,"text-anchor":"middle"},g.label.length>21?g.label.slice(0,19)+"…":g.label,cell);
  shape("text",{x:p.x,y:p.y+14,"text-anchor":"middle"},g.kind+" · "+g.nodes.length,cell);
  shape("title",{},g.nodes.map(n=>n.description+" "+n.id).join("\n"),cell);
  cell.onclick=()=>{selected=g.id;draw();showPorts(new Set(g.nodes.map(n=>n.id)),g.label);};
  cell.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();cell.onclick();}};
 }
}
$("meta").textContent=D.source+" · "+(D.collected_at||"Capture time unknown")+" · "+D.coverage;
for(const [name,value] of [["Switches",D.nodes.filter(n=>n.kind==="Switch").length],
 ["Hosts",new Set(D.nodes.filter(n=>n.host).map(n=>n.host.toLowerCase())).size],
 ["Links",D.links.length],["Findings",findings.length]]){
 const s=el("div",null,$("stats"));el("b",value,s);el("span",name,s);
}
if(!findings.length)el("p","No reportable integrity or peer-pattern findings. This does not certify design compliance or complete check coverage.",$("findings"));
for(const f of findings){
 const box=el("div",null,$("findings"));box.className="finding "+f.severity;
 el("strong",f.category+" / "+(f.status||f.severity)+" · "+f.message,box);
 const endpointText=e=>(N.has(e.node)?N.get(e.node).description:e.node)+" / port "+e.port;
 if(f.expected)table(["Expected endpoint A","Expected endpoint B"],
  [[endpointText(f.expected.a),endpointText(f.expected.b)]],box);
 if(f.observed?.length)table(["Observed endpoint A","Observed endpoint B"],
  f.observed.map(l=>[endpointText(l.a),endpointText(l.b)]),box);
 if(f.reference){
  el("p",(f.host||"")+" · majority "+f.votes+"/"+f.total,box);
  table(["Adapter / port","Group reference","Observed"],
   f.reference.map(r=>{
    const actual=f.actual.find(a=>a.adapter===r.adapter&&a.port===r.port);
    return [r.adapter+" / "+r.port,N.get(r.switch)?.description||r.switch,
     actual?(N.get(actual.switch)?.description||actual.switch):"Not observed"];
   }),box);
 }
 const details=el("details",null,box);el("summary","Show evidence",details);
 el("pre",JSON.stringify(f,null,2),details);
}
$("search").oninput=()=>{
 draw();const g=groups.get(selected);
 showPorts(new Set(g?g.nodes.map(n=>n.id):D.nodes.map(n=>n.id)),g?g.label:"Search results");
};
$("internal").onchange=draw;
$("reset").onclick=()=>{
 selected=null;$("search").value="";$("detail").replaceChildren();$("portmap").replaceChildren();
 $("detail-title").textContent="Select a device or bundle to inspect wiring";draw();
};
draw();
