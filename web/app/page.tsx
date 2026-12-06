import {useEffect,useState} from 'react';
import type {MouseEvent} from 'react';
import Landing from '../components/product/Landing';
import LibraryHome from '../components/library/LibraryHome';
import LibraryCatalog from '../components/library/LibraryCatalog';
import LibraryEntryPage from '../components/library/LibraryEntryPage';
import RunEntryPage from '../components/library/RunEntryPage';
import Documentation from '../components/product/Documentation';
import ProviderSettings from '../components/product/ProviderSettings';
import Workspace from '../components/product/Workspace';
import Developers from '../components/product/Developers';
import FileFormats,{ModelFormat} from '../components/library/FileFormats';
import {SiteFooter,SiteHeader,SiteNotice} from '../components/product/SiteChrome';
import {routePath,sitePath} from '../lib/site-path';
import {MODEL_FORMATS,libraryRoute,type ModelFormatId} from '../lib/library';

const routes=['/','/library','/workflow','/docs','/workspace','/workspace/entry','/providers','/developers','/usage','/usage/mps','/usage/qps','/usage/dat-s'];
/** The model format a page below Usage documents, if the path is one. */
const modelFormat=(path:string)=>MODEL_FORMATS.find(format=>path===`/usage/${format}`) as ModelFormatId|undefined;
const known=(path:string)=>routes.includes(path)||libraryRoute(path)!==null;
/** The page of a library address: every collection's problems, one collection's, or one entry. */
function libraryPage(path:string){
  const route=libraryRoute(path)!;
  return route.family?<LibraryEntryPage key={path} path={path}/>:<LibraryCatalog key={path} collection={route.collection}/>;
}
function currentRoute(){return `${window.location.pathname}${window.location.search}${window.location.hash}`;}
export default function App(){
  const [location,setLocation]=useState(currentRoute);
  const path=routePath(location.split(/[?#]/)[0]);
  useEffect(()=>{const update=()=>setLocation(currentRoute());window.addEventListener('popstate',update);return()=>window.removeEventListener('popstate',update)},[]);
  useEffect(()=>{const titles:Record<string,string>={'/':'Optimization problem library','/library':'Problems','/workflow':'Customize','/docs':'Documentation','/workspace':'Workspace','/workspace/entry':'Published generator','/providers':'API providers','/developers':'Developers','/usage':'Usage','/usage/mps':'model.mps','/usage/qps':'model.qps','/usage/dat-s':'model.dat-s'};const library=libraryRoute(path);document.title=`${titles[path]||(library?.family?'Library entry':library?'Collection':'Page not found')} · OPTLIB`;const hash=window.location.hash;if(hash)requestAnimationFrame(()=>document.getElementById(hash.slice(1))?.scrollIntoView());else window.scrollTo(0,0)},[location,path]);
  function navigate(event:MouseEvent<HTMLDivElement>){
    if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
    const anchor=(event.target as Element).closest('a');
    if(!anchor||anchor.target||anchor.hasAttribute('download'))return;
    const url=new URL(anchor.href,window.location.href);
    if(url.origin!==window.location.origin||!known(routePath(url.pathname))||url.searchParams.has('access_token'))return;
    event.preventDefault();window.history.pushState({},'',url);setLocation(currentRoute());
  }
  return <div onClick={navigate}>{path==='/workspace'?<Workspace key={location.split('#')[0]}/>:<div className="site-shell"><a className="skip-link" href="#site-main">Skip to content</a><SiteNotice/><SiteHeader path={path}/><main id="site-main">{path==='/'?<LibraryHome/>:libraryRoute(path)?libraryPage(path):path==='/workspace/entry'?<RunEntryPage key={location}/>:path==='/workflow'?<Landing/>:path==='/docs'?<Documentation/>:path==='/providers'?<ProviderSettings/>:path==='/developers'?<Developers/>:modelFormat(path)?<ModelFormat format={modelFormat(path)!}/>:path==='/usage'?<FileFormats/>:<section className="site-container site-page-intro"><span className="eyebrow">404</span><h1>Page not found</h1><p>There is no page at this address.</p><a className="primary-button" href={sitePath('/')}>Go to the homepage</a></section>}</main><SiteFooter/></div>}</div>;
}
