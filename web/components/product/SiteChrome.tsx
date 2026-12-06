import {useEffect,useId,useRef,useState} from 'react';
import {Check,ChevronDown,Copy,Info,Menu,Moon,Sun,X} from 'lucide-react';
import {sitePath} from '../../lib/site-path';
import {useAppearance} from '../../lib/appearance';
import {RELEASE} from '../../lib/version';
import './ProductGuide.css';

/* The mark: a diamond O, a P made of the stem and the diamond's right half, a T made of the stem and the wings. */
const MARK_LEFT='M-38 33.2L-312 273L-66 488.2L-66 395.2L-205.7 273L-38 126.3Z';
const MARK_RIGHT='M38 33.2L312 273L38 512.8L38 419.7L205.7 273L38 126.3Z';
const MARK_CAP='M0 0L38 33.2L38 126.3L0 93L-38 126.3L-38 33.2Z';
const MARK_STEM='M-38 126.3L0 93L38 126.3L38 616.8L0 650L-38 616.8Z';
const MARK_WINGS='M90.5 42L372 42L285.1 118L177.4 118ZM-90.5 42L-177.4 118L-285.1 118L-372 42Z';
const MARK=MARK_LEFT+MARK_RIGHT+MARK_CAP+MARK_STEM+MARK_WINGS;
/* Pen strokes along the centre lines; each is clipped to the parts it draws. */
const STROKE_O='M-40 464.5L-258.85 273L0 46.5L258.85 273L0 499.5';
const STROKE_STEM='M0 -40L0 700';

/** The mark drawing itself once on every page load: O, then P (the right half stays and the stem is drawn), then T (the stem stays and
 * the wings are drawn), then the whole mark fills in. */
function DrawnMark(){
  const id='brand'+useId().replace(/[^a-zA-Z0-9]/g,'');
  const clip=(name:string)=>`url(#${id}-${name})`;
  return <svg viewBox="-372 0 744 650" className="brand-draw">
    <defs>
      <clipPath id={`${id}-o`}><path d={MARK_LEFT+MARK_RIGHT+MARK_CAP}/></clipPath>
      <clipPath id={`${id}-p`}><path d={MARK_RIGHT+MARK_CAP}/></clipPath>
      <clipPath id={`${id}-s`}><path d={MARK_STEM+MARK_CAP+MARK_RIGHT}/></clipPath>
      <clipPath id={`${id}-t`}><path d={MARK_STEM+MARK_CAP}/></clipPath>
      <clipPath id={`${id}-w`}><path d={MARK_WINGS}/></clipPath>
    </defs>
    <path className="brand-draw-base" d={MARK}/>
    <path className="brand-draw-p" clipPath={clip('p')} d={STROKE_O}/>
    <path className="brand-draw-o" clipPath={clip('o')} pathLength={1} d={STROKE_O}/>
    <path className="brand-draw-t" clipPath={clip('t')} d={STROKE_STEM}/>
    <path className="brand-draw-s" clipPath={clip('s')} pathLength={1} d={STROKE_STEM}/>
    <path className="brand-draw-w" clipPath={clip('w')} pathLength={1} d="M80 80L390 80"/>
    <path className="brand-draw-w" clipPath={clip('w')} pathLength={1} d="M-80 80L-390 80"/>
  </svg>;
}

export function BrandMark({draw=false}:{draw?:boolean}){
  return <span className="brand-mark" aria-hidden="true">{draw?<DrawnMark/>:<svg viewBox="-372 0 744 650"><path d={MARK}/></svg>}</span>;
}
const REPOSITORY_NAME='optlib-org/optlib';
const REPOSITORY=`https://github.com/${REPOSITORY_NAME}`;

/** GitHub's mark, linking the header to the repository. */
function GitHubMark(){
  return <svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>;
}

/** The pages about building benchmarks of your own, under the second item of the header. */
const CUSTOM=[{href:'/workflow',label:'Overview'},{href:'/docs',label:'Documentation'}];

