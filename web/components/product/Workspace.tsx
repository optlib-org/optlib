import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {ArrowDownToLine,ArrowRight,Check,Code2,Database,FileText,LoaderCircle,Plus,RefreshCw,Search,ShieldCheck,Square,X} from 'lucide-react';
import RunBuilder from './RunBuilder';
import {GenericResult,GenericValidation} from './GenericResult';
import {SiteHeader,SiteFooter} from './SiteChrome';
import {sitePath} from '../../lib/site-path';
import {isActive,number} from '../../lib/product-types';
import {jsonRequest} from '../../lib/request';
import type {Feasibility,Health,Instance,InstanceRow,Provider,Run,RunDetail} from '../../lib/product-types';
import './workspace.css';

/** The technical record without the job scheduler's own keys and tool names, which say nothing about the run. */
const recordValue=(key:string,value:unknown)=>key.startsWith('slurm')?undefined
  :value==='sacct'||value==='squeue'?'scheduler':value;

type View='create'|'results';
type Notice={message:string;tone?:'error'|'success'};
const successful=(state:string)=>['complete','completed'].includes(state);
const stopped=(state:string)=>['failed','cancelled','canceled','interrupted'].includes(state);
function statusLabel(state:string){return successful(state)?'Complete':stopped(state)?'Stopped':'In progress';}
function Status({state}:{state:string}){return <span className={'cw-status '+(successful(state)?'good':stopped(state)?'bad':'working')}>{successful(state)?<Check size={14}/>:stopped(state)?<Square size={11}/>:<LoaderCircle size={14} className="spin"/>}{statusLabel(state)}</span>;}
const stageNames=['Find sources','Build generator','Review model','Validate instances','Publish','Ready'];
const stagePhase:Record<string,number>={start:0,source_discovery:0,skills_selected:0,reference_statistics:0,fetch_evidence:0,fetch_reference:0,problem_definition:0,source_followup:0,generation_rules_left_out:0,problem_undefined:0,agent_specification:1,declared_families:1,agent_implementation:1,static_validation:1,agent_static_fix:1,resumed_before_review:1,agent_review:2,review_reused:2,agent_crosscheck:2,crosscheck_adjudication:2,crosscheck_adjudicated:2,problem_checker:2,problem_check_adjudication:2,problem_check_adjudicated:2,objective_question:2,agent_repair:2,data_recipe_amended:2,parameter_schema_changed:2,frozen_model_restored:2,frozen_model_released:2,parameter_defaults:2,parameter_defaults_restored:2,validation_failed:2,compute_validation:3,problem_recheck:3,job_submitted:3,job_state:3,reuse_generator:3,sample_batch:3,complete:4,publish_started:4,publish_step:4,published:5,sample_complete:5};
function stageIndex(stage:string):number|null{return stage in stagePhase?stagePhase[stage]:null;}
function feasibilityLabel(value?:Feasibility|null){return !value?'Not recorded':value.certified?'Certified':'Unverified';}
function basisLabel(value?:Feasibility|null){const names:Record<string,string>={witness:'planted witness',incumbent:'solver incumbent'};return [value?.basis?.length?value.basis.map(item=>names[item]||item).join(' + '):'',value?.witness_invalid?'witness invalid':''].filter(Boolean).join(' · ');}
function solverLabel(status?:string){return !status?'':status==='timelimit'?'time limit':status.replaceAll('_',' ');}
function seedLabel(row:InstanceRow){return ['Seed '+row.seed,row.feasibility?.certified?'certified':''].filter(Boolean).join(' · ');}
const detailTabs=['files','checks','details'] as const;
const publishSteps:Record<string,string>={entry:'Library entry',data_rules:'Data rules',formulation:'Typeset formulation',defaults:'Defaults search',scale:'Scale and nonzero patterns',sizes:'Size formula',reference:'Reference paper',page:'Page'};
/** The publish stage of an accepted run: each step's outcome, the page it wrote and the generator folder. */
function Published({run,published,publishing}:{run:string;published:NonNullable<RunDetail['published']>;publishing:boolean}){
  const entry=published.entry;
  return <section className="cw-published" aria-labelledby="cw-published-title">
    <div className="cw-output-heading"><div><h3 id="cw-published-title">{entry?'Published generator':'Publishing the generator'}</h3>
      <p>{entry?<>{entry.title} has a page like those in the library.</>:'The page and the generator folder appear when the steps below finish.'}</p></div>
      {entry&&<div className="cw-published-links"><a className="outline-button" href={sitePath(`/workspace/entry?run=${encodeURIComponent(run)}`)}>Open the page <ArrowRight size={15}/></a>
        <a className="text-button" href={`/api/runs/${encodeURIComponent(run)}/artifacts/library.zip`} download>{entry.family}.zip <ArrowDownToLine size={15}/></a></div>}</div>
    <ol className="cw-publish-steps">{published.steps.map(item=><li key={item.step} className={item.status}><span>{item.status==='done'?<Check size={13}/>:item.status==='failed'?<X size={13}/>:<Square size={10}/>}</span>
      <div><strong>{publishSteps[item.step]||item.step}</strong>{item.detail&&<small>{item.detail}</small>}</div></li>)}
      {publishing&&<li className="running"><span><LoaderCircle size={13} className="spin"/></span><div><strong>{publishSteps[Object.keys(publishSteps)[published.steps.length]]||'Publishing'}</strong></div></li>}</ol>
  </section>;
}
function readableStage(stage:string){const names:Record<string,string>={fetch_reference:'Downloading the reference instance',agent_static_fix:'Fixing generated code',agent_crosscheck:'Writing independent model checks',sample_batch:'Sampling a batch of seeds',sample_complete:'Sampling finished',source_discovery:'Finding sources',skills_selected:'Choosing modelling guides',reference_statistics:'Reading the reference instance',fetch_evidence:'Reading sources',problem_definition:'Defining the problem from its source',source_followup:'Searching again for the defining source',generation_rules_left_out:'Leaving out generation rules the sources do not state',problem_undefined:'No source defines the problem',problem_checker:'Writing the solution checker',problem_check_adjudication:'Judging a checker disagreement',problem_check_adjudicated:'Checker disagreement judged',problem_recheck:'Validating again with a new checker',objective_question:'Checking the objective against the problem',agent_specification:'Defining the model',declared_families:'Listing the constraint families',agent_implementation:'Writing the generator',static_validation:'Checking generated code',agent_review:'Reviewing the model',review_reused:'Keeping an earlier approval',crosscheck_adjudication:'Judging a model disagreement',crosscheck_adjudicated:'Model disagreement judged',agent_repair:'Repairing the generator',data_recipe_amended:'Revising the data recipe',parameter_schema_changed:'Changing the size parameters',frozen_model_restored:'Keeping the reviewed model',frozen_model_released:'Reopening the reviewed model',parameter_defaults:'Lowering default sizes',parameter_defaults_restored:'Restoring default sizes',compute_validation:'Validating instances',job_submitted:'Waiting for a compute worker',job_state:'Compute worker update',complete:'Generator accepted',publish_started:'Publishing the generator',publish_step:'Publishing the generator',published:'Generator published',failed:'Run stopped',validation_failed:'A check failed',reuse_generator:'Reusing the accepted generator',resumed_before_review:'Resuming review',start:'Starting'};return names[stage]||stage.replaceAll('_',' ');}

