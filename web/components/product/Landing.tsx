import {useEffect,useRef,useState} from 'react';
import {motion,MotionConfig,useInView} from 'motion/react';
import type {CSSProperties,KeyboardEvent} from 'react';
import {ArrowRight,Braces,Check,CheckCheck,ChevronDown,Download,FileCode2,FileText,FolderArchive,GitBranch,RotateCcw,Search} from 'lucide-react';
import {sitePath} from '../../lib/site-path';
import {CONTRIBUTE_PROMPT} from '../../lib/contribute';
import {CodeBlock} from './SiteChrome';
import {useAppearance} from '../../lib/appearance';
import EntryArtifact,{CodeView} from './EntryArtifact';
import VerificationLoop from './VerificationLoop';
import type {CodeLine} from './EntryArtifact';
import './Landing.css';

type Preview=
  |{kind:'code';file:string;language:'py'|'json'|'text';numbered?:boolean;lines:CodeLine[];note?:string}
  |{kind:'checks';file:string;checks:[string,string][];settings:string}
  |{kind:'tree';file:string;files:[string,string][];source?:{label:string;download:string}};

const json=(text:string):CodeLine=>({text});

// Previews are abbreviated excerpts of the workflow's run on air05, the run that wrote the library's air05 entry; the
// tree lists the files of that entry's folder.
const stages:{title:string;summary:string;icon:typeof Search;input:string;actions:string[];outputs:string[];noteTitle:string;note:string;preview:Preview}[]=[
  {
    title:'Find sources',summary:'Finds the paper or other document that defines the problem and states the problem from it.',icon:Search,
    input:'A description of the problem, the name of a MIPLIB instance, or links to its sources.',
    actions:['Searches for the paper or benchmark library that defines the problem and describes its test instances, then reads that source.','States the problem from that source, with each data item, decision, constraint and objective backed by a word-for-word quote. The statement also records any rules the source gives for generating data.'],
    outputs:['source_registry.json','problem_definition.json'],
    noteTitle:'When no source is found',note:'The workflow searches again for the documents that its first reading refers to, including later papers that restate the problem. A MIPLIB instance page is used only for size and structure.',
    preview:{kind:'code',file:'problem_definition.json',language:'json',lines:[
      json('{'),json('  "source": "https://arxiv.org/pdf/2010.00134v1",'),json('  "relation": "problem_class",'),
      json('  "problem": "Select a minimum-cost set of feasible crew pairings …",'),json('  "requirements": ['),
      json('    { "statement": "For each scheduled flight leg, … operates the leg …",'),
      json('      "quote": "… ensure that each leg is covered exactly once" }'),json('  ],'),
      json('  "objective": { "sense": "minimize",'),json('    "quote": "The objective function ( 1) minimizes the total pairing costs." },'),
      json('  …'),json('}'),
    ]},
  },
  {
    title:'Formulate the model',summary:'Writes the model and a recipe for its data.',icon:Braces,
    input:'The problem definition, your data requirements and the source text.',
    actions:['Specifies the variables, the objective, the constraints and the format of the input data.','Writes the data recipe step by step and marks the basis of each step, which is a parameter, a rule from a source, a fit to the original instance or an assumption.'],
    outputs:['specification.json'],
    noteTitle:'When data are missing',note:'If synthetic data are allowed, the recipe generates them. If an essential detail is still missing, the run stops and records what it needs.',
    preview:{kind:'code',file:'specification.json',language:'json',lines:[
      json('{'),json('  "variables": [{ "name": "x", "indices": ["p"], "type": "binary" }],'),
      json('  "constraints": [{ "name": "cover", "indices": ["f"],'),json('    "expression": "sum_{p that operate flight f} x[p] = 1" }],'),
      json('  "objective": { "sense": "minimize", "expression": "sum_p pairing_costs[p] * x[p]" },'),
      json('  "data_recipe": ['),json('    "1. Allocate seven aircraft per fleet group, … [parameter: fleet_groups]",'),
      json('    "2. Use the instance airport manifest … [source: …arxiv.org/pdf/2010.00134v1]",'),
      json('    "3. Divide 28 days into 84 chronological hub banks, … [assumed: …]",'),
      json('    "8. … at 490 divided by the median retained credit … [fitted: …]"'),json('  ],'),json('  …'),json('}'),
    ]},
  },
  {
    title:'Write the generator',summary:'Writes a reusable generator for the problem.',icon:FileCode2,
    input:'The specification, the data recipe and the source text.',
    actions:['generate_data(seed, profile) draws reproducible data with a known feasible solution built in.','build_model(data) builds the optimization model from the data.'],
    outputs:['generator.py'],
    noteTitle:'One generator per problem',note:'Each new seed gives new data from the same recipe. A different formulation requires a new run.',
    preview:{kind:'code',file:'generator.py',language:'py',numbered:true,lines:[
      {n:184,text:'def generate_data(seed: int, profile: dict) -> dict:'},{n:185,text:'    rng = random.Random(seed)'},{kind:'gap',text:''},
      {n:191,text:'    flights, turns, banks, anchors = _timetable(rng, fleet_groups, bases, airports[-1], nominal)'},{kind:'gap',text:''},
      {n:197,text:'    _add_rosters(rng, pool, flights, turns, len(bases))'},{kind:'gap',text:''},
      {n:199,text:'    _alternatives(rng, pool, flights, banks, anchors, quota, day_limit)'},{kind:'gap',text:''},
      {n:234,text:"        'feasibility_witness': witness"},{kind:'gap',text:''},
      {n:238,text:'def build_model(data: dict) -> Model:'},{kind:'gap',text:''},
      {n:249,text:"            model.addCons(quicksum(terms) == 1, name=f'cover_{f}')"},
    ]},
  },
  {
    title:'Review and repair',summary:'Checks the generator and repairs what fails.',icon:GitBranch,
    input:'The generator, the specification, the problem statement and excerpts from the sources.',
    actions:['Static checks catch syntax errors, disallowed operations and common run-time errors. Reviewers then compare the code with the problem, its sources and the specification, and reject it only for a specific fault.','Two independently written models check the formulation numerically, and a separate checker tests the solutions and the input data. A failing generator is repaired from specific feedback, up to a retry limit.'],
    outputs:['review.json','Revised generator.py'],
    noteTitle:'Every repair is checked again',note:'When the data cause a failure, the reviewed model is kept. The repair changes only generate_data or the data recipe, and the new data code is reviewed before the next compute job.',
    preview:{kind:'code',file:'specification.json',language:'text',note:'Attempt 1: the repair changed the data recipe and kept the reviewed model.',lines:[
      {text:'Attempt 0, TrivialInstances:'},{text:'  optimal at the root in 0.9 s, LP gap 0.00%'},{text:'data_recipe, step 4:'},
      {kind:'del',text:"  Include one randomly chosen aircraft's combined"},{kind:'del',text:'  two-turn duty as a less expensive replacement'},
      {kind:'del',text:'  for two witness pairings.'},{text:'data_recipe, step 5:'},
      {kind:'add',text:"  For each fleet group's four-bank block, construct"},{kind:'add',text:'  two exchange rosters. …'},
    ]},
  },
  {
    title:'Generate and validate',summary:'Generates instances and checks them numerically.',icon:CheckCheck,
    input:'The reviewed generator, its parameters, the seeds and a time limit.',
    actions:['Generates the data, builds the models, writes them to model files (MPS for a MILP) and solves them.','Checks that data and models are reproducible and that different seeds give different instances. It also checks that every model file reads back unchanged and that every solution satisfies every constraint, bound and integrality condition and matches its objective.'],
    outputs:['model.mps.gz + data.json','summary.json'],
    noteTitle:'What passing means',note:'Every instance is reproducible and reads back unchanged from its model file. Its feasibility is proved by the built-in solution or by a checked solver solution.',
    preview:{kind:'checks',file:'summary.json',checks:[
      ['structural_validation','passed'],['reproducible_data','true'],['mps_roundtrip','passed'],['feasibility','all_certified'],['usefulness','passed'],
    ],settings:'60 s limit · 2 seeds'},
  },
  {
    title:'Publish and reuse',summary:'Adds the generator to the library, where it generates instances for any seed and size.',icon:FolderArchive,
    input:'The accepted generator, its sources and, if there is one, the original instance.',
    actions:['Records where each data value comes from (a rule from a source, a fit to the original instance, or an assumption) and checks it against the code.','Picks default sizes that the solver does not solve quickly, builds the models along a size scale with their sparsity patterns, and fits formulas for their sizes.','Typesets the formulation, cites the paper that states the model, and writes the problem page and the download folder.'],
    outputs:['entry.json','<family>.zip'],
    noteTitle:'The problem page',note:'The page shows the formulation, the data rules, the default sizes and the size scale. In the downloaded folder, python generate.py makes instances for any seeds and scale without AI calls.',
    preview:{kind:'tree',file:'air05.zip',source:{label:'the air05 library entry',download:'/library/milp/air05/air05.zip'},files:[
      ['generate.py','11.2 kB'],['generator.py','12.0 kB'],['parameter_schema.json','0.7 kB'],['metadata.json','18.4 kB'],
      ['formulation.json','7.6 kB'],['scale.json','78.8 kB'],['README.md','3.8 kB'],
    ]},
  },
];

