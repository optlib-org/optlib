import {useEffect,useMemo,useRef,useState} from 'react';
import {useInView} from 'motion/react';
import {Check,CircleAlert,Pause,Play,RotateCcw,Wrench} from 'lucide-react';
import {useAppearance} from '../../lib/appearance';
import './VerificationLoop.css';

type NodeId='spec'|'write'|'review'|'validate'|'accept'|'repair';
type EdgeId='specWrite'|'writeReview'|'reviewValidate'|'validateAccept'|'reviewRepair'|'validateRepair'|'repairWrite';
type Status='pass'|'fail'|'info';
type Step={node:NodeId;via?:EdgeId;status:Status;title:string;detail:string;event:string;at:string};
type Scenario={id:string;label:string;task:string;problem:string;minutes:string;attempts:string;steps:Step[]};

// Node centers and edge paths for a wide (desktop) and a stacked (phone) diagram.
const layouts={
  wide:{
    viewBox:'0 0 860 340',width:140,height:60,
    nodes:{spec:[80,100],write:[252,100],review:[424,100],validate:[596,100],accept:[768,100],repair:[252,272]} as Record<NodeId,[number,number]>,
    edges:{
      specWrite:'M150 100 L182 100',writeReview:'M322 100 L354 100',reviewValidate:'M494 100 L526 100',
      validateAccept:'M666 100 L698 100',
      reviewRepair:'M424 130 C 424 210 405 272 332 272',validateRepair:'M596 130 C 596 228 530 272 332 272',
      repairWrite:'M252 242 L252 130',
    } as Record<EdgeId,string>,
  },
  tall:{
    viewBox:'0 0 360 470',width:172,height:52,
    nodes:{spec:[205,40],write:[205,138],review:[205,236],validate:[205,334],accept:[205,432],repair:[58,286]} as Record<NodeId,[number,number]>,
    edges:{
      specWrite:'M205 66 L205 112',writeReview:'M205 164 L205 210',reviewValidate:'M205 262 L205 308',
      validateAccept:'M205 360 L205 406',
      reviewRepair:'M119 236 C 82 236 58 244 58 260',validateRepair:'M119 334 C 82 334 66 328 66 312',
      repairWrite:'M58 260 C 58 196 80 138 119 138',
    } as Record<EdgeId,string>,
  },
};

const nodeText:Record<NodeId,[string,string]>={
  spec:['Specify','sources → model'],write:['Write','generator.py'],review:['Review','reviews + models'],
  validate:['Validate','compute job'],accept:['Accept','then publish'],
  repair:['Repair','feedback'],
};
const failEdges=new Set<EdgeId>(['reviewRepair','validateRepair']);

