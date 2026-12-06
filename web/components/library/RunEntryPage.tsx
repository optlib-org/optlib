import {useEffect,useState} from 'react';
import {sitePath} from '../../lib/site-path';
import {jsonRequest} from '../../lib/request';
import {useLibrary} from '../../lib/library';
import type {LibraryEntry} from '../../lib/library';
import type {RunDetail} from '../../lib/product-types';
import {EntryView} from './LibraryEntryPage';
import './Library.css';

/** The page the publish stage of a run wrote (``/workspace/entry?run=ID``), as the library shows its entries. */
export default function RunEntryPage(){
  const run=new URLSearchParams(window.location.search).get('run')||'';
  const [state,setState]=useState<{entry?:LibraryEntry;error?:string}>({});
  const {index}=useLibrary();
  useEffect(()=>{
    let live=true;
    jsonRequest<RunDetail>(`/api/runs/${encodeURIComponent(run)}`)
      .then(detail=>{if(live)setState(detail.published?.entry?{entry:detail.published.entry}:{error:'This run has no published page yet.'})},
        error=>{if(live)setState({error:error instanceof Error?error.message:String(error)})});
    return()=>{live=false};
  },[run]);
  const artifact=(name:string)=>`/api/runs/${encodeURIComponent(run)}/artifacts/${name}`;
  const crumbs=<nav className="lib-breadcrumb" aria-label="Breadcrumb"><a href={sitePath('/workspace')}>Workspace</a>
    <span aria-hidden="true">/</span><span>{run}</span>{state.entry&&<><span aria-hidden="true">/</span><span>{state.entry.family}</span></>}</nav>;
  if(!state.entry)return <section className="site-container lib-page">{crumbs}
    <p className="lib-muted">{state.error||'Loading the published page…'}</p></section>;
  return <article className="site-container lib-page lib-entry">{crumbs}
    <EntryView entry={state.entry} bundleUrl={artifact('library.zip')} patternsUrl={state.entry.files.patterns?artifact('patterns.json'):null}
      collection={index?.collections.find(item=>item.id===state.entry!.collection)}/>
  </article>;
}