function StagePreview({preview}:{preview:Preview}){
  const Icon=preview.kind==='tree'?FolderArchive:preview.kind==='checks'?CheckCheck:preview.file.endsWith('.py')?FileCode2:FileText;
  const source=preview.kind==='tree'?preview.source:undefined;
  return <figure className="lp-preview" aria-label={`Example ${preview.file} from ${source?.label||'the air05 run'}`}>
    <figcaption className="lp-preview-bar">
      <span><Icon size={14} aria-hidden="true"/>{preview.file}</span>
      {source?<a href={sitePath(source.download)} download className="lp-preview-download"><Download size={13} aria-hidden="true"/>Download</a>:<span className="lp-preview-tag">air05 run</span>}
    </figcaption>
    {preview.kind==='code'&&<><CodeView lines={preview.lines} language={preview.language} numbered={preview.numbered}/>{preview.note&&<p className="lp-preview-note">{preview.note}</p>}</>}
    {preview.kind==='checks'&&<div className="lp-checks">
      <ul>{preview.checks.map(([key,value])=><li key={key}><Check size={14} aria-hidden="true"/><code>{key}</code><span>{value}</span></li>)}</ul>
      <p><span aria-hidden="true"/>{preview.settings}</p>
    </div>}
    {preview.kind==='tree'&&<ul className="lp-tree">{preview.files.map(([name,size],index)=><li key={name}><span className="lp-tree-branch" aria-hidden="true">{index===preview.files.length-1?'└─':'├─'}</span><code>{name}</code><span>{size}</span></li>)}</ul>}
  </figure>;
}

