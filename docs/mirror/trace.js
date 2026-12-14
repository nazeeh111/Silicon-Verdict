/* Geometry in integer DEF database units. Only centerlines are shown. */
(() => {
  'use strict';
  const data=SV_MIRROR.trace;
  const shape=document.getElementById('route'), sink=document.getElementById('sink');
  const source='bankA0:Q', lost='_159_:B';
  const x=n=>88+(n-89760)*.026, y=n=>36+(39900-n)*.026;
  const blue='#165bac', brown='#984106', ink='#17243b', pale='#8299ac';
  const name=s=>s.replace(':','/');
  function add(tag,props,text){
    const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [k,v] of Object.entries(props))el.setAttribute(k,v);
    if(text)el.textContent=text;
    shape.append(el);
  }
  for(const terminal of Object.keys(data.paths)){
    if(terminal!==source)sink.add(new Option(name(terminal)+(terminal===lost?' · missing in extraction':''),terminal));
  }
  sink.value=lost;
  function draw(){
    const current=sink.value, track=data.paths[current], gap=current===lost;
    shape.replaceChildren();
    const line=(a,b,c,d,color,width)=>add('line',{x1:x(a),y1:y(b),x2:x(c),y2:y(d),stroke:color,'stroke-width':width,'stroke-linecap':'round'});
    for(const w of data.wires)line(...w.slice(1),pale,3);
    let length=0,changes=0;
    for(let i=1;i<track.length;i++){
      const [level,a,b]=track[i-1],[next,c,d]=track[i];
      if(level!==next){changes++;continue}
      line(a,b,c,d,blue,5);
      length+=Math.abs(a-c)+Math.abs(b-d);
    }
    for(const via of data.vias){
      const [a,b]=via.center;
      add('circle',{cx:x(a),cy:y(b),r:4,fill:'#fff',stroke:ink,'stroke-width':1.5});
    }
    for(const [key,steps] of Object.entries(data.paths)){
      const [,a,b]=steps.at(-1);
      const color=key===lost?brown:(key===current||key===source?blue:ink);
      for(const [ax,ay,bx,by] of data.pins[key].rectangles){
        add('rect',{x:x(ax),y:y(by),width:x(bx)-x(ax),height:y(ay)-y(by),fill:color,'fill-opacity':.16,stroke:color,'stroke-width':.7});
      }
      add('circle',{cx:x(a),cy:y(b),r:4,fill:color});
      if(key===current)add('circle',{cx:x(a),cy:y(b),r:10,fill:'none',stroke:color,'stroke-width':2});
      const left=key==='_154_:B'||key==='_132_:B';
      const onBranch=key==='_132_:B';
      const tx=onBranch?x(a)-7:x(a)+(left?-18:key===lost?34:22);
      const ty=onBranch?y(b)-14:y(b)+4;
      add('text',{x:tx,y:ty,fill:color,'font-size':13,'text-anchor':left?'end':'start','font-weight':key===current?700:500},name(key));
    }
    document.getElementById('distance').textContent=(length/1000).toFixed(2)+' μm of planar centerline · '+changes+' layer changes. Metal widths and via heights are omitted.';
    document.getElementById('connection').textContent=gap?
      'The blue path reaches this pin. The resistor file puts it in a two-node component without the driver.':
      'The routing file and the resistor network both connect this pin to bankA0/Q.';
  }
  sink.onchange=draw;
  draw();
})();
