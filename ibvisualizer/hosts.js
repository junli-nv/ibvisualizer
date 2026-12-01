"use strict";
const hostConnectionCache=new Map();
function hostConnections(g){
 if(hostConnectionCache.has(g.id))return hostConnectionCache.get(g.id);
 const adapters=g.nodes.filter(n=>n.kind==='CA'&&!n.internal),ids=new Set(adapters.map(n=>n.id));
 const links=new Map();
 for(const id of ids)for(const p of portsByNode.get(id)||[])for(const link of linksByPort.get(endpointKey(p))||[]){
  const remote=ids.has(link.a.node)?link.b:link.a;
  if(N.get(remote.node)?.kind==='Switch'&&linkInScope(link))links.set(link.id,link);
 }
 const rows=[...links.values()],connected=new Set(),peers=new Set();
 for(const link of rows){const local=ids.has(link.a.node)?link.a:link.b,remote=local===link.a?link.b:link.a;connected.add(local.node);peers.add(membership.get(remote.node));}
 const active=rows.filter(l=>linkReady(l)).length;
 const result={adapters,links:rows,connected:connected.size,peers:peers.size,active,unready:rows.length-active};hostConnectionCache.set(g.id,result);return result;
}
function hostCardLabel(g){const h=hostConnections(g);return h.adapters.length+' adapters · '+h.peers+' switches';}
function drawHostAdapters(g,h){
 const root=$('host-adapters');root.replaceChildren();
 const units=[...new Set(topology.components.filter(c=>!currentPlane()||c.id===currentPlane()).map(c=>c.unit||c.id))];
 el('h3','Network adapters · '+h.adapters.length,root);
 el('p','Each adapter may have records under multiple units. These records are not additional network cards or a physical cable count.',root).className='note';
 const state=link=>(link.conflict?'Conflicting records · ':!link.reciprocal?'One-sided record · ':'')+
  [...new Set(link.observations.map(p=>(p.state||'Unknown')+' / '+(p.physical_state||'Unknown')))].join('; ');
 const rows=h.adapters.slice().sort((a,b)=>compare(a.adapter||a.description,b.adapter||b.description)).map(n=>{
  const links=h.links.filter(l=>l.a.node===n.id||l.b.node===n.id);
  const peer=link=>link.a.node===n.id?link.b:link.a;
  const names=[...new Set(links.map(l=>groups.get(membership.get(peer(l).node))?.label||N.get(peer(l).node)?.description))];
  const status=part=>part.length?part.map(l=>'Reported port '+(l.a.node===n.id?l.a.port:l.b.port)+': '+state(l)).join('\n'):'Not observed';
  return [n.adapter||n.description,names.join('\n')||'No connection observed',...(units.length?units.map(unit=>status(links.filter(l=>{const t=T.get(peer(l).node),c=topology.components.find(c=>c.id===t?.component);return (c?.unit||c?.id)===unit;}))):[status(links)])];
 });
 table(['Adapter','Connected Leaf / switch',...(units.length?units:['Reported connection state'])],rows,root);
}
