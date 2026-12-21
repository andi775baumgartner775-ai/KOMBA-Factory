import { useEffect, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import * as T from "three";

export function Brand() {
  return <span className="brand"><img alt="" src="/favicon.svg"/>KOMBA <span>Factory</span></span>;
}

// An illustrative pair of external gears, module 2. Involute flanks allow
// the two pitch circles to roll at a constant transmission ratio.
function gear(n:number, color:number, phase:number) {
  const shape=new T.Shape();
  const base=n*Math.cos(Math.PI/9), tip=n+2;
  const inv=(a:number)=>Math.tan(a)-a;
  const radii=[n-2.5,...Array.from({length:6},(_,i)=>base+i*(tip-base)/5)];
  for(let i=0;i<n;i++) {
    for(const sign of [-1,1]) for(const r of sign<0?radii:[...radii].reverse()) {
      const a=i*2*Math.PI/n+phase+sign*((Math.PI/2-.16)/n+inv(Math.PI/9)-inv(Math.acos(Math.min(1,base/r))));
      const x=r*Math.cos(a), y=r*Math.sin(a);
      if(!i && sign<0 && r===radii[0]) shape.moveTo(x,y);
      else shape.lineTo(x,y);
    }
  }
  shape.closePath();
  const hole=(x:number,y:number,r:number)=>{
    const circle=new T.Path();
    circle.absarc(x,y,r,0,Math.PI*2,true);
    shape.holes.push(circle);
  };
  hole(0,0,4);
  for(let i=0;i<6;i++) hole(n*.59*Math.cos(i*Math.PI/3),n*.59*Math.sin(i*Math.PI/3),n*.154);
  const group=new T.Group();
  const mat=new T.MeshStandardMaterial({color,roughness:.43,metalness:.25});
  const body=new T.Mesh(new T.ExtrudeGeometry(shape,{depth:6,bevelThickness:.19,bevelSize:.12,bevelSegments:2,curveSegments:26}),mat);
  group.add(body);
  const edges=new T.LineSegments(new T.EdgesGeometry(body.geometry,32),new T.LineBasicMaterial({color:0xffffff,transparent:true,opacity:.18}));
  group.add(edges);
  for(const [outer,inner,z,depth,shade] of [[6.5,4,6,2,color],[5.3,4,8.1,.5,0x354b62],[4.3,2.4,8.6,1.3,0xe3edf6]]) {
    const ring=new T.Shape();
    ring.absarc(0,0,outer,0,2*Math.PI,false);
    const bore=new T.Path();bore.absarc(0,0,inner,0,2*Math.PI,true);ring.holes.push(bore);
    const mesh=new T.Mesh(new T.ExtrudeGeometry(ring,{depth,bevelSize:.09,bevelThickness:.08,bevelSegments:2,curveSegments:36}),
      new T.MeshStandardMaterial({color:shade,metalness:.32,roughness:.4}));
    mesh.position.z=z;group.add(mesh);
  }
  return group;
}

export function Showcase(){
  const host=useRef<HTMLDivElement>(null);
  const [playing,setPlaying]=useState(()=>!matchMedia("(prefers-reduced-motion: reduce)").matches);
  const toggle=useRef<(p:boolean)=>void>(()=>{});
  useEffect(()=>{
    const el=host.current!;
    const scene=new T.Scene();
    let renderer:T.WebGLRenderer;
    try{ renderer=new T.WebGLRenderer({antialias:true,alpha:true}); }catch{return;}
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.75));
    el.appendChild(renderer.domElement);
    const camera=new T.OrthographicCamera(-55,55,33,-33,.1,500);
    camera.up.set(0,0,1); camera.position.set(45,-104,106);camera.lookAt(0,0,3);
    const drive=gear(18,0xff6918,0),wheel=gear(30,0xb7d2ed,Math.PI/30);
    drive.position.set(-29,0,0);wheel.position.set(19,0,0);
    scene.add(drive,wheel,new T.HemisphereLight(0xf5fbff,0x7890b4,1.15));
    for(const [x,y,z,power,color] of [[-60,-40,70,2.1,0xffffff],[10,70,20,2.3,0xaddaff],[70,0,30,1,0xffddb4]]) {
      const light=new T.DirectionalLight(color,power);light.position.set(x,y,z);scene.add(light);
    }
    let frame=0,last=0;
    const render=()=>renderer.render(scene,camera);
    const ro=new ResizeObserver(()=>{
      const w=el.clientWidth,h=el.clientHeight;
      if(!w||!h)return;
      renderer.setSize(w,h);
      const half=Math.max(36,54*h/w);
      camera.top=half;camera.bottom=-half;camera.right=half*w/h;camera.left=-camera.right;
      camera.updateProjectionMatrix();render();
    });ro.observe(el);
    const tick=(now:number)=>{
      frame=requestAnimationFrame(tick);
      if(now-last<33)return;
      drive.rotation.z+=Math.min(60,now-last)*.00044;
      wheel.rotation.z=-drive.rotation.z*18/30;
      last=now;render();
    };
    toggle.current=(on)=>{cancelAnimationFrame(frame);if(on)frame=requestAnimationFrame(tick);};
    return ()=>{ro.disconnect();cancelAnimationFrame(frame);scene.traverse(o=>{
      if(o instanceof T.Mesh||o instanceof T.LineSegments){o.geometry.dispose();o.material.dispose();}
    });renderer.dispose();renderer.domElement.remove();};
  },[]);
  useEffect(()=>toggle.current(playing),[playing]);
  return <div className="showcase">
    <div ref={host} aria-hidden="true"/>
    <span>Z18 / Z30 &nbsp;·&nbsp; MODUL 2</span>
    <button type="button" aria-label={playing?"Animation pausieren":"Animation abspielen"} onClick={()=>setPlaying(!playing)}>{playing?<Pause/>:<Play/>}</button>
  </div>;
}

export function Drawing({type}:{type:string}){
  const plate=(y:number,depth:number,fill:string)=><g transform={`translate(0 ${y})`}>
    <path d={`M10 31v${depth}l48 23 44-21V33`} fill="#ccdbe9"/>
    <path d={`M58 54v${depth}l44-21V33Z`} fill="#a5bdd6"/>
    <path d="M10 31 54 10 102 33 58 54Z" fill={fill}/>
  </g>;
  return <svg className="drawing" viewBox="0 0 112 94" fill="none" stroke="#304c68" strokeWidth="1.45" strokeLinejoin="round">
    {type==="plate"?<>{plate(14,7,"#f8fbff")}<ellipse cx="35" cy="45" rx="6" ry="3" fill="#ff965f"/><path d="M9 65 58 88 104 66M58 83v9M9 60v10M104 61v10" stroke="#6888a9" strokeDasharray="3 2"/></>:
    type==="enclosure"?<>{plate(17,19,"#e3eff8")}<path fill="#96b1cd" d="M18 48 54 31 94 50 58 67Z"/><path d="M18 48 54 31v18L36 57Z" fill="#7194b6"/><path d="M10 47V26M102 49V28" strokeDasharray="3 3"/>{plate(-7,4,"#ff995d")}</>:
    <>{plate(25,6,"#dbe6f4")}{plate(12,6,"#eff5ff")}{plate(-1,6,"#fff")}<path d="M35 30 55 21 76 31 56 41Z" fill="#ff8951"/></>}
  </svg>;
}
