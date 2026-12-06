import {useEffect,useRef,useState} from 'react';
import {ArrowDownToLine,ArrowLeft,ArrowRight,ArrowUpRight,Check,ChevronDown,FileText,LoaderCircle,Plus,Sparkles,X,Zap} from 'lucide-react';
import type {Health,Problem,Provider,Run} from '../../lib/product-types';
import {jsonRequest} from '../../lib/request';
import {sitePath} from '../../lib/site-path';
import './run-builder.css';

type Props={health:Health|null;providers:Provider[];mode:string;reuseRun?:Run|null;onClose:()=>void;onCreated:(run:Run)=>void;onNotice:(message:string,tone?:'error'|'success')=>void;onRefreshProviders?:()=>Promise<void>};
const steps=['Problem','Provider & count','Review'];
// An empty number field stays empty (NaN) instead of becoming 0; validation reports it.
const numeric=(value:string)=>value.trim()===''?Number.NaN:Number(value);
const shown=(value:number)=>Number.isNaN(value)?'':value;

export default function RunBuilder({health,providers,mode,reuseRun,onClose,onCreated,onNotice,onRefreshProviders}:Props){
  const [step,setStep]=useState(0);
  const kind:'custom'|'reuse'=reuseRun?'reuse':'custom';
  const [providerId,setProviderId]=useState(providers.some(p=>p.id==='default')?'default':providers[0]?.id||'');
  const [name,setName]=useState(reuseRun?`More from ${reuseRun.name}`.slice(0,80):'New optimization instances');
  const [title,setTitle]=useState('');
  const [description,setDescription]=useState('');
  const [sourceUrls,setSourceUrls]=useState('');
  const [requirements,setRequirements]=useState('');
  const [parameters,setParameters]=useState('{}');
  const [synthetic,setSynthetic]=useState(true);
  const [seed,setSeed]=useState(20261110);
  const [count,setCount]=useState(1);
  const [limit,setLimit]=useState(30);
  const [busy,setBusy]=useState(false);
  const [refreshingProviders,setRefreshingProviders]=useState(false);
  const [error,setError]=useState('');
  const dialog=useRef<HTMLDivElement>(null);
  const content=useRef<HTMLDivElement>(null);
  const stepHeading=useRef<HTMLHeadingElement>(null);
  const busyRef=useRef(busy);
  const onCloseRef=useRef(onClose);
  busyRef.current=busy;
  onCloseRef.current=onClose;

  useEffect(()=>{
    const previousFocus=document.activeElement as HTMLElement;
    const oldOverflow=document.body.style.overflow;
    document.body.style.overflow='hidden';
    dialog.current?.focus();
    function key(event:KeyboardEvent){
      if(event.key==='Escape'&&!busyRef.current){event.preventDefault();onCloseRef.current();}
      if(event.key==='Tab'){
        const elements=Array.from(dialog.current?.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),textarea:not(:disabled),select:not(:disabled),a[href],summary,[tabindex="0"]')||[]).filter(element=>element.getClientRects().length);
        if(!elements.length){event.preventDefault();return;}
        const first=elements[0],last=elements[elements.length-1];
        const outside=!dialog.current?.contains(document.activeElement);
        if(event.shiftKey&&(outside||document.activeElement===first||document.activeElement===dialog.current)){event.preventDefault();last.focus();}
        else if(!event.shiftKey&&(outside||document.activeElement===last||document.activeElement===dialog.current)){event.preventDefault();first.focus();}
      }
    }
    document.addEventListener('keydown',key);
    return()=>{document.body.style.overflow=oldOverflow;document.removeEventListener('keydown',key);previousFocus?.focus();};
  },[]);
  useEffect(()=>{stepHeading.current?.focus();content.current?.scrollTo({top:0});},[step]);
  useEffect(()=>{if(!providerId&&providers.length)setProviderId(providers.some(p=>p.id==='default')?'default':providers[0].id);},[providerId,providers]);

  const requiresProvider=kind==='custom';
  const live=mode==='live'&&!!health?.can_launch;
  const selectedProvider=providers.find(provider=>provider.id===providerId);
  const apiUnavailable=requiresProvider&&(!health?.api_available||!selectedProvider);
  const problemName=kind==='reuse'?(reuseRun?.problem_title||reuseRun?.name):title.trim()||description.trim();

  function problemSources(){
    if(!description.trim())throw new Error('Describe the optimization problem before continuing.');
    if(description.trim().length>16000||requirements.trim().length>16000||title.trim().length>120)throw new Error('Keep descriptions and data requirements within 16000 characters, and the title within 120 characters.');
    const urls=[...new Set(sourceUrls.split(/\n/).map(url=>url.trim()).filter(Boolean))];
    if(urls.length>8)throw new Error('Give at most 8 source URLs.');
    for(const url of urls){
      try{const parsed=new URL(url);if(!['https:','http:'].includes(parsed.protocol)||parsed.username||parsed.password)throw new Error('invalid');}
      catch{throw new Error('Each source must be a complete HTTP or HTTPS URL without embedded credentials.');}
    }
    return urls;
  }

  function buildPayload():Record<string,unknown>{
    if(!name.trim())throw new Error('Give this run a name in Advanced settings.');
    if(!Number.isInteger(seed)||seed<0||seed+count-1>2147483647)throw new Error('Every seed must be an integer between 0 and 2147483647.');
    if(!Number.isInteger(count)||count<1||count>8)throw new Error('Choose between 1 and 8 instances.');
    if(!Number.isInteger(limit)||limit<5||limit>120)throw new Error('Choose a solve limit between 5 and 120 seconds.');
    const common={name:name.trim(),seeds:Array.from({length:count},(_,i)=>seed+i),solve_time_limit:limit};
    if(kind==='reuse'){
      if(!reuseRun)throw new Error('Select an accepted generator to reuse.');
      return {...common,mode:'generate',generator_run_id:reuseRun.id};
    }
    {
      const urls=problemSources();
      let params:unknown;
      try{params=JSON.parse(parameters);}catch{throw new Error('Problem parameters in Advanced settings must be valid JSON.');}
      if(!params||typeof params!=='object'||Array.isArray(params))throw new Error('Problem parameters must be a JSON object.');
      const serialized=JSON.stringify(params,(_key,value)=>{if(typeof value==='number'&&!Number.isFinite(value))throw new Error('Problem parameters must contain only finite numbers.');return value;});
      if(new TextEncoder().encode(serialized).length>16384)throw new Error('Problem parameters must fit within 16384 UTF-8 bytes.');
      const problem:Problem={...(title.trim()?{title:title.trim()}:{}),description:description.trim(),source_urls:urls,data_requirements:requirements.trim(),allow_synthetic_data:synthetic,parameters:params as Record<string,unknown>};
      return {...common,mode:'run',...(providerId?{provider_id:providerId}:{}),problem};
    }
  }

  function next(){
    try{
      if(step===0&&kind==='custom')problemSources();
      if(step===1)buildPayload();
      setError('');setStep(current=>Math.min(current+1,2));
    }catch(exc){setError((exc as Error).message);}
  }
  function back(){setError('');setStep(current=>Math.max(current-1,0));}
  function download(){
    try{
      const payload=buildPayload();setError('');
      const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)+'\n'],{type:'application/json'}));
      const anchor=document.createElement('a');anchor.href=url;anchor.download='optlib-run-request.json';anchor.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
      onNotice('Request downloaded. Open the local app to run it.');
    }catch(exc){setError((exc as Error).message);}
  }
  async function refreshProviders(){
    if(!onRefreshProviders||refreshingProviders)return;
    setRefreshingProviders(true);setError('');
    try{await onRefreshProviders();}
    catch(exc){setError(exc instanceof Error?exc.message:'Providers could not be refreshed. Try again.');}
    finally{setRefreshingProviders(false);}
  }
  async function launch(){
    if(busyRef.current)return;
    let payload:Record<string,unknown>;
    try{payload=buildPayload();}catch(exc){setError((exc as Error).message);return;}
    if(!live||!health){setError('Set up the local app to run this request.');return;}
    if(apiUnavailable){setError('Add an API provider to run the workflow.');return;}
    setBusy(true);setError('');
    try{
      const data=await jsonRequest<{run:Run}>('/api/runs',{method:'POST',headers:{'Content-Type':'application/json','X-Factory-Token':health.csrf_token},body:JSON.stringify(payload)});
      onCreated(data.run);
    }catch(exc){setError(exc instanceof Error?exc.message:'The run could not be launched.');setBusy(false);}
  }
  function submit(event:React.FormEvent){event.preventDefault();if(step<2)next();else if(!live)download();else void launch();}
  const refreshProviderAction=onRefreshProviders&&<div className="builder-provider-refresh"><p className="builder-help">Add the provider in the new tab, then refresh this list.</p><button type="button" className="builder-inline-link" onClick={()=>void refreshProviders()} disabled={refreshingProviders} aria-busy={refreshingProviders}>{refreshingProviders&&<LoaderCircle size={14} className="spin"/>}{refreshingProviders?'Refreshing providers…':'Refresh providers'}</button></div>;

  return <div className="modal-backdrop builder-backdrop" onMouseDown={event=>{if(event.target===event.currentTarget&&!busy)onClose();}}>
    <div data-testid="run-builder" ref={dialog} className="run-modal guided-builder" role="dialog" aria-modal="true" aria-labelledby="run-builder-title" tabIndex={-1}>
      <header className="builder-header">
        <div><h2 id="run-builder-title">Generate instances</h2><p>{live?'The workflow writes a generator and new instances for an optimization problem.':'Prepare a request here and run it in your local app.'}</p></div>
        <button type="button" className="icon-button" aria-label="Close run builder" onClick={onClose} disabled={busy}><X size={20}/></button>
      </header>
      <ol className="builder-steps" aria-label="Generation steps">
        {steps.map((label,index)=><li key={label} className={index===step?'current':index<step?'done':''} aria-current={index===step?'step':undefined}><span aria-hidden="true">{index<step?<Check size={14}/>:index+1}</span><strong>{label}</strong></li>)}
      </ol>
      <form className="builder-form" onSubmit={submit} noValidate>
        <div ref={content} className="builder-content">
          <div className="builder-step-title"><span>STEP {step+1} OF 3</span><h3 ref={stepHeading} tabIndex={-1}>{step===0?(kind==='reuse'?'Reuse a generator':'Describe your problem'):step===1?(requiresProvider?'Choose provider & instance count':'Choose instance count'):'Review & run'}</h3></div>

          {step===0&&kind==='custom'&&<div className="builder-fields">
            <label className="field-label">Problem description<textarea aria-label="Problem description" aria-describedby="builder-problem-help" value={description} onChange={event=>setDescription(event.target.value)} rows={5} maxLength={16000} placeholder="For example: production planning with several plants, inventory limits and uncertain demand, as in a MIPLIB instance." required/></label>
            <p id="builder-problem-help" className="builder-help">Describe the application, name a MIPLIB instance or link a paper. Any problem type is accepted.</p>
            <label className="field-label">Source URLs (optional)<textarea aria-label="Source URLs (optional)" value={sourceUrls} onChange={event=>setSourceUrls(event.target.value)} rows={2} placeholder="Paper or MIPLIB link, one per line"/><small>Without sources, the agent searches from your description.</small></label>
            <details className="builder-disclosure"><summary>More problem details<ChevronDown size={16}/></summary><div className="builder-disclosure-body">
              <label className="field-label">Problem title (optional)<input value={title} onChange={event=>setTitle(event.target.value)} maxLength={120} placeholder="A short name for your problem"/></label>
              <label className="field-label">Data requirements (optional)<textarea aria-label="Data requirements (optional)" value={requirements} onChange={event=>setRequirements(event.target.value)} rows={3} maxLength={16000} placeholder="Sizes, distributions, or assumptions for missing data."/></label>
              <label className="builder-checkbox"><input type="checkbox" checked={synthetic} onChange={event=>setSynthetic(event.target.checked)}/><span>Allow synthetic data when source data are unavailable</span></label>
              <p className="builder-help">The workspace builds MILP generators, which produce linear models with integer or binary variables. The run records any linearization and every assumption about generated data.</p>
            </div></details>
          </div>}

          {step===0&&kind==='reuse'&&reuseRun&&<div className="builder-fields">
            <div className="builder-context-card"><Zap size={24}/><div><strong>{reuseRun.problem_title||reuseRun.name}</strong><p>This accepted generator makes more instances with the same problem, parameters and data assumptions.</p><small>No AI calls.</small></div></div>
            <p className="builder-help">Next, choose how many new instances to create. Each uses a different random seed.</p>
          </div>}

          {step===1&&<div className="builder-fields">
            {requiresProvider?(providers.length>0?<div className="builder-provider-field">
              <label className="field-label">API provider<select aria-label="API provider" value={providerId} onChange={event=>setProviderId(event.target.value)}>{providers.map(provider=><option key={provider.id} value={provider.id}>{provider.name} · {provider.model}</option>)}</select></label>
              <p className="builder-help">The agent uses this provider to find sources and write the generator.</p>
              <a className="builder-inline-link" href={sitePath('/providers')} target="_blank" rel="noopener noreferrer">Manage providers<ArrowUpRight size={14}/></a>
            </div>:<div className="builder-info-card"><Sparkles size={21}/><div><strong>{live?'Connect an AI provider':'Use your own AI provider'}</strong><p>{live?'Add an API endpoint, model and key to run the agent.':'Choose your API endpoint and model in the local app. You can prepare the request now.'}</p><a className="builder-inline-link" href={sitePath(live?'/providers':'/docs#quick-start')} target={live?'_blank':undefined} rel={live?'noopener noreferrer':undefined}>{live?'Add provider':'Set up local app'}<ArrowRight size={14}/></a></div></div>):<div className="builder-info-card"><Zap size={21}/><div><strong>No AI provider needed</strong><p>This run makes new instances with an existing generator.</p></div></div>}
            {live&&requiresProvider&&refreshProviderAction}
            <label className="field-label builder-count">Instance count<input aria-label="Instance count" aria-describedby="builder-count-help" type="number" min={1} max={8} value={shown(count)} onChange={event=>setCount(numeric(event.target.value))} required/><small id="builder-count-help">Generate 1–8 instances, each with its own random seed.</small></label>
            <details className="builder-disclosure"><summary>Advanced settings<ChevronDown size={16}/></summary><div className="builder-disclosure-body">
              <label className="field-label">Run name<input value={name} onChange={event=>setName(event.target.value)} maxLength={80} required/></label>
              <div className="builder-field-pair"><label className="field-label">Starting seed<input type="number" min={0} max={2147483647-Math.max(0,count-1)} value={shown(seed)} onChange={event=>setSeed(numeric(event.target.value))} required/></label><label className="field-label">Solve limit (s)<input type="number" min={5} max={120} step={1} value={shown(limit)} onChange={event=>setLimit(numeric(event.target.value))} required/></label></div>
              {kind==='custom'&&<label className="field-label">Problem parameters<textarea aria-label="Problem parameters" className="json-editor" value={parameters} onChange={event=>setParameters(event.target.value)} rows={4} maxLength={16000} spellCheck={false}/><small>An optional JSON object, such as {`{"plants": 5, "periods": 12}`}.</small></label>}
            </div></details>
          </div>}

          {step===2&&<div className="builder-fields">
            <div className="builder-review-task"><FileText size={23}/><div><span>{kind==='reuse'?'REUSE GENERATOR':'YOUR PROBLEM'}</span><p>{problemName}</p></div></div>
            <dl className="builder-review-list">
              <div><dt>Instances</dt><dd>{count} new {count===1?'instance':'instances'}</dd></div>
              <div><dt>AI provider</dt><dd>{requiresProvider?(selectedProvider?<>{selectedProvider.name}<small>{selectedProvider.model}</small></>:live?'Add a provider to run':'Choose in the local app'):'Not needed'}</dd></div>
              <div><dt>Output</dt><dd>MPS model files<small>Generator, source records, and validation reports</small></dd></div>
              {kind==='custom'&&<div><dt>Missing data</dt><dd>{synthetic?'Generate synthetic data when needed':'Use available source data only'}</dd></div>}
            </dl>
            {!live&&<div className="builder-info-card"><ArrowDownToLine size={22}/><div><strong>Your request is ready to download</strong><p>This site prepares requests, and your local app runs them.</p><a className="builder-inline-link" href={sitePath('/docs#quick-start')}>Set up local app<ArrowRight size={14}/></a></div></div>}
            {live&&apiUnavailable&&<div className="builder-info-card"><Sparkles size={22}/><div><strong>Add a provider to start</strong><p>The problem is ready. Add a model API provider to run it.</p>{refreshProviderAction}</div></div>}
            {live&&!apiUnavailable&&<p className="builder-help">{requiresProvider?'The agent writes a generator and validates the new instances.':'The generator makes and validates the new instances.'} Follow the run in the workspace.</p>}
            {live&&<button type="button" className="builder-inline-link" onClick={download} disabled={busy}><ArrowDownToLine size={15}/>Download request</button>}
          </div>}
          {error&&<p className="form-error builder-error" role="alert">{error}</p>}
        </div>
        <footer className="builder-footer">
          <button type="button" className="builder-back-button" onClick={step===0?onClose:back} disabled={busy}>{step>0&&<ArrowLeft size={15}/>}{step===0?'Cancel':'Back'}</button>
          {step<2?<button type="submit" className="primary-button">Continue<ArrowRight size={16}/></button>:!live?<button type="submit" className="primary-button"><ArrowDownToLine size={16}/>Download request</button>:apiUnavailable?<a className="primary-button" href={sitePath('/providers')} target="_blank" rel="noopener noreferrer"><Plus size={16}/>Add provider</a>:<button type="submit" className="primary-button" disabled={busy}>{busy?<LoaderCircle size={16} className="spin"/>:<Sparkles size={16}/>}{busy?'Launching…':'Launch run'}</button>}
        </footer>
      </form>
    </div>
  </div>;
}