export default function Landing(){
  const [selected,setSelected]=useState(0);
  const [visible,setVisible]=useState(()=>document.visibilityState!=='hidden');
  const {motionEnabled}=useAppearance();
  const pipeline=useRef<HTMLDivElement>(null);
  const pipelineInView=useInView(pipeline,{amount:.2});
  const tabs=useRef<(HTMLButtonElement|null)[]>([]);
  const stage=stages[selected];
  const Icon=stage.icon;
  const active=motionEnabled&&pipelineInView&&visible;
  useEffect(()=>{const update=()=>setVisible(document.visibilityState!=='hidden');document.addEventListener('visibilitychange',update);return()=>document.removeEventListener('visibilitychange',update)},[]);
  /** Selects a stage. On a phone the stage panel sits below the six stages, so the stages and the panel come into
   * view together. */
  function choose(index:number){
    setSelected(index);
    if(window.matchMedia('(max-width:620px)').matches){
      requestAnimationFrame(()=>pipeline.current?.scrollIntoView({block:'start',behavior:motionEnabled?'smooth':'auto'}));
    }
  }
  function move(event:KeyboardEvent<HTMLButtonElement>,index:number){
    let next=index;
    if(event.key==='ArrowDown'||event.key==='ArrowRight')next=(index+1)%stages.length;
    else if(event.key==='ArrowUp'||event.key==='ArrowLeft')next=(index+stages.length-1)%stages.length;
    else if(event.key==='Home')next=0;
    else if(event.key==='End')next=stages.length-1;
    else return;
    event.preventDefault();choose(next);tabs.current[next]?.focus();
  }
  return <MotionConfig reducedMotion={motionEnabled?'never':'always'} transition={motionEnabled?{type:'spring',stiffness:320,damping:32}:{duration:0}}><div className="landing">
    <section className="lp-hero">
      <div className="lp-hero-inner site-container">
        <div className="lp-hero-copy">
          <h1>Customize</h1>
          <p>The AI workflow that wrote every generator in the library can write one for your problem. Given a description
            of the problem or the paper that defines it, the workflow produces a validated generator that makes new
            instances of any size.</p>
          <p>A coding agent such as Claude Code or Codex can run the workflow for you and submit the new problem to the
            library. Give it the following instruction, with the description of the problem and its paper:</p>
          <CodeBlock label="INSTRUCTION FOR YOUR AGENT" code={CONTRIBUTE_PROMPT}/>
          <p>To run the workflow yourself, follow the <a href={sitePath('/docs#quick-start')}>Quick Start</a>.</p>
        </div>
        <EntryArtifact/>
      </div>
    </section>

    <section id="workflow" className="lp-workflow site-container" aria-labelledby="workflow-title">
      <div className="lp-section-heading">
        <h2 id="workflow-title">Workflow</h2>
        <p>The workflow goes through six stages, from a problem to its instances.
          The <a href={sitePath('/docs')}>documentation</a> explains how to run it.</p>
      </div>

      <div ref={pipeline} className="lp-pipeline" data-testid="workflow-visual" data-active={active?'true':'false'} style={{'--progress':selected/(stages.length-1)} as CSSProperties}>
        <div className="lp-track" aria-hidden="true"><span className="lp-track-fill"/><span className="lp-beam"/></div>
        <div className="lp-reuse" aria-hidden="true"><span><RotateCcw size={12}/>Reuse with new seeds</span></div>
        <div id="workflow-explorer" className="lp-steps" role="tablist" aria-label="Workflow stages" aria-orientation="horizontal">
          {stages.map((item,index)=>{const StepIcon=item.icon;return <button key={item.title} id={`workflow-stage-${index+1}`} ref={element=>{tabs.current[index]=element}} type="button" role="tab" aria-label={`${index+1} ${item.title}`} aria-selected={selected===index} aria-controls="workflow-stage-panel" tabIndex={selected===index?0:-1} onClick={()=>choose(index)} onKeyDown={event=>move(event,index)} className={`lp-step${selected===index?' selected':''}${index<selected?' done':''}`}>
            <span className="lp-step-node">{selected===index&&<motion.span className="lp-step-ring" layoutId={motionEnabled?'lp-step-ring':undefined}/>}<StepIcon size={18} aria-hidden="true"/></span>
            <span className="lp-step-copy"><span className="lp-step-number">{String(index+1).padStart(2,'0')}</span><span className="lp-step-title">{item.title}</span></span>
          </button>})}
        </div>
      </div>

      <div id="workflow-stage-panel" className="lp-panel" role="tabpanel" aria-labelledby={`workflow-stage-${selected+1}`} tabIndex={0}>
        <motion.div key={selected} className="lp-panel-inner" initial={motionEnabled?{opacity:0,y:8}:false} animate={{opacity:1,y:0}} transition={{duration:motionEnabled?.28:0,ease:[.16,1,.3,1]}}>
          <div className="lp-panel-copy">
            <div className="lp-panel-heading"><span className="lp-panel-icon"><Icon size={20}/></span><span className="lp-panel-count">Stage {selected+1} of {stages.length}</span></div>
            <h3>{stage.title}</h3>
            <p className="lp-panel-summary">{stage.summary}</p>
            <div className="lp-outputs"><h4>Output</h4><div>{stage.outputs.map(output=><span key={output}><FileText size={14} aria-hidden="true"/><code>{output}</code></span>)}</div></div>
            <details className="lp-details">
              <summary>Details<ChevronDown size={16} aria-hidden="true"/></summary>
              <div className="lp-detail-row"><h4>Input</h4><p>{stage.input}</p></div>
              <div className="lp-detail-row"><h4>What happens</h4><ol>{stage.actions.map(action=><li key={action}>{action}</li>)}</ol></div>
              <div className="lp-detail-note"><strong>{stage.noteTitle}</strong><p>{stage.note}</p></div>
            </details>
          </div>
          <StagePreview preview={stage.preview}/>
        </motion.div>
      </div>
    </section>

    <VerificationLoop/>
  </div></MotionConfig>;
}
