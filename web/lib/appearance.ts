import {useSyncExternalStore} from 'react';

type Theme = 'light' | 'dark';
type Appearance = {theme:Theme;motionEnabled:boolean;systemReducedMotion:boolean};
const listeners=new Set<()=>void>();
let initialized=false;
let themePreference:Theme|null=null;
let colorQuery:MediaQueryList|null=null;
let motionQuery:MediaQueryList|null=null;
let snapshot:Appearance={theme:'light',motionEnabled:true,systemReducedMotion:false};
const serverSnapshot=snapshot;

function stored(key:string){try{return localStorage.getItem(key)}catch{return null}}
function persist(key:string,value:string){try{localStorage.setItem(key,value)}catch{/* Appearance remains usable when browser storage is blocked. */}}
/** The theme follows the system until a visitor chooses one; decorative motion follows the system's reduced-motion setting. */
function update(){
  const theme=themePreference||(colorQuery?.matches?'dark':'light');
  const systemReducedMotion=!!motionQuery?.matches;
  const motionEnabled=!systemReducedMotion;
  document.documentElement.dataset.theme=theme;
  document.documentElement.dataset.motion=motionEnabled?'full':'reduced';
  document.documentElement.style.colorScheme=theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content',theme==='dark'?'#0f1318':'#ffffff');
  if(snapshot.theme===theme&&snapshot.motionEnabled===motionEnabled&&snapshot.systemReducedMotion===systemReducedMotion)return;
  snapshot={theme,motionEnabled,systemReducedMotion};
  listeners.forEach(listener=>listener());
}

/** Called before mounting React; the inline head bootstrap covers the initial paint. */
export function initializeAppearance(){
  if(initialized||typeof window==='undefined')return;
  initialized=true;
  const theme=stored('optlib-theme');
  themePreference=theme==='light'||theme==='dark'?theme:null;
  colorQuery=window.matchMedia('(prefers-color-scheme: dark)');
  motionQuery=window.matchMedia('(prefers-reduced-motion: reduce)');
  colorQuery.addEventListener('change',update);
  motionQuery.addEventListener('change',update);
  window.addEventListener('storage',event=>{
    if(event.key!=='optlib-theme'&&event.key!==null)return;
    const value=stored('optlib-theme');
    themePreference=value==='light'||value==='dark'?value:null;
    update();
  });
  update();
}
function subscribe(listener:()=>void){listeners.add(listener);return()=>{listeners.delete(listener)}}
function toggleTheme(){themePreference=snapshot.theme==='dark'?'light':'dark';persist('optlib-theme',themePreference);update()}
export function useAppearance(){
  initializeAppearance();
  const current=useSyncExternalStore(subscribe,()=>snapshot,()=>serverSnapshot);
  return {...current,toggleTheme};
}
