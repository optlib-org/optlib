import {useEffect,useRef,useState} from 'react';
import {Check,Plus} from 'lucide-react';
import {CONTRIBUTE_PROMPT,REQUEST_ISSUE} from '../../lib/contribute';
import {sitePath} from '../../lib/site-path';

/** The homepage's Add instances button: it copies the instruction for a coding agent and shows it in a card below. */
export default function AddInstances(){
  const [open,setOpen]=useState(false);
  const [copied,setCopied]=useState<boolean|null>(null);
  const root=useRef<HTMLDivElement>(null);
  const button=useRef<HTMLButtonElement>(null);
  useEffect(()=>{
    if(!open)return;
    const outside=(event:PointerEvent)=>{if(!root.current?.contains(event.target as Node))setOpen(false)};
    const escape=(event:KeyboardEvent)=>{if(event.key==='Escape'){setOpen(false);button.current?.focus()}};
    document.addEventListener('pointerdown',outside);
    document.addEventListener('keydown',escape);
    return()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',escape)};
  },[open]);
  async function show(){
    if(open){setOpen(false);return}
    setOpen(true);
    try{await navigator.clipboard.writeText(CONTRIBUTE_PROMPT);setCopied(true)}catch{setCopied(false)}
  }
  return <div className="lib-add" ref={root}>
    <button type="button" ref={button} className="lib-add-button" aria-expanded={open} aria-controls="add-instances-card"
      onClick={show}><Plus size={16} aria-hidden="true"/>Add instances</button>
    {open&&<div id="add-instances-card" className="lib-add-card" role="dialog" aria-label="Add instances">
      <p className="lib-add-status" role="status">{copied?<><Check size={15} aria-hidden="true"/>Copied to your clipboard</>
        :copied===false?'Copy the instruction below':'Copying'}</p>
      <pre className="lib-add-prompt">{CONTRIBUTE_PROMPT}</pre>
      <p className="lib-add-note">Paste it into Claude Code, Codex or any coding agent that can run a shell. The agent asks
        for the problem and its paper, runs the AI workflow on your machine and opens a pull request with the new
        problem. A problem can also be requested through a <a href={REQUEST_ISSUE} target="_blank"
        rel="noreferrer">GitHub issue</a>, and the <a href={sitePath('/usage#customize')}>Usage</a> page explains both.</p>
    </div>}
  </div>;
}
