const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const filename = path.join(__dirname, 'lib/graph_ui.js');
assert.ok(fs.existsSync(filename), 'Graph client interactions are required');
const api = require(filename);
const obstacles=[{left:85,top:70,right:115,bottom:110}];
const candidates=[{id:'weak',weight:1,x1:10,y1:90,x2:190,y2:90},{id:'strong',weight:5,x1:100,y1:10,x2:100,y2:190}];
const labels=api.planWeightLabels(candidates,obstacles,200,200);
assert.ok(labels.length>0);
assert.equal(labels[0].weight,5);
for(let i=0;i<labels.length;i++) {
 const a=labels[i];
 assert.ok(a.left>=0 && a.top>=0 && a.right<=200 && a.bottom<=200);
 for(const b of [...obstacles,...labels.slice(0,i)]) assert.ok(a.right<b.left || a.left>b.right || a.bottom<b.top || a.top>b.bottom, 'Numeric labels must avoid names and each other');
}
const storage={getItem:key=>({a:JSON.stringify({version:1,camera:{x:2,y:3,scale:.8},selected:'a',overrides:{a:{x:4,y:5}}}),bad:'not JSON'})[key]};
assert.equal(api.readView(storage,'a',new Set(['a'])).selected,'a');
assert.deepEqual(api.readView(storage,'bad',new Set(['a'])),{});
assert.deepEqual(api.readView(storage,'other-snapshot',new Set(['a'])),{});
assert.equal(api.readView(storage,'a',new Set(['b'])).selected,undefined);
console.log('Graph client: collision-free weights and snapshot-scoped view cache passed');

// Exercise the real controller with DOM/DataSet adapters; no browser automation.
function element(tag){return {tag,style:{},children:[],appendChild(child){this.children.push(child);},append(text){this.children.push(text);},clientWidth:900,clientHeight:700};}
global.document={createElement:element};
const written={};
const browserEvents={};
global.window={sessionStorage:{getItem:key=>key==='view1'?JSON.stringify({version:1,camera:{x:20,y:30,scale:.7},selected:'a',overrides:{a:{x:7,y:8}}}):null,setItem:(k,v)=>written[k]=JSON.parse(v)},addEventListener:(k,f)=>browserEvents[k]=f};
global.ResizeObserver=class{constructor(callback){this.callback=callback;}observe(){this.callback();}};
global.requestAnimationFrame=f=>f();
function dataset(items){const values=new Map(items.map(x=>[x.id,{...x}]));return {length:values.size,getIds:()=>[...values.keys()],get:id=>id===undefined?[...values.values()]:values.get(id),update:updates=>{for(const p of updates)values.set(p.id,{...values.get(p.id),...p});}};}
function network(){const events={};return {events,camera:null,fitCalls:0,selected:[],on:(k,f)=>events[k]=f,selectNodes(ids){this.selected=ids.slice();},getConnectedEdges:id=>id==='a'?['e1']:['e2'],moveTo(p){this.camera=p;},fit(){this.fitCalls++;},redraw:()=>{},focus(id,p){this.focused=id;this.camera={position:{x:1,y:2},scale:p.scale};},getViewPosition(){return this.camera?this.camera.position:{x:0,y:0};},getScale(){return this.camera?this.camera.scale:1;}};}
const clientNodes=dataset([{id:'a',label:'A'},{id:'b',label:'B',searchName:'B full name'}]);
const clientEdges=dataset([{id:'e1',hidden:true},{id:'e2',hidden:true}]);
const clientNetwork=network();
const container=element('div');
const controller=api.installFullGraphView(clientNetwork,clientNodes,clientEdges,container,'view1');
assert.equal(clientNetwork.fitCalls,0,'Cached camera must not be reset by initial resize');
assert.equal(clientNetwork.camera.scale,.7);
assert.equal(clientNodes.get('a').x,7);
assert.equal(clientEdges.get('e1').hidden,false);
assert.equal(clientEdges.get('e2').hidden,true);
// Actual vis commit order on A -> B: deselectNode, selectNode, unified select.
clientNetwork.selected=['b'];
if(clientNetwork.events.deselectNode)clientNetwork.events.deselectNode({nodes:clientNetwork.selected.slice()});
if(clientNetwork.events.selectNode)clientNetwork.events.selectNode({nodes:clientNetwork.selected.slice()});
if(clientNetwork.events.select)clientNetwork.events.select({nodes:clientNetwork.selected.slice()});
assert.deepEqual(clientNetwork.selected,['b'],'Direct A-to-B click must keep the new selection');
assert.equal(clientEdges.get('e2').hidden,false,'B incident edges must appear immediately');
controller.select('b',true);
assert.equal(clientNetwork.focused,'b');
assert.equal(clientEdges.get('e1').hidden,true);
assert.equal(clientEdges.get('e2').hidden,false);
browserEvents.pagehide();
assert.equal(written.view1.selected,'b');
assert.equal(written.view1.camera.scale,1.2);
const freshNetwork=network();
api.installFullGraphView(freshNetwork,dataset([{id:'a',label:'A'}]),dataset([]),element('div'),'new-snapshot');
assert.equal(freshNetwork.fitCalls,1,'A different snapshot starts with its own view');
console.log('Graph client: restored camera/drag positions and incident-edge switching passed');