// Each scenario replays the recorded events of one benchmark run.
const scenarios:Scenario[]=[
  {id:'trivial',label:'Instances too easy',task:'air05',problem:'Airline crew pairing',minutes:'22.4',attempts:'second attempt',steps:[
    {node:'spec',status:'info',title:'Specification from the paper',detail:'Set partitioning over a pool of legal crew pairings, with a data recipe that builds a timetable of hub banks.',event:'agent_specification',at:'4.0'},
    {node:'write',via:'specWrite',status:'info',title:'Generator written',detail:'generate_data plants the aircraft turns as a feasible solution, and build_model adds one cover row per flight.',event:'agent_implementation',at:'11.5'},
    {node:'review',via:'writeReview',status:'pass',title:'The reviews approve',detail:'The code, fidelity and data-recipe reviews find no violation. Two independent models are written in the meantime.',event:'agent_review',at:'13.0'},
    {node:'validate',via:'reviewValidate',status:'fail',title:'Instances too easy',detail:'The solver solves both seeds at the root in under 1 s because the LP relaxation is integral.',event:'validation_failed',at:'16.0'},
    {node:'repair',via:'validateRepair',status:'info',title:'Data-only repair',detail:'The reviewed model stays. Using the solver’s measurements, the repair amends the data recipe. The planted turns no longer have a cheaper replacement, and crews exchange aircraft at the hub.',event:'data_recipe_amended',at:'19.9'},
    {node:'write',via:'repairWrite',status:'info',title:'Revised generate_data',detail:'build_model is unchanged.',event:'static_validation',at:'19.9'},
    {node:'review',via:'writeReview',status:'pass',title:'The model’s approval stands',detail:'The data-recipe review approves the new data code.',event:'review_reused',at:'19.9'},
    {node:'validate',via:'reviewValidate',status:'pass',title:'Every check passes',detail:'Two seeds near the size of air05 are reproducible, their MPS round trip is exact and the witness is valid. The solver leaves a 26–37% gap after 60 s.',event:'compute_validation',at:'19.9'},
    {node:'accept',via:'validateAccept',status:'pass',title:'Accepted',detail:'Accepted on the second attempt. Publishing follows.',event:'complete',at:'22.4'},
  ]},
  {id:'review',label:'Review finds a bug',task:'eil33-2',problem:'Vehicle routing (set partitioning)',minutes:'6.6',attempts:'second attempt',steps:[
    {node:'write',status:'info',title:'Generator written',detail:'Routes are sampled as columns of a set-partitioning model.',event:'agent_implementation',at:'1.0'},
    {node:'review',via:'writeReview',status:'fail',title:'The code review rejects it',detail:'It points to the lines: “The generator overrides the requested n_routes when n_routes < n_customers.”',event:'validation_failed',at:'1.9'},
    {node:'repair',via:'reviewRepair',status:'info',title:'Repair with the review’s issues',detail:'The author gets the quoted lines and fixes the parameter handling.',event:'agent_repair',at:'1.9'},
    {node:'write',via:'repairWrite',status:'info',title:'Revised generator',detail:'The revision goes through every check again.',event:'static_validation',at:'2.6'},
    {node:'review',via:'writeReview',status:'pass',title:'The reviews approve',detail:'Independent models are rewritten for the new data recipe.',event:'agent_review',at:'2.6'},
    {node:'validate',via:'reviewValidate',status:'pass',title:'Every check passes',detail:'The instances are reproducible, the MPS round trip is exact and the witness is valid.',event:'compute_validation',at:'3.0'},
    {node:'accept',via:'validateAccept',status:'pass',title:'Accepted',detail:'Accepted on the second attempt.',event:'complete',at:'6.6'},
  ]},
  {id:'witness',label:'Witness fails',task:'rmatr100-p10',problem:'p-median',minutes:'7.3',attempts:'second attempt',steps:[
    {node:'review',status:'pass',title:'The reviews approve',detail:'The model matches the specification.',event:'agent_review',at:'0.9'},
    {node:'validate',via:'reviewValidate',status:'fail',title:'Planted witness violates the model',detail:'The solver still finds checked solutions, so the instances are feasible and the construction is wrong. The solver’s values on the violated rows go to the repair.',event:'witness_invalid',at:'4.2'},
    {node:'repair',via:'validateRepair',status:'info',title:'Witness first',detail:'The repair fixes the construction. This candidate is kept as a fallback, certified by the solver.',event:'agent_repair',at:'4.2'},
    {node:'write',via:'repairWrite',status:'info',title:'Revised construction',detail:'The model is unchanged, and the planted solution now satisfies every row.',event:'static_validation',at:'4.3'},
    {node:'review',via:'writeReview',status:'pass',title:'The reviews approve',detail:'',event:'agent_review',at:'4.3'},
    {node:'validate',via:'reviewValidate',status:'pass',title:'Witness valid, every check passes',detail:'Feasibility is certified by the witness and by checked solver solutions.',event:'compute_validation',at:'4.6'},
    {node:'accept',via:'validateAccept',status:'pass',title:'Accepted',detail:'Accepted on the second attempt.',event:'complete',at:'7.3'},
  ]},
];

const statusIcon={pass:Check,fail:CircleAlert,info:Wrench};
const STEP_MS=1900;

