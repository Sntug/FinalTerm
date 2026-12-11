(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;root.CVGraphUI=api;})(globalThis,function(){
'use strict';
function overlap(a,b){return !(a.right<b.left||a.left>b.right||a.bottom<b.top||a.top>b.bottom);}
function planWeightLabels(candidates,obstacles,width,height){
 const result=[],occupied=obstacles.slice(),limit=Math.min(300,Math.floor(width*height/3000));
 const ordered=candidates.slice().sort((a,b)=>b.weight-a.weight||String(a.id).localeCompare(String(b.id)));
 for(const e of ordered){
  if(result.length>=limit)break;
  const w=String(e.weight).length*8+10,h=20;
  for(const t of [.5,.35,.65,.2,.8]){
   const x=e.x1+(e.x2-e.x1)*t,y=e.y1+(e.y2-e.y1)*t;
   const box={left:x-w/2,top:y-h/2,right:x+w/2,bottom:y+h/2};
   if(box.left<6||box.top<6||box.right>width-6||box.bottom>height-6||occupied.some(b=>overlap(box,b)))continue;
   result.push({...box,id:e.id,weight:e.weight,x,y});
   occupied.push({left:box.left-3,top:box.top-3,right:box.right+3,bottom:box.bottom+3});break;
  }
 }
 return result;
}
function readView(store,key,ids){
 try{
  const v=JSON.parse(store&&store.getItem(key));
  if(!v||v.version!==1)return {};
  const result={showAll:v.showAll===true,overrides:{}};
  if(v.camera&&[v.camera.x,v.camera.y,v.camera.scale].every(Number.isFinite)&&v.camera.scale>=.001&&v.camera.scale<=10)result.camera=v.camera;
  if(ids.has(v.selected))result.selected=v.selected;
  for(const [id,p] of Object.entries(v.overrides||{}))if(ids.has(id)&&p&&Number.isFinite(p.x)&&Number.isFinite(p.y))result.overrides[id]={x:p.x,y:p.y};
  return result;
 }catch(_){return {};}
}
function toolbar(container){
 const div=document.createElement('div');div.style.cssText='position:absolute;top:8px;right:8px;left:8px;z-index:5;display:flex;gap:8px;flex-wrap:wrap;align-items:center;pointer-events:none';
 container.appendChild(div);return div;
}
function control(parent,tag,text){
 const e=document.createElement(tag);e.textContent=text||'';e.style.cssText='pointer-events:auto;background:white;color:#17324d;border:1px solid #cbd5e1;border-radius:6px;padding:6px 9px;font:13px Arial';parent.appendChild(e);return e;
}
function installWeightLabels(network,nodes,edges,container){
 const weighted=edges.get().filter(e=>e.weightLabel&&Number.isFinite(e.weight));
 if(!weighted.length)return;
 const status=document.createElement('span');status.style.cssText='position:absolute;bottom:6px;left:50%;transform:translateX(-50%);background:#fffffff0;padding:3px 8px;font:12px Arial;color:#526170;pointer-events:none';container.appendChild(status);
 let dragging=false;
 network.on('dragStart',()=>{dragging=true;});network.on('dragEnd',()=>{dragging=false;network.redraw();});
 network.on('afterDrawing',function(ctx){
  if(dragging)return;
  const positions=network.getPositions(),obstacles=[];
  for(const id of nodes.getIds()){
   const b=network.getBoundingBox(id),p=network.canvasToDOM({x:b.left,y:b.top}),q=network.canvasToDOM({x:b.right,y:b.bottom});
   obstacles.push({left:Math.min(p.x,q.x)-3,top:Math.min(p.y,q.y)-3,right:Math.max(p.x,q.x)+3,bottom:Math.max(p.y,q.y)+3});
  }
  const candidates=[];
  for(const e of weighted){const a=positions[e.from],b=positions[e.to];if(!a||!b)continue;const p=network.canvasToDOM(a),q=network.canvasToDOM(b);candidates.push({id:e.id,weight:e.weight,x1:p.x,y1:p.y,x2:q.x,y2:q.y});}
  const labels=planWeightLabels(candidates,obstacles,container.clientWidth,container.clientHeight),scale=network.getScale();
  ctx.save();ctx.font=(12/scale)+'px Arial';ctx.textAlign='center';ctx.textBaseline='middle';
  for(const label of labels){const p=network.DOMtoCanvas({x:label.x,y:label.y}),w=(label.right-label.left)/scale,h=20/scale;ctx.fillStyle='rgba(255,255,255,.95)';ctx.fillRect(p.x-w/2,p.y-h/2,w,h);ctx.fillStyle='#24384d';ctx.fillText(String(label.weight),p.x,p.y);}
  ctx.restore();status.textContent=labels.length+'/'+weighted.length+' số bài chung · Phóng to để xem thêm';
 });
}
function installFullGraphView(network,nodes,edges,container,key){
 let store;try{store=window.sessionStorage;}catch(_){}
 const ids=new Set(nodes.getIds()),saved=readView(store,key,ids),overrides=saved.overrides||{};
 const restore=Object.entries(overrides).map(([id,p])=>({id,x:p.x,y:p.y,physics:false}));if(restore.length)nodes.update(restore);
 let selected=saved.selected||null,showAll=saved.showAll||false,visible=new Set(),timer,initialized=false;
 const tools=toolbar(container),search=control(tools,'input');search.placeholder='Tìm tác giả, bài, tổ chức…';search.style.width='220px';
 const searchButton=control(tools,'button','Tìm nút'),fit=control(tools,'button','Vừa khung');
 const toggleLabel=control(tools,'label'),toggle=document.createElement('input');toggle.type='checkbox';toggle.checked=showAll;toggleLabel.appendChild(toggle);toggleLabel.append(' Hiện toàn bộ cạnh');
 const status=control(tools,'span','Chọn một nút để xem các kết nối');status.style.border='none';
 function save(){clearTimeout(timer);timer=setTimeout(()=>{try{const p=network.getViewPosition();store&&store.setItem(key,JSON.stringify({version:1,camera:{x:p.x,y:p.y,scale:network.getScale()},selected,showAll,overrides}));}catch(_){}},120);}
 function updateEdges(){
  const next=new Set(showAll?edges.getIds():(selected?network.getConnectedEdges(selected):[]));
  const updates=[];for(const id of visible)if(!next.has(id))updates.push({id,hidden:true});for(const id of next)if(!visible.has(id))updates.push({id,hidden:false});
  if(updates.length)edges.update(updates);visible=next;
  const n=selected&&nodes.get(selected);status.textContent=showAll?'Đang hiện toàn bộ '+edges.length.toLocaleString()+' cạnh':n?n.label+' · '+next.size+' cạnh':'Toàn bộ nút · Chọn một nút để xem kết nối';
 }
 function select(id,focus){selected=ids.has(id)?id:null;network.selectNodes(selected?[selected]:[],false);updateEdges();if(selected&&focus)network.focus(selected,{scale:1.2,animation:false});save();}
 network.on('select',p=>{selected=ids.has(p.nodes[0])?p.nodes[0]:null;updateEdges();save();});
 network.on('dragEnd',p=>{if(p.nodes&&p.nodes.length)Object.assign(overrides,network.getPositions(p.nodes));save();});network.on('zoom',save);
 toggle.onchange=()=>{showAll=toggle.checked;updateEdges();save();};fit.onclick=()=>{network.fit({animation:false});save();};
 function find(){const q=search.value.trim().toLocaleLowerCase();if(!q)return;const found=nodes.get().find(n=>String(n.searchName||n.label).toLocaleLowerCase()===q)||nodes.get().find(n=>String(n.searchName||n.label).toLocaleLowerCase().includes(q)||String(n.id).toLocaleLowerCase().includes(q));if(found)select(found.id,true);else status.textContent='Không có nút khớp tên';}
 searchButton.onclick=find;search.onkeydown=e=>{if(e.key==='Enter')find();};
 function visibleGraph(){if(container.clientWidth<=0)return;if(!initialized){initialized=true;if(saved.camera)network.moveTo({position:{x:saved.camera.x,y:saved.camera.y},scale:saved.camera.scale,animation:false});else network.fit({animation:false});if(selected)network.selectNodes([selected],false);updateEdges();}else network.redraw();}
 new ResizeObserver(()=>requestAnimationFrame(visibleGraph)).observe(container);requestAnimationFrame(visibleGraph);
 window.addEventListener('pagehide',()=>{try{clearTimeout(timer);const p=network.getViewPosition();store&&store.setItem(key,JSON.stringify({version:1,camera:{x:p.x,y:p.y,scale:network.getScale()},selected,showAll,overrides}));}catch(_){}});
 return {select,save};
}
return {planWeightLabels,readView,installWeightLabels,installFullGraphView};
});