export default function Workspace(){
  const [view,setView]=useState<View>('create');
  const [mode,setMode]=useState<'loading'|'live'|'offline'>('loading');
  const [health,setHealth]=useState<Health|null>(null);
  const [providers,setProviders]=useState<Provider[]>([]);
  const [runs,setRuns]=useState<Run[]>([]);
  const [selectedRun,setSelectedRun]=useState('');
  const [detail,setDetail]=useState<RunDetail|null>(null);
  const [selectedSeed,setSelectedSeed]=useState<number|null>(null);
  const [instance,setInstance]=useState<Instance|null>(null);
  const [tab,setTab]=useState<'files'|'checks'|'details'>('files');
  const [query,setQuery]=useState('');
  const [modal,setModal]=useState(false);
  const [reuseRun,setReuseRun]=useState<Run|null>(null);
  const [notice,setNotice]=useState<Notice|null>(null);
  const [error,setError]=useState('');
  const [detailError,setDetailError]=useState('');
  const [refreshing,setRefreshing]=useState(false);
  const [refreshTick,setRefreshTick]=useState(0);
  const [cancelBusy,setCancelBusy]=useState(false);
  const backendEstablished=useRef(false);
  const toast=useCallback((message:string,tone:Notice['tone']='success')=>setNotice({message,tone}),[]);
  useEffect(()=>{const timer=setTimeout(()=>setNotice(null),5000);return ()=>clearTimeout(timer)},[notice]);
  function navigate(next:View){setView(next);window.scrollTo({top:0,behavior:'smooth'});}
  const bootstrap=useCallback(async()=>{
    setError('');
    try{
      let info:Health|null=null;
      try{const probe=await fetch('/api/health',{signal:AbortSignal.timeout(8000)});if(probe.status===401)throw new Error('AUTH_REQUIRED');if(probe.ok&&(probe.headers.get('content-type')||'').includes('application/json'))info=await probe.json();}catch(exc){if(exc instanceof Error&&exc.message==='AUTH_REQUIRED')throw new Error('Open the link that python run.py serve printed to connect to your local workspace.');if(backendEstablished.current)throw new Error('Connection to your local workspace was lost. Restart the server and refresh.');}
      if(!info&&backendEstablished.current)throw new Error('Connection to your local workspace was lost. Restart the server and refresh.');
      if(info?.mode==='live'){
        backendEstablished.current=true;setHealth(info);setMode('live');
        const [listing,providerList]=await Promise.all([jsonRequest<{runs:Run[]}>('/api/runs'),jsonRequest<{providers:Provider[]}>('/api/providers')]);
        setProviders(providerList.providers);
        setRuns(listing.runs);setSelectedRun(current=>listing.runs.some(r=>r.id===current)?current:listing.runs[0]?.id||'');
      }else{
        // Without the local app the workspace prepares requests; runs and their files live in the local app.
        setRuns([]);setSelectedRun('');setMode('offline');
      }
    }catch(exc){setError(exc instanceof Error?exc.message:'The workspace could not be loaded.');}
  },[]);
  useEffect(()=>{void bootstrap()},[bootstrap]);
  const active=useMemo(()=>runs.some(run=>isActive(run.state)),[runs]);
  useEffect(()=>{
    if(mode!=='live'||!active)return;
    const timer=setInterval(()=>{jsonRequest<{runs:Run[]}>('/api/runs').then(data=>{setRuns(data.runs);setError('')}).catch(exc=>setError(exc.message))},3000);
    return ()=>clearInterval(timer);
  },[mode,active]);
  const currentRun=runs.find(run=>run.id===selectedRun);
  const selectedActive=!!currentRun&&isActive(currentRun.state);
  useEffect(()=>{
    if(mode!=='live'||!selectedRun)return;
    let cancelled=false;
    async function update(){try{
      const next=await jsonRequest<RunDetail>(`/api/runs/${encodeURIComponent(selectedRun)}`);
      if(next&&!cancelled){setDetail(next);setDetailError('');setSelectedSeed(seed=>next.instances.some(i=>i.seed===seed)?seed:next.instances[0]?.seed??null);}
    }catch(exc){if(!cancelled)setDetailError(exc instanceof Error?exc.message:'This run could not be loaded.')}}
    void update();
    const timer=mode==='live'&&selectedActive?setInterval(update,3000):null;
    return ()=>{cancelled=true;if(timer)clearInterval(timer)};
  },[mode,selectedRun,selectedActive,refreshTick]);
  useEffect(()=>{
    if(mode!=='live'||selectedSeed==null){setInstance(null);return;}
    let cancelled=false;
    async function update(){try{
      const next=await jsonRequest<Instance>(`/api/runs/${encodeURIComponent(selectedRun)}/instances/${selectedSeed}`);
      if(!cancelled)setInstance(next||null);
    }catch(exc){if(!cancelled){setInstance(null);setError(exc instanceof Error?exc.message:'This instance could not be loaded.')}}}
    void update();return ()=>{cancelled=true};
  },[selectedRun,selectedSeed,mode,refreshTick]);
  async function refresh(){setRefreshing(true);await bootstrap();setRefreshTick(t=>t+1);setRefreshing(false);}
  async function refreshProviders(){const [info,listing]=await Promise.all([jsonRequest<Health>('/api/health'),jsonRequest<{providers:Provider[]}>('/api/providers')]);setHealth(info);setProviders(listing.providers);}
  function chooseRun(run:Run){if(run.id!==selectedRun){setDetail(null);setInstance(null);setSelectedSeed(null);setSelectedRun(run.id);}setTab('files');}
  async function copy(value:string){try{await navigator.clipboard.writeText(value);toast('Copied.')}catch{toast('Copying is not available here. Select the text to copy it.','error')}}
  function downloadUrl(artifact:string,seed:number|null=selectedSeed){return `/api/runs/${encodeURIComponent(selectedRun)}/artifacts/${artifact}${seed==null?'':`?seed=${seed}`}`;}
  async function cancelRun(){if(!health||!currentRun)return;setCancelBusy(true);try{await jsonRequest(`/api/runs/${encodeURIComponent(selectedRun)}/cancel`,{method:'POST',headers:{'X-Factory-Token':health.csrf_token,'Content-Type':'application/json'},body:'{}'});toast('Stopping this run.');await refresh()}catch(exc){toast(exc instanceof Error?exc.message:'The run could not be stopped.','error')}finally{setCancelBusy(false)}}

  const filteredRuns=useMemo(()=>runs.filter(run=>(run.name+' '+run.id).toLowerCase().includes(query.toLowerCase())).sort((a,b)=>(b.created_at||'').localeCompare(a.created_at||'')),[runs,query]);
  const accepted=detail?.summary?.success===true;
  const dimensions=instance?.manifest.dimensions;
  const solver=instance?.manifest.solver_result||instance?.manifest.audit;
  const latestEvent=detail?.events[detail.events.length-1];
  const lastProgress=[...(detail?.events||[])].reverse().find(event=>!['failed','validation_failed'].includes(event.stage)&&stageIndex(event.stage)!=null);
  const finished=!!currentRun&&successful(currentRun.state);
  const phase=finished?stageNames.length-1:accepted?4:stageIndex(lastProgress?.stage||'')??stageIndex(currentRun?.state||'')??0;
  const rows=detail?.instances||[];
  const selectedRow=rows.find(row=>row.seed===selectedSeed);
  const difficulty=instance?.manifest.difficulty;
  const feasibility=instance?.manifest.feasibility??selectedRow?.feasibility;
  function tabKey(event:React.KeyboardEvent,index:number){
    if(!['ArrowRight','ArrowLeft','Home','End'].includes(event.key))return;
    event.preventDefault();
    const next=event.key==='Home'?0:event.key==='End'?detailTabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+detailTabs.length)%detailTabs.length;
    setTab(detailTabs[next]);document.getElementById('cw-tab-'+detailTabs[next])?.focus();
  }
  const demo=mode==='offline';
  function newProblem(){setReuseRun(null);setModal(true);}
  function reuse(){if(currentRun){setReuseRun(currentRun);setModal(true);}}
  const files=[
    {file:'model.mps.gz',label:'MPS model',description:'The model of this instance, ready for your solver.',icon:Database},
    {file:'data.json',label:'Input data',description:'The data this instance is built from.',icon:FileText},
    {file:'generator.py',label:'Generator code',description:'Code that creates more instances with new seeds.',icon:Code2},
    {file:'bundle.zip',label:'Full bundle',description:'This instance with its generator, sources and checks.',icon:ArrowDownToLine},
  ];
  return <div className="site-shell clear-workspace">
    <a className="skip-link" href="#main-content">Skip to content</a>
    <SiteHeader path="/workspace"/>
    <main id="main-content" className="cw-container">
      <div className="cw-toolbar"><nav aria-label="Workspace sections"><button className={view==='create'?'active':''} onClick={()=>navigate('create')} aria-current={view==='create'?'page':undefined}>Create</button><button className={view==='results'?'active':''} onClick={()=>navigate('results')} aria-current={view==='results'?'page':undefined}>Results</button></nav><div className="cw-connection"><span data-testid="workspace-mode"><i className={mode==='live'?'connected':''}/>{mode==='loading'?'Connecting…':mode==='live'?'Local app connected':'No local app connected'}</span><button aria-label="Refresh workspace" className="icon-button" onClick={refresh} disabled={refreshing}><RefreshCw size={17} className={refreshing?'spin':''}/></button></div></div>
      {error&&<div className="cw-alert" role="alert"><p>{error}</p><div><button className="outline-button" onClick={refresh}>Retry</button><a href={sitePath('/docs#quick-start')}>Setup instructions</a></div></div>}
      {demo&&<div className="cw-demo" data-testid="demo-notice"><div><strong>No local app is connected.</strong><span>Prepare a request here or browse the library. Your local app runs the workflow.</span></div><a href={sitePath('/docs#quick-start')}>Set up local app <ArrowRight size={16}/></a></div>}
      {view==='create'&&<>
        <header className="cw-heading"><span className="cw-kicker">WORKFLOW</span><h1>Start a workflow</h1><p>The agent writes and checks an instance generator for the problem you give it.</p><a className="text-button cw-workflow-link" href={sitePath('/workflow#workflow')}>Explore the workflow <ArrowRight size={16}/></a></header>
        <section className="cw-create-card"><div className="cw-create-icon"><Plus size={28}/></div><div><h2>Describe your problem</h2><p>A request can start from a description, a MIPLIB instance name or a paper, for any problem type.</p><button className="primary-button" onClick={newProblem}><Plus size={18}/>{demo?'Create a request':'New problem'}<ArrowRight size={17}/></button><small>Then choose the API provider and the number of instances.</small><small>{demo?'This site prepares the request, and your local app runs it.':'You review the request before the run starts.'}</small></div><ol className="cw-three-steps" aria-label="Workflow inputs and outputs"><li><span>1</span><div><strong>You describe the problem</strong><small>The problem, its sources and the data you need.</small></div></li><li><span>2</span><div><strong>The agent builds and checks</strong><small>Find sources → define the model → write code → review → validate.</small></div></li><li><span>3</span><div><strong>You get the results</strong><small>The generator, MPS instances, data, sources and checks.</small></div></li></ol></section>
        <section className="cw-workflow-connection" aria-label="Workflow setup"><Code2 size={22}/><div><h2>{mode==='live'?'Your API providers':'Set up your local app'}</h2><p>{mode==='live'?(providers.length?String(providers.length)+' saved provider'+(providers.length===1?'':'s')+'.':'Add your model API\'s endpoint, model ID and key.'):'The local app runs the workflow with your model API and compute environment.'}</p></div><a className="text-button" href={sitePath(mode==='live'?'/providers':'/docs#quick-start')}>{mode==='live'?'Manage providers':'Setup instructions'} <ArrowRight size={16}/></a></section>
        <div className="cw-create-footnote"><p>Runs from the workspace build mixed-integer linear programming (MILP) generators. Each run records its sources and assumptions.</p><a className="text-button" href={sitePath('/library')}>Browse the library <ArrowRight size={14}/></a></div>
      </>}
      {view==='results'&&<>
        <header className="cw-heading cw-heading-row"><div><span className="cw-kicker">YOUR RUNS</span><h1>Results</h1><p>Choose a run to download its instances and see its checks.</p></div><button className="primary-button" onClick={newProblem}><Plus size={17}/>{demo?'Create a request':'New problem'}</button></header>
        <div className="cw-results-layout"><aside className="cw-run-list"><label className="cw-search"><Search size={17}/><input aria-label="Search runs" placeholder="Find a run" value={query} onChange={event=>setQuery(event.target.value)}/></label><nav aria-label="Generation runs">{filteredRuns.map(run=><button key={run.id} onClick={()=>chooseRun(run)} className={'cw-run-item '+(selectedRun===run.id?'selected':'')} aria-current={selectedRun===run.id?'true':undefined}><span className="cw-run-kind">{run.mode==='generate'?'More instances':'New problem'}</span><strong>{run.name}</strong><span><Status state={run.state}/><small>{run.seed_count??0} instance{run.seed_count===1?'':'s'}</small></span></button>)}</nav>{!filteredRuns.length&&<p className="cw-list-empty">{runs.length?'No matching runs.':'Your runs will appear here.'}</p>}</aside>
          <section className="cw-result" aria-label="Selected run">
            {!selectedRun?<div className="cw-empty"><Database size={28}/><h3>No runs yet</h3><p>Start a run to see its results here.</p><button className="primary-button" onClick={newProblem}><Plus size={17}/>New problem</button></div>:!detail||detail.run.id!==selectedRun?(detailError?<div className="cw-empty" role="alert"><p>{detailError}</p><button className="outline-button" onClick={()=>{setDetailError('');setRefreshTick(t=>t+1)}}>Try again</button></div>:<div className="cw-empty"><LoaderCircle size={24} className="spin"/><p>Loading this run…</p></div>):<>
              <div className="cw-result-heading"><div><span className="cw-kicker">SELECTED RUN</span><h2>{currentRun?.problem_title||currentRun?.name}</h2><p>{detail.config?.problem?.description||'Generated instances and their validation record.'}</p></div>{currentRun&&<Status state={currentRun.state}/>}</div>
              {<ol className="cw-progress" aria-label="Run progress">{stageNames.map((name,index)=><li key={name} className={index<phase||finished?'done':index===phase?'current':''}><span>{index<phase||finished?<Check size={13}/>:index+1}</span>{name}</li>)}</ol>}
              {selectedActive&&<div className="cw-running" role="status"><LoaderCircle size={19} className="spin"/><div><strong>{readableStage(latestEvent?.stage||currentRun?.state||'start')}</strong><p>Progress updates automatically. Files appear after validation.</p></div>{currentRun?.can_cancel&&<button className="outline-button" onClick={cancelRun} disabled={cancelBusy}>{cancelBusy?'Stopping…':'Stop run'}</button>}</div>}
              {currentRun&&stopped(currentRun.state)&&<div className="cw-alert"><strong>This run stopped.</strong><p>{currentRun.message?.slice(0,220)||'No generator was accepted. Run details shows why.'}</p>{mode==='live'&&currentRun.can_cancel&&<p>Stop run cleans up the compute jobs still running, or retries an earlier stop.</p>}<div>{mode==='live'&&currentRun.can_cancel&&<button className="outline-button" onClick={cancelRun} disabled={cancelBusy}>{cancelBusy?'Stopping…':'Stop run'}</button>}<button className="text-button" onClick={()=>setTab('details')}>View run details <ArrowRight size={15}/></button></div></div>}
              <div className="cw-detail-tabs" role="tablist" aria-label="Run result sections">{detailTabs.map((value,index)=><button role="tab" id={'cw-tab-'+value} aria-controls={'cw-panel-'+value} aria-selected={tab===value} tabIndex={tab===value?0:-1} onKeyDown={event=>tabKey(event,index)} key={value} className={tab===value?'active':''} onClick={()=>setTab(value)}>{value==='files'?'Files':value==='checks'?'Checks':'Run details'}</button>)}</div>
              {tab==='files'&&<div className="cw-files" role="tabpanel" id="cw-panel-files" aria-labelledby="cw-tab-files">
                {!detail.instances.length?<div className="cw-empty"><Database size={28}/><h3>No instance files yet</h3><p>{selectedActive?'The workflow is still running.':'See Run details for its status.'}</p></div>:<>
                  <div className="cw-output-heading"><div><h3>{accepted?'Your instances are ready':'Instances'}</h3><p>Choose an instance and download its files.</p></div><label>Instance<select aria-label="Selected instance" value={selectedSeed??''} onChange={event=>setSelectedSeed(Number(event.target.value))}>{detail.instances.map(row=><option key={row.seed} value={row.seed}>{seedLabel(row)}</option>)}</select></label></div>
                  <div className="cw-metrics" data-testid="instance-metrics" role="region" aria-label="Selected instance metrics"><div><span>Variables</span><strong>{number(dimensions?.variables)}</strong></div><div><span>Constraints</span><strong>{number(dimensions?.constraints)}</strong></div><div><span>Solve time</span><strong>{difficulty?.solve_seconds!=null?number(difficulty.solve_seconds,1)+' s':'Not recorded'}</strong><small>{solverLabel(solver?.solver_status)}</small></div><div><span>Feasibility</span><strong className={feasibility?.certified?'cw-certified':''}>{feasibility?.certified&&<ShieldCheck size={18}/>}{feasibilityLabel(feasibility)}</strong><small className={feasibility?.witness_invalid?'cw-warning-text':''}>{basisLabel(feasibility)}</small></div></div>
                  {typeof detail.summary?.acceptance_note==='string'&&<div className="cw-hint" role="note"><strong>Accepted with a note</strong><p>{detail.summary.acceptance_note}</p></div>}
                  {mode==='live'&&detail.published&&<Published run={selectedRun} published={detail.published} publishing={currentRun?.state==='publishing'}/>}
                  <div className="cw-downloads">{files.filter(file=>file.file!=='generator.py'&&file.file!=='bundle.zip'||accepted).map(({file,label,description,icon:Icon})=><a key={file} href={downloadUrl(file)} download><Icon size={21}/><div><strong>{label}</strong><p>{description}</p></div><ArrowDownToLine size={18}/></a>)}</div>
                  {currentRun?.can_reuse_generator&&<div className="cw-reuse"><div><strong>More instances like these</strong><p>This generator makes instances for new seeds without AI calls.</p></div><button className="outline-button" onClick={reuse}>Generate more instances <ArrowRight size={15}/></button></div>}
                  {instance&&<details className="cw-disclosure"><summary>Preview input data</summary><pre>{JSON.stringify(instance.data,null,2).slice(0,12000)}</pre><a className="text-button" href={downloadUrl('data.json')} download>Download all data <ArrowDownToLine size={15}/></a></details>}
                </>}
              </div>}
              {tab==='checks'&&<div role="tabpanel" id="cw-panel-checks" aria-labelledby="cw-tab-checks"><GenericValidation detail={detail} instance={instance} downloadUrl={downloadUrl}/></div>}
              {tab==='details'&&<div className="cw-details" role="tabpanel" id="cw-panel-details" aria-labelledby="cw-tab-details"><h3>Events</h3>{!detail.events.length?<p>No events yet.</p>:<ol className="cw-events">{detail.events.map((event,index)=><li key={event.event_id?String(event.event_id):String(index)}><span>{stopped(event.stage)||event.stage==='validation_failed'?<Square size={12}/>:<Check size={14}/>}</span><div><strong>{readableStage(event.stage)}</strong><small>{event.time_utc?new Date(event.time_utc).toLocaleString():''}</small>{event.error&&<details><summary>Error</summary><pre>{String(event.error)}</pre></details>}</div></li>)}</ol>}
                <details className="cw-disclosure"><summary>Problem, sources and model details</summary><GenericResult detail={detail} instance={instance} downloadUrl={downloadUrl} sourcesOnly/></details>
                <details className="cw-disclosure"><summary>Technical record</summary><p>Run ID: <code>{selectedRun}</code></p><pre>{JSON.stringify({config:detail.config,summary:detail.summary,events:detail.events},recordValue,2).slice(0,25000)}</pre></details>
              </div>}
            </>}
          </section>
        </div>
      </>}
    </main>
    <SiteFooter/>
    {modal&&<RunBuilder onRefreshProviders={refreshProviders} health={health} providers={providers} mode={mode} reuseRun={reuseRun} onClose={()=>{setModal(false);setReuseRun(null)}} onNotice={toast} onCreated={run=>{setModal(false);setReuseRun(null);setRuns(previous=>[run,...previous.filter(item=>item.id!==run.id)]);chooseRun(run);navigate('results');toast('Run started. Follow its progress here.')}}/>}
    {notice&&<div className={'toast '+(notice.tone==='error'?'toast-error':'')} role="status"><span>{notice.message}</span><button aria-label="Dismiss notification" onClick={()=>setNotice(null)}><X size={15}/></button></div>}
  </div>;
}
