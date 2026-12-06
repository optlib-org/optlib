import type {LibraryEntry} from './library';
export type Problem = {title?:string;description:string;source_urls:string[];data_requirements:string;allow_synthetic_data:boolean;parameters:Record<string,unknown>};
export type Run = {
  id:string;name:string;mode:string;state:string;created_at?:string|null;family?:string;problem_title?:string;
  seed_count?:number;variables?:number|null;constraints?:number|null;
  job_ids?:string[];error?:string;managed?:boolean;can_cancel?:boolean;message?:string;can_reuse_generator?:boolean;
  visualization?:{kind:string};
};
export type Feasibility = {certified?:boolean;basis?:string[];witness_invalid?:boolean};
export type Difficulty = {tier?:string|null;solve_seconds?:number|null;nodes?:number|null};
export type InstanceRow = {seed:number;variables?:number|null;constraints?:number|null;objective?:number|null;gap?:number|null;status?:string;valid?:boolean;tier?:string|null;feasibility?:Feasibility|null;solve_seconds?:number|null};
export type Event = {stage:string;time_utc?:string;attempt?:number;job_id?:string;state?:string;error?:string;[key:string]:unknown};
export type RunDetail = {run:Run;events:Event[];instances:InstanceRow[];config?:{problem?:Problem;profile?:Record<string,unknown>;seeds?:number[];solve_time_limit?:number;generator_run_id?:string};specification?:Record<string,unknown>;summary?:Record<string,unknown>;source_registry?:unknown;discovery?:unknown;artifacts?:string[];
  /** The publish stage: each step's outcome and, once written, the record of the published page. */
  published?:{steps:{step:string;status:string;detail:string|null}[];entry:LibraryEntry|null}|null};
export type SolverResult = {gap?:number;objective?:number;solver_status?:string;solve_seconds?:number};
export type Instance = {data:unknown;solution:{schedule?:Record<string,number|null>;objective?:number;solver_status?:string;validation_status?:string;[key:string]:unknown};manifest:{profile?:Record<string,unknown>;dimensions?:{variables:number;constraints:number};solver_result?:SolverResult;audit?:SolverResult;validation?:Record<string,unknown>;difficulty?:Difficulty;feasibility?:Feasibility;[key:string]:unknown};visualization?:{kind:string}};
export type Health = {mode:string;can_launch:boolean;api_available:boolean;csrf_token:string};
export function isActive(state:string){return !['complete','completed','failed','cancelled','canceled','interrupted','unknown'].includes(state.toLowerCase());}
export function number(value:number|null|undefined,digits=0){return value==null||!Number.isFinite(value)?'—':value.toLocaleString('en-US',{maximumFractionDigits:digits});}
export type Provider = {id:string;name:string;protocol:'chat_completions'|'anthropic_messages'|'openai_responses'|'claude_code'|'codex_cli';base_url:string;model:string;has_api_key:boolean;max_output_tokens:number;json_mode:boolean;allow_no_auth?:boolean};
