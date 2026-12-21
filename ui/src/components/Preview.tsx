import { useEffect, useRef, useState } from "react";
import { Pause, Play, RotateCcw, LoaderCircle } from "lucide-react";
import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { api } from "../api";
import { b64, mat4, type MeshData } from "../viewer/core";

type Frame = Record<string,{translation:number[];rotation:number[]}>;
interface PreviewData {frames:Frame[]; parts:Record<string,{mesh:MeshData; matrix:number[][]}>}

function mount(host:HTMLElement, data:PreviewData) {
  const renderer=new T.WebGLRenderer({antialias:true,alpha:true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio,1.5));
  host.appendChild(renderer.domElement);
  const scene=new T.Scene(), camera=new T.PerspectiveCamera(33,1,.01,10000);
  camera.up.set(0,0,1);
  const controls=new OrbitControls(camera,renderer.domElement);
  const objects=Object.entries(data.parts).map(([id,{mesh,matrix}],index)=>{
    const geometry=new T.BufferGeometry();
    geometry.setAttribute("position",new T.BufferAttribute(b64(mesh.positions,Float32Array),3));
    geometry.setAttribute("normal",new T.BufferAttribute(b64(mesh.normals,Float32Array),3));
    geometry.setIndex(new T.BufferAttribute(b64(mesh.indices,Uint32Array),1));
    const obj=new T.Mesh(geometry,new T.MeshStandardMaterial({color:[0x6190c2,0xff893d,0x354961,0x39ad96][index%4],roughness:.48,metalness:.1,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1}));
    const edgeGeo=new T.BufferGeometry();
    edgeGeo.setAttribute("position",new T.BufferAttribute(b64(mesh.edge_segments,Float32Array),3));
    obj.add(new T.LineSegments(edgeGeo,new T.LineBasicMaterial({color:0x142942,transparent:true,opacity:.45})));
    obj.applyMatrix4(mat4(matrix));
    scene.add(obj);
    geometry.computeBoundingBox();
    return {id,obj};
  });
  const pose=(t:number)=>{
    if(!data.frames.length)return;
    const u=t*(data.frames.length-1);
    const i=Math.min(Math.floor(u),data.frames.length-2);
    for(const {id,obj} of objects){
      const a=data.frames[i][id],b=data.frames[i+1][id];
      if(!a)continue;
      for(let j=0;j<3;j++){
        obj.position.setComponent(j,T.MathUtils.lerp(a.translation[j],b.translation[j],u-i));
      }
      const angle=(j:number)=>T.MathUtils.degToRad(T.MathUtils.lerp(a.rotation[j],b.rotation[j],u-i));
      obj.rotation.set(angle(0),angle(1),angle(2));
    }
  };
  const bounds=new T.Box3();
  for(let i=0;i<=12;i++){
    pose(i/12);
    for(const {obj} of objects){
      obj.updateMatrix();
      bounds.union(obj.geometry.boundingBox!.clone().applyMatrix4(obj.matrix));
    }
  }
  pose(0);
  const pivot=bounds.getCenter(new T.Vector3()),radius=bounds.getSize(new T.Vector3()).length()/2||1;
  scene.add(new T.HemisphereLight(0xffffff,0x9cadc6,1.85));
  const sun=new T.DirectionalLight(0xffffff,2);
  sun.position.set(-4,-6,9);scene.add(sun);
  function paint(){renderer.render(scene,camera);}
  function reset(){
    controls.target.copy(pivot);
    camera.position.set(.66,-1,1.35).normalize().multiplyScalar(radius*3.65/Math.min(1,camera.aspect)).add(pivot);
    camera.near=radius/100;camera.far=radius*150;
    camera.updateProjectionMatrix();controls.update();paint();
  }
  controls.addEventListener("change",paint);
  const ro=new ResizeObserver(()=>{
    const w=host.clientWidth,h=host.clientHeight;
    if(w&&h){renderer.setSize(w,h);camera.aspect=w/h;reset();}
  });
  ro.observe(host);
  return {reset,draw:(t:number)=>{pose(t);paint();},dispose:()=>{
    ro.disconnect();controls.dispose();
    scene.traverse(o=>{if(o instanceof T.Mesh||o instanceof T.LineSegments){o.geometry.dispose();o.material.dispose();}});
    renderer.dispose();renderer.domElement.remove();
  }};
}

export function Preview({id,values,moving}:{id:string;values:string;moving:boolean}){
  const host=useRef<HTMLDivElement>(null);
  const view=useRef<ReturnType<typeof mount>|null>(null);
  const [ready,setReady]=useState(false),[error,setError]=useState("");
  const [playing,play]=useState(()=>!matchMedia("(prefers-reduced-motion: reduce)").matches);
  const slider=useRef<HTMLInputElement>(null),time=useRef(0);
  useEffect(()=>{
    let live=true;
    setReady(false);setError("");time.current=0;
    if(slider.current)slider.current.value="0";
    const timer=setTimeout(async()=>{
      try{
        const result=await api.post<PreviewData>("/api/library/preview",{key:id,values:JSON.parse(values)});
        if(!live||!host.current)return;
        view.current=mount(host.current,result);setReady(true);
      }catch(e){if(live)setError((e as Error).message);}
    },240);
    return ()=>{live=false;clearTimeout(timer);view.current?.dispose();view.current=null;};
  },[id,values]);
  useEffect(()=>{
    if(!ready||!playing||!moving)return;
    let last=performance.now(),frame=0;
    const tick=(now:number)=>{
      frame=requestAnimationFrame(tick);
      if(now-last<32)return;
      time.current=(time.current+Math.min(now-last,80)/4000)%2;last=now;
      const t=1-Math.abs(1-time.current);
      view.current?.draw(t);
      if(slider.current)slider.current.value=String(t);
    };
    frame=requestAnimationFrame(tick);
    return ()=>cancelAnimationFrame(frame);
  },[moving,playing,ready]);
  return <section className="scene-preview" aria-label="Modellvorschau">
    <div className="scene-canvas" ref={host} data-testid="library-scene"/>
    {!ready&&<span className="scene-loading" role="status">{error||<><LoaderCircle/> Vorschau wird berechnet</>}</span>}
    <div className="scene-controls">
      {moving?<><button type="button" disabled={!ready} data-testid="motion-play" aria-label={playing?"Pausieren":"Abspielen"} onClick={()=>play(!playing)}>{playing?<Pause/>:<Play/>}</button>
        <input aria-label="Bewegungsposition" type="range" min="0" max="1" defaultValue="0" step=".001" disabled={!ready} ref={slider}
          onChange={e=>{e.stopPropagation();play(false);time.current=Number(e.target.value);view.current?.draw(time.current);}}/></>:<small>Ziehen zum Drehen · Rad zum Zoomen</small>}
      <button type="button" disabled={!ready} aria-label="Ansicht zurücksetzen" onClick={()=>view.current?.reset()}><RotateCcw/></button>
    </div>
  </section>;
}