function useNarrow(){
  const query='(max-width: 720px)';
  const [narrow,setNarrow]=useState(()=>typeof window!=='undefined'&&window.matchMedia(query).matches);
  useEffect(()=>{const list=window.matchMedia(query);const update=()=>setNarrow(list.matches);list.addEventListener('change',update);return()=>list.removeEventListener('change',update)},[]);
  return narrow;
}

export default function VerificationLoop(){
  const {motionEnabled}=useAppearance();
  const narrow=useNarrow();
  const layout=narrow?layouts.tall:layouts.wide;
  const [scenarioIndex,setScenarioIndex]=useState(0);
  const scenario=scenarios[scenarioIndex];
  const last=scenario.steps.length-1;
  const [index,setIndex]=useState(motionEnabled?0:last);
  const [playing,setPlaying]=useState(motionEnabled);
  const figure=useRef<HTMLDivElement>(null);
  const inView=useInView(figure,{amount:.25});
  const paths=useRef<Partial<Record<EdgeId,SVGPathElement|null>>>({});
  const [token,setToken]=useState<[number,number]>(layout.nodes[scenario.steps[0].node]);
  const step=scenario.steps[index];

  useEffect(()=>{if(!motionEnabled){setPlaying(false);setIndex(last)}},[motionEnabled,last]);

  // Advance through the replay while it is visible; pause otherwise.
  useEffect(()=>{
    if(!playing||!inView||!motionEnabled)return;
    if(index>=last){setPlaying(false);return}
    const timer=window.setTimeout(()=>setIndex(value=>Math.min(value+1,last)),STEP_MS);
    return()=>window.clearTimeout(timer);
  },[playing,inView,motionEnabled,index,last]);

  // Move the token along the edge this step took; it rests where that edge enters the node.
  useEffect(()=>{
    const [cx,cy]=layout.nodes[step.node];
    const path=step.via?paths.current[step.via]:null;
    const width=step.node==='repair'?(narrow?92:160):layout.width;
    if(!path){setToken(narrow?[cx,cy-layout.height/2]:[cx-width/2,cy]);return}
    const length=path.getTotalLength();
    const end=path.getPointAtLength(length);
    if(!motionEnabled){setToken([end.x,end.y]);return}
    const start=performance.now();
    const duration=750;
    let frame=0;
    const tick=(now:number)=>{
      const t=Math.min(1,(now-start)/duration);
      const eased=1-Math.pow(1-t,3);
      const point=path.getPointAtLength(eased*length);
      setToken([point.x,point.y]);
      if(t<1)frame=requestAnimationFrame(tick);
    };
    frame=requestAnimationFrame(tick);
    return()=>cancelAnimationFrame(frame);
  },[scenarioIndex,index,narrow,motionEnabled]);// eslint-disable-line react-hooks/exhaustive-deps

  const visited=useMemo(()=>{
    const nodes=new Set<NodeId>(),edges=new Set<EdgeId>(),failed=new Set<NodeId>();
    scenario.steps.slice(0,index+1).forEach(item=>{nodes.add(item.node);if(item.via)edges.add(item.via);if(item.status==='fail')failed.add(item.node)});
    return {nodes,edges,failed};
  },[scenario,index]);

  function choose(next:number){setScenarioIndex(next);setIndex(motionEnabled?0:scenarios[next].steps.length-1);setPlaying(motionEnabled)}
  function replay(){setIndex(0);setPlaying(true)}

  const [w,h]=[layout.width,layout.height];
  return <section id="verification" className="vl site-container" aria-labelledby="vl-title">
    <div className="lp-section-heading vl-heading">
      <div><h2 id="vl-title">Verification</h2>
        <p className="vl-lede">A generator is accepted only after it passes every test. Each failure leads to a targeted repair, and the last passing version is kept as a fallback. The replays below follow recorded runs.</p></div>
    </div>

    <div className="vl-card">
      <div className="vl-toolbar">
        <div className="vl-scenarios" role="group" aria-label="Replay a run">
          {scenarios.map((item,position)=><button key={item.id} type="button" className="vl-chip" aria-pressed={position===scenarioIndex} onClick={()=>choose(position)}>{item.label}</button>)}
        </div>
        {motionEnabled&&<button type="button" className="vl-control" onClick={()=>index>=last?replay():setPlaying(value=>!value)} aria-label={index>=last?'Replay':playing?'Pause':'Play'}>
          {index>=last?<RotateCcw size={15}/>:playing?<Pause size={15}/>:<Play size={15}/>}<span>{index>=last?'Replay':playing?'Pause':'Play'}</span>
        </button>}
      </div>

      <div ref={figure} className="vl-figure" data-testid="verification-diagram" data-playing={playing&&inView&&motionEnabled?'true':'false'}>
        <svg viewBox={layout.viewBox} role="img" aria-label={`Verification loop: ${scenario.label}, ${scenario.task}. Current step: ${step.title}`}>
          <defs>
            <marker id="vl-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L8 4 L0 8 z" className="vl-arrowhead"/></marker>
            <filter id="vl-glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="5"/></filter>
          </defs>
          {(Object.entries(layout.edges) as [EdgeId,string][]).map(([id,d])=><path key={id} ref={element=>{paths.current[id]=element}} d={d}
            className={`vl-edge${failEdges.has(id)?' vl-edge-fail':''}${id==='repairWrite'?' vl-edge-back':''}${visited.edges.has(id)?' traversed':''}`}
            markerEnd="url(#vl-arrow)"/>)}
          {(Object.entries(layout.nodes) as [NodeId,[number,number]][]).map(([id,[x,y]])=>{
            const state=id===step.node?(step.status==='fail'?'current failed':'current'):visited.nodes.has(id)?(visited.failed.has(id)?'visited had-failure':'visited'):'';
            const [title,subtitle]=nodeText[id];
            const width=id==='repair'&&narrow?92:id==='repair'?160:w;
            return <g key={id} className={`vl-node vl-node-${id} ${state}`} transform={`translate(${x-width/2} ${y-h/2})`}>
              <rect width={width} height={h} rx={narrow?12:14}/>
              <text x={width/2} y={h/2-(narrow&&id==='repair'?0:5)} textAnchor="middle" className="vl-node-title">{title}</text>
              {!(narrow&&id==='repair')&&<text x={width/2} y={h/2+13} textAnchor="middle" className="vl-node-subtitle">{subtitle}</text>}
            </g>;
          })}
          <g className="vl-token" transform={`translate(${token[0]} ${token[1]})`} aria-hidden="true">
            <circle r="13" className="vl-token-glow" filter="url(#vl-glow)"/>
            <circle r="6.5" className={`vl-token-core ${step.status}`}/>
          </g>
        </svg>
      </div>

      <div className="vl-body">
        <ol className="vl-steps" aria-label={`Recorded steps of ${scenario.task}`}>
          {scenario.steps.map((item,position)=>{const Icon=statusIcon[item.status];return <li key={position} className={`vl-step ${item.status}${position===index?' current':''}${position>index?' upcoming':''}`} aria-current={position===index?'step':undefined}>
            <button type="button" onClick={()=>{setIndex(position);setPlaying(false)}}>
              <span className="vl-step-icon"><Icon size={14} aria-hidden="true"/></span>
              <span className="vl-step-copy"><span className="vl-step-title">{item.title}</span>{item.detail&&<span className="vl-step-detail">{item.detail}</span>}</span>
              <span className="vl-step-meta"><code>{item.event}</code><span>+{item.at} min</span></span>
            </button>
          </li>})}
        </ol>
        <aside className="vl-outcome" aria-label="Run outcome">
          <span className="vl-outcome-kicker">Recorded run</span>
          <strong className="vl-outcome-task">{scenario.task}</strong>
          <span className="vl-outcome-problem">{scenario.problem}</span>
          <dl>
            <div><dt>Wall time</dt><dd>{scenario.minutes} min</dd></div>
            <div><dt>Accepted</dt><dd>{scenario.attempts}</dd></div>
          </dl>
        </aside>
      </div>
    </div>

  </section>;
}