export function SiteHeader({path}:{path:string}){
  const [open,setOpen]=useState(false);
  const [menu,setMenu]=useState(false);
  const menuRef=useRef<HTMLDivElement>(null);
  const buttonRef=useRef<HTMLButtonElement>(null);
  const {theme,toggleTheme}=useAppearance();
  useEffect(()=>{setMenu(false);setOpen(false)},[path]);
  useEffect(()=>{
    if(!menu)return;
    const outside=(event:PointerEvent)=>{if(!menuRef.current?.contains(event.target as Node))setMenu(false)};
    const escape=(event:KeyboardEvent)=>{if(event.key==='Escape'){setMenu(false);buttonRef.current?.focus()}};
    document.addEventListener('pointerdown',outside);
    document.addEventListener('keydown',escape);
    return()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',escape)};
  },[menu]);
  const close=()=>{setMenu(false);setOpen(false)};
  const custom=CUSTOM.some(item=>item.href===path)||path==='/providers';
  const themeLabel=theme==='dark'?'Switch to light mode':'Switch to dark mode';
  return <header className="site-header guide-header"><div className="site-header-inner">
    <a href={sitePath('/')} className="site-brand" aria-label="OPTLIB homepage" onClick={close}><BrandMark draw/><span>OPTLIB</span></a>
    <button className="site-menu-toggle icon-button" aria-label={open?'Close navigation':'Open navigation'} aria-expanded={open} aria-controls="product-navigation" onClick={()=>setOpen(!open)}>{open?<X size={22}/>:<Menu size={22}/>}</button>
    <nav id="product-navigation" className={`site-nav ${open?'is-open':''}`} aria-label="Product navigation">
      <a href={sitePath('/')} aria-current={path==='/'?'page':undefined} onClick={close}>Home</a>
      <a href={sitePath('/library')} aria-current={path==='/library'||path.startsWith('/library/')?'page':undefined} onClick={close}>Library</a>
      <a href={sitePath('/usage')} aria-current={path==='/usage'||path.startsWith('/usage/')?'page':undefined} onClick={close}>Usage</a>
      <div className={`site-menu${menu?' is-open':''}`} ref={menuRef}>
        <button type="button" ref={buttonRef} className={`site-menu-button${custom?' is-current':''}`} aria-expanded={menu}
          aria-controls="custom-benchmarks-menu" onClick={()=>setMenu(!menu)}>Customize<ChevronDown size={15} aria-hidden="true"/></button>
        <div id="custom-benchmarks-menu" className="site-menu-panel">
          {CUSTOM.map(item=><a key={item.href} href={sitePath(item.href)} aria-current={path===item.href?'page':undefined} onClick={close}>{item.label}</a>)}
        </div>
      </div>
      <a href={sitePath('/developers')} aria-current={path==='/developers'?'page':undefined} onClick={close}>Developers</a>
    </nav>
    <div className="appearance-controls" role="group" aria-label="Appearance controls">
      <button type="button" className="appearance-control" onClick={toggleTheme} aria-label={themeLabel} title={themeLabel}><span className="appearance-theme-orbit"><span key={theme} className="theme-glyph">{theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}</span></span></button>
      <a className="site-repo" href={REPOSITORY} target="_blank" rel="noreferrer" title="Repository on GitHub"
        aria-label={`GitHub repository ${REPOSITORY_NAME}`}><GitHubMark/><span>{REPOSITORY_NAME}</span></a>
    </div>
  </div></header>;
}
/** A notice bar across the top of every page of the site: the release is a preview under active development. It
 * cannot be closed. */
const FEEDBACK_EMAIL='zikai.xiong@northwestern.edu';
export function SiteNotice(){
  return <aside className="site-notice" aria-label="Notice">
    <Info size={18} aria-hidden="true"/>
    <p><strong>Preview version.</strong> OPTLIB is under active development. Testing and feedback are welcome
      at <a href={`mailto:${FEEDBACK_EMAIL}`}>{FEEDBACK_EMAIL}</a>.</p>
  </aside>;
}
export function SiteFooter(){return <footer className="site-footer guide-footer site-container"><div><div className="site-footer-title"><a href={sitePath('/')} className="site-footer-brand"><BrandMark/><strong>OPTLIB</strong></a><span className="site-release">{RELEASE}</span></div><p>Realistic, validated, scalable instance generators for optimization problems.</p><p className="site-footer-authors">Hongpei Li and Zikai Xiong, Northwestern University</p></div><nav aria-label="Footer navigation"><a href={sitePath('/library')}>Library</a><a href={sitePath('/usage')}>Usage</a><a href={sitePath('/workflow')}>Customize</a><a href={sitePath('/developers')}>Developers</a><a href={REPOSITORY} target="_blank" rel="noreferrer">GitHub</a></nav></footer>}
export function CodeBlock({code,label='TERMINAL'}:{code:string;label?:string}){
  const [copied,setCopied]=useState(false);const [error,setError]=useState(false);
  async function copy(){try{await navigator.clipboard.writeText(code);setCopied(true);setError(false);setTimeout(()=>setCopied(false),2000)}catch{setError(true)}}
  return <div className="site-code"><div><span>{label}</span><button type="button" aria-label={`Copy ${label.toLowerCase()}`} onClick={copy}>{copied?<Check size={14}/>:<Copy size={14}/>}<span>{copied?'Copied':'Copy'}</span></button></div><pre><code>{code}</code></pre>{error&&<p role="status">Copying is not available here. Select the code to copy it.</p>}</div>;
}
