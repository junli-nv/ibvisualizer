"use strict";
// Hardware references explain connector counts; they never remap source ports
// or constrain parsing, hierarchy, link checks, or capacity calculations.
const SWITCH_MODEL_REFERENCES={
 'Q3400-RA':{name:'NVIDIA Q3400-RA',cages:72,ports:144,rate:800,
  note:'Native XDR data-port specification; management/internal records are separate.',
  source:'https://networking-docs.nvidia.com/xdrswitcheshw/introduction'},
 'MQM9700':{name:'NVIDIA QM9700 / MQM9700',cages:32,ports:64,rate:400,
  note:'Native NDR data-port specification; split profiles can change logical numbering.',
  source:'https://docs.nvidia.com/dgx-superpod/design-guide-cabling-data-centers/latest/ndr-components.html'}
};
function reportedSwitchModel(node){
 if(node?.kind!=='Switch')return null;
 return node.description.match(/:([^:/\s]+)(?:\/[Uu]\d+)?$/)?.[1]||null;
}
function switchModelReference(model){
 const key=model?.toUpperCase().replace(/_/g,'-'),name=key==='QM9700'?'MQM9700':key;
 return Object.prototype.hasOwnProperty.call(SWITCH_MODEL_REFERENCES,name)?SWITCH_MODEL_REFERENCES[name]:null;
}
function appendSwitchModel(parent,group){
 if(group.kind!=='Switch')return;
 const names=[...new Set(groupNodes(group).map(reportedSwitchModel).filter(Boolean))].sort(compare);
 const caption=el('span','Model: '+(names.join(' / ')||'not reported'),parent);caption.className='architecture-model';
 caption.title='Model token from the source switch description; not verified hardware inventory.';
}
function drawSwitchModelGuide(){
 const root=$('switch-model-guide');root.replaceChildren();
 const entries=new Map(),byNode=new Map();
 for(const node of D.nodes){
  if(node.kind!=='Switch')continue;
  const name=reportedSwitchModel(node)||'Not reported';
  if(!entries.has(name))entries.set(name,{name,guids:0,min:Infinity,max:-Infinity,labels:new Set()});
  const entry=entries.get(name);entry.guids++;byNode.set(node.id,entry);
 }
 for(const port of D.ports){const entry=byNode.get(port.node);if(entry){
  if(typeof port.port==='number'){entry.min=Math.min(entry.min,port.port);entry.max=Math.max(entry.max,port.port);}
  else entry.labels.add(port.port);
 }}
 el('p','Models below come from switch descriptions across the whole report. IB port IDs are source identifiers, not OSFP cage numbers. Physical panel mapping remains unknown unless separately established. U labels and repeated unit records do not establish additional physical cables.',root).className='note';
 for(const entry of [...entries.values()].sort((a,b)=>compare(a.name,b.name))){
  const card=el('div',null,root);card.className='switch-model-card';card.setAttribute('data-model',entry.name);
  el('h3',entry.name,card);
  el('p',entry.guids+' switch GUIDs · observed '+(entry.labels.size?'numeric ':'')+'IB port IDs: '+(entry.min===Infinity?'unknown':entry.min+'–'+entry.max),card).className='note';
  if(entry.labels.size){
   const names=[...entry.labels].sort(compare),examples=[...names.filter(s=>s.startsWith('sw')),...names.filter(s=>!s.startsWith('sw'))].slice(0,3);
   el('p',entry.labels.size+' distinct source port labels, for example '+examples.join(', ')+'. Labels are preserved without numeric conversion.',card).className='note';
  }
  const spec=switchModelReference(entry.name);
  if(!spec){el('p','Hardware specification unknown. Source model and port IDs are preserved; no panel layout is assumed.',card);continue;}
  el('p',spec.name+' · '+spec.ports+' native '+spec.rate+' Gb/s data ports over '+spec.cages+' OSFP cages',card);
  const svg=reviewSvg(card,760,135,'One OSFP cage carries two native data ports; schematic only');
  reviewText(svg,16,24,'One OSFP cage · schematic, not a physical port map','review-panel-title');
  reviewBox(svg,16,40,300,70,'#eef5fc');
  reviewBox(svg,28,52,132,45,'#fff');reviewBox(svg,172,52,132,45,'#fff');
  reviewText(svg,42,80,spec.rate+'G port');reviewText(svg,186,80,spec.rate+'G port');
  reviewText(svg,344,77,spec.cages+' cages × 2 native ports = '+spec.ports+' data ports','review-port');
  el('p',spec.note+' Observed IB port ranges are not physical connector counts.',card).className='note';
  const link=el('a','NVIDIA hardware reference',card);link.setAttribute('href',spec.source);link.setAttribute('target','_blank');link.setAttribute('rel','noopener noreferrer');
 }
}
