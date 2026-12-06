import {useEffect,useState} from 'react';
import type {ReactNode} from 'react';
import {sitePath} from './site-path';

export type LibraryParameter={name:string;role:string;type:string;default:unknown;minimum:number|null;maximum:number|null;
  description:string|null;adjustable:boolean};
/** The model as built; the LaTeX fields (symbol, domain, rows, forall) come from `library typeset`. */
export type Formulation={objective:{sense:string;expression:string;latex?:string|null}|null;
  variables:{name:string;indices:string[]|null;type:string|null;description:string|null;
    symbol?:string|null;domain?:string|null;forall?:string|null}[];
  constraints:{name:string;indices:string[]|null;expression:string;optional:boolean|null;
    rows?:string[]|null;forall?:string|null;condition?:string|null}[];
  /** The sets and parameters the typeset formulas use, each with the field of the instance data it comes from. */
  symbols?:{symbol:string;meaning:string;field:string}[];
  data:string|string[]|null;
  /** How generate_data draws each field and on what basis: a source's rule, a fit to the original instance, or an
   * assumption (`library datarules`). A rule may name several fields and take several steps; its evidence may be a
   * list, or the evidence of each of its parts by name. */
  data_rules?:{field:string|string[];rule:string|string[];basis:'parameter'|'source'|'fitted'|'assumed';
    evidence:string|string[]|Record<string,string|{basis?:string;evidence?:string}>}[];
  sources:string[]};
/** A step of `generate.py --scale`: every size parameter at its default times the factor; sizes are built medians. */
export type ScaleStep={factor:number;set:Record<string,number>;variables:number;constraints:number;nonzeros?:number|null;
  pattern?:boolean;quadratic_nonzeros?:number;objective_nonzeros?:number};
/** A node of a size expression's tree (instance_factory/sizes.py, compile_expression). */
export type SizeNode={num?:number;str?:string;var?:string;op?:string;call?:string;args?:SizeNode[];if?:SizeNode[]};
/** The agent's size formula: variables and constraints as expressions of the parameters, with their trees and their
 * largest relative errors on the built steps. */
export type SizeFormula={variables:string;constraints:string;nonzeros?:string;
  trees:{variables:SizeNode;constraints:SizeNode;nonzeros?:SizeNode};max_error:{variables:number;constraints:number;nonzeros?:number}};
/** The binned nonzero pattern of a built model: one shade digit (0 empty, 1 to 4) per grid cell, row by row; ``grouped``
 * when its rows and columns are grouped by kind. A QP's pattern holds its objective matrix Q's as ``quadratic``: n by
 * n in the same column order, its nonzeros counted on and below the diagonal. An SDP's (order ``blocks``) is over the
 * entries of its block-diagonal matrix variable, its blocks' sizes in ``blocks``: the constraint matrices A_1 to A_m
 * together, and its objective matrix C's as ``objective``, nonzeros counted on and above the diagonal. */
export type MatrixPattern={rows:number;columns:number;nonzeros:number;gridRows:number;gridColumns:number;cells:string;
  order?:'grouped'|'blocks';quadratic?:MatrixPattern;objective?:MatrixPattern;blocks?:number[]};
/** A field of an instance's data.json or of a solution, with what its value means (the generator's DATA_FIELDS and
 * SOLUTION_FIELDS). */
export type LibraryField={name:string;description:string};
export type LibraryEntry={collection:string;family:string;version:string;title:string;summary:string|null;
  problem:string|null;formulation?:Formulation|null;
  /** The fields of each seed's data.json, in the generator's order. */
  data_fields?:LibraryField[];
  /** The fields of a solution, the JSON object the entry's checker reads. */
  solution_fields?:LibraryField[];
  /** Whether the download holds problem_checker.py, which `generate.py --check` runs. */
  checker?:boolean;
  scale?:{parameters:string[];steps:ScaleStep[];formula?:SizeFormula|null}|null;
  /** The default search: the solver's time on the defaults, the smallest instance it found that is not quick to solve. */
  defaults?:{time_limit:number|null;quick_seconds:number|null;variables:number|null;
    constraints?:number|null;median_seconds:number|null;seconds:number[]|null}|null;
  data_fidelity?:Record<string,{decades:number;zero:number;integral:number;negative:number}|null>|null;
  problem_class:string|null;miplib_instance:string|null;
  /** How its instances are made (rank 1 Scenario, 2 Synthetic, 3 Imitation), with the reason for this entry. */
  level?:LibraryLevel|null;
  /** The paper that states the model of a problem written from a description. */
  reference?:LibraryReference|null;
  /** The source that defines the problem, with its relation to the instance. */
  definition?:LibraryDefinition|null;parameters:LibraryParameter[];
  validation:{tiers:Record<string,number>|null;crosscheck:string|null;fidelity:number|null;
    dimensions:{variables:number;constraints:number;nonzeros:number}|null;
    evaluation:{valid:boolean;nontrivial:boolean;agree:boolean}|null};
  provenance:{model:string|null;workflow_version:string|null;generator_sha256:string;created:string};
  files:{generator:string;bundle:string;patterns?:string|null}};
export type LibraryLevel={rank:1|2|3;name:string;meaning:string;reason:string|null};
export type LibraryReference={citation:string;authors:string[];year:number;title:string;venue:string;url:string};
export type LibraryDefinition={url:string|null;title:string|null;authors:string[]|null;year:number|null;
  relation:'cited'|'same_authors'|'submitter'|'problem_class'|'other'|'task'|'instance';citation:string|null;relation_label:string};
/** Where a problem comes from: its MIPLIB 2017 instance, else the paper that states its model. */
export function sourceOf(entry:LibraryEntry):{label:string;url:string;title:string}|null{
  if(entry.miplib_instance)return {label:entry.miplib_instance,url:`https://miplib.zib.de/instance_details_${entry.miplib_instance}.html`,
    title:`MIPLIB 2017 instance ${entry.miplib_instance}`};
  return entry.reference?{label:entry.reference.citation,url:entry.reference.url,title:entry.reference.title}:null;
}
/** A file each seed of a collection's generators writes: its name, its format, the anchor that formatPath turns into
 * the address of its description, and what it holds. */
export type CollectionFile={name:string;format:string;anchor:string;description:string};
/** The model formats, each documented on its own page below Usage; data.json and solution.json are sections of Usage.
 * formatPath gives the address that describes a file, or the Usage page itself. */
export const MODEL_FORMATS=['mps','qps','dat-s'] as const;
export type ModelFormatId=typeof MODEL_FORMATS[number];
export function formatPath(anchor?:string){
  if(!anchor)return '/usage';
  return (MODEL_FORMATS as readonly string[]).includes(anchor)?`/usage/${anchor}`:`/usage#${anchor}`;
}
/** A constraint or a variable domain of a collection's formulation, in LaTeX, with its index range. */
export type CollectionFormulationRow={latex:string;forall?:string|null};
/** The form of a collection's problems in mathematical notation: the objective to minimize with the condition on its
 * data, the constraints, the domains of the variables, and a note on the symbols ($ around formulas). */
export type CollectionFormulation={objective:string;condition?:string|null;constraints:CollectionFormulationRow[];
  domains:CollectionFormulationRow[];note?:string|null};
/** A collection of the library (library/collections.json): problems of one form, in words and as a formulation, the
 * files each seed writes, and the number of problems it holds. */
export type LibraryCollection={id:string;acronym:string;title:string;form:string;formulation:CollectionFormulation;
  files:CollectionFile[];count:number};
export type LibraryIndex={collections:LibraryCollection[];entries:LibraryEntry[]};
export type Values=Record<string,unknown>;

let cache:Promise<LibraryIndex>|null=null;
export function loadLibrary(){
  if(!cache)cache=fetch(sitePath('/library/index.json')).then(response=>{if(!response.ok)throw new Error(`HTTP ${response.status}`);return response.json()});
  return cache;
}
export function useLibrary(){
  const [state,setState]=useState<{index?:LibraryIndex;error?:string}>({});
  useEffect(()=>{let live=true;loadLibrary().then(index=>{if(live)setState({index})},error=>{cache=null;if(live)setState({error:String(error)})});return()=>{live=false}},[]);
  return state;
}
/** The nonzero patterns of an entry's scale steps, loaded with its page. */
/** The nonzero patterns at ``url`` (an entry's ``patterns.json``), loaded once per address. */
export function usePatterns(url:string|null){
  const [patterns,setPatterns]=useState<{factor:number;pattern:MatrixPattern}[]>([]);
  useEffect(()=>{
    let live=true;
    setPatterns([]);
    if(url)fetch(url).then(response=>response.ok?response.json():{steps:[]})
      .then(data=>{if(live)setPatterns(data.steps||[])}).catch(()=>{});
    return()=>{live=false};
  },[url]);
  return patterns;
}

const CLASSES:Record<string,string>={scheduling:'Scheduling and timetabling',transportation:'Transportation and routing',
  networks:'Network design and telecommunications',location:'Location and layout',
  production:'Production, supply chain and natural resources',energy:'Energy and utilities',
  data:'Statistics, finance and machine learning',control:'Optimal control and PDE-constrained optimization',
  engineering:'Engineering and physical sciences',packing:'Packing, cutting and knapsack',
  covering:'Covering, partitioning and assignment',graphs:'Graph problems',logic:'Logic and puzzles',
  mathematical:'Mathematical problem classes'};
export function classLabel(value:string|null){
  if(!value)return 'Other';
  return CLASSES[value]||value.replace(/_/g,' ').replace(/^./,letter=>letter.toUpperCase());
}
export function entryPath(entry:LibraryEntry){return `/library/${entry.collection}/${entry.family}`;}
export function collectionPath(id:string){return `/library/${id}`;}
/** The page a library address names: the catalog of every collection (`/library`), one collection
 * (`/library/<collection>`) or one entry (`/library/<collection>/<family>`); null for other addresses. */
export function libraryRoute(path:string):{collection?:string;family?:string}|null{
  if(path==='/library')return {};
  const match=/^\/library\/([a-z0-9_-]+)(?:\/([a-z0-9._-]+))?$/.exec(path);
  return match?{collection:match[1],...(match[2]?{family:match[2]}:{})}:null;
}
/** The entries of a collection, or of the whole library without one. */
export function entriesOf(index:LibraryIndex,collection?:string){
  return collection?index.entries.filter(entry=>entry.collection===collection):index.entries;
}
/** A collection's problem classes (an entry without one counts as 'other'). */
export function classesOf(entries:LibraryEntry[]){return new Set(entries.map(entry=>entry.problem_class||'other'));}
/** How many problems each level holds, in rank order, leaving out the levels no problem has. */
export function levelCounts(entries:LibraryEntry[]){
  return [1,2,3].map(rank=>entries.filter(entry=>entry.level?.rank===rank)).filter(found=>found.length>0)
    .map(found=>({name:found[0].level!.name,meaning:found[0].level!.meaning,count:found.length}));
}
/** Items rendered and joined as in a sentence: "a, b and c". */
export function listed<T>(items:T[],render:(item:T)=>ReactNode,last=' and '):ReactNode[]{
  return items.flatMap((item,at)=>[...(at===0?[]:[at===items.length-1?last:', ']),render(item)]);
}

/** Numeric parameters a visitor can move within a declared range. */
export function isRanged(parameter:LibraryParameter){
  return parameter.adjustable&&(parameter.type==='integer'||parameter.type==='number')
    &&parameter.minimum!=null&&parameter.maximum!=null&&parameter.maximum>parameter.minimum;
}
export function defaultValues(entry:LibraryEntry):Values{
  return Object.fromEntries(entry.parameters.map(parameter=>[parameter.name,parameter.default]));
}
function same(first:unknown,second:unknown){
  if(typeof first==='number'&&typeof second==='number')return Math.abs(first-second)<=1e-6*Math.max(1,Math.abs(first),Math.abs(second));
  return first===second;
}
export function sameValues(entry:LibraryEntry,first:Values,second:Values){
  return entry.parameters.every(parameter=>same(first[parameter.name],second[parameter.name]));
}
export function isDefault(entry:LibraryEntry,values:Values){return sameValues(entry,values,defaultValues(entry));}
function scaleValues(entry:LibraryEntry,step:ScaleStep):Values{
  return {...defaultValues(entry),...step.set};
}
/** Python's round(), which generate.py applies to a scaled integer: an exact half goes to the even neighbour. */
function roundHalfEven(value:number){
  const floor=Math.floor(value);
  return value-floor===0.5?(floor%2===0?floor:floor+1):Math.round(value);
}
/** A size parameter at `factor` times its default, rounded and at least its declared minimum, as generate.py's
 * scaled() computes it; the scale goes past the declared maximum. */
export function scaledValue(parameter:LibraryParameter,factor:number){
  const base=Number(parameter.default);
  if(factor===1)return base;
  const integer=parameter.type==='integer';
  const value=integer?roundHalfEven(base*factor):Number((base*factor).toPrecision(4));
  const low=parameter.minimum==null?null:integer?Math.ceil(parameter.minimum):parameter.minimum;
  return low==null?value:Math.max(low,value);
}
/** The values `generate.py --scale factor` generates: every size parameter scaled, the others at their defaults. */
export function scaleAt(entry:LibraryEntry,factor:number):Values{
  const names=new Set(entry.scale?.parameters||[]);
  return {...defaultValues(entry),...Object.fromEntries(entry.parameters.filter(parameter=>names.has(parameter.name))
    .map(parameter=>[parameter.name,scaledValue(parameter,factor)]))};
}
function truthy(value:number|string){return typeof value==='number'?value!==0:value!==''}
/** A size tree's value at the values, evaluated as instance_factory/sizes.py evaluates it: numbers (booleans as 1 and
 * 0), strings for comparisons, Python's floor division, modulo and half-to-even rounding. */
export function evaluateSize(node:SizeNode,values:Values):number|string{
  if(node.num!=null)return node.num;
  if(node.str!=null)return node.str;
  if(node.var!=null){const value=values[node.var];return typeof value==='boolean'?Number(value):typeof value==='number'?value:String(value)}
  if(node.if){const [test,body,other]=node.if;return truthy(evaluateSize(test,values))?evaluateSize(body,values):evaluateSize(other,values)}
  const args=(node.args||[]).map(argument=>evaluateSize(argument,values));
  const [left,right]=args as number[];
  switch(node.call){
    case 'min':return Math.min(...args as number[]);
    case 'max':return Math.max(...args as number[]);
    case 'log':return Math.log(left)/(args.length>1?Math.log(right):1);
    case 'ceil':return Math.ceil(left);
    case 'floor':return Math.floor(left);
    case 'round':return roundHalfEven(left);
    case 'abs':return Math.abs(left);
    case 'sqrt':return Math.sqrt(left);
  }
  switch(node.op){
    case '==':return Number(args[0]===args[1]);
    case '!=':return Number(args[0]!==args[1]);
    case '<':return Number(left<right);
    case '<=':return Number(left<=right);
    case '>':return Number(left>right);
    case '>=':return Number(left>=right);
    case 'and':return Number(args.every(truthy));
    case 'or':return Number(args.some(truthy));
    case 'not':return Number(!truthy(args[0]));
    case 'neg':return -left;
    case 'pos':return left;
    case '+':return left+right;
    case '-':return left-right;
    case '*':return left*right;
    case '/':return left/right;
    case '//':return Math.floor(left/right);
    case '%':return left-right*Math.floor(left/right);
    case '**':return left**right;
  }
  throw new Error(`Unknown size node ${JSON.stringify(node).slice(0,60)}`);
}
/** The sizes the entry's size formula gives at the values, with the largest relative error of each count on the built
 * steps; null without a formula or where it gives no finite count. */
export function formulaSizes(entry:LibraryEntry,values:Values){
  const formula=entry.scale?.formula;
  if(!formula)return null;
  const countOf=(node:SizeNode)=>{const value=evaluateSize(node,values);return typeof value==='number'&&Number.isFinite(value)?roundHalfEven(value):null};
  try{
    const variables=countOf(formula.trees.variables),constraints=countOf(formula.trees.constraints);
    const nonzeros=formula.trees.nonzeros?countOf(formula.trees.nonzeros):null;
    const errors={variables:formula.max_error.variables,constraints:formula.max_error.constraints,
      nonzeros:nonzeros==null?null:formula.max_error.nonzeros??null};
    return variables==null||constraints==null?null:{variables,constraints,nonzeros,errors};
  }catch{return null}
}
/** The largest factor of `generate.py --scale` (its SCALES). */
export const MAX_SCALE=1024;
export type SizeKey='variables'|'constraints'|'nonzeros';
export type Sizes={variables:number;constraints:number;nonzeros?:number|null;source:'measured'|'formula'|'interpolated'|'extrapolated';
  errors?:{variables:number;constraints:number;nonzeros:number|null}};
/** Whether a count is exact: measured, or given by a size formula that matches every built step. */
export function exactSize(sizes:Sizes,key:SizeKey){
  return sizes.source==='measured'||sizes.source==='formula'&&sizes.errors?.[key]===0;
}
/** The sizes at a factor: measured when its values are a measured step's, else the entry's size formula, else
 * interpolated on a log scale between the steps around it and past the last step extrapolated with the growth between
 * the last two. */
export function scaleSizes(entry:LibraryEntry,factor:number):Sizes{
  const steps=entry.scale?.steps||[];
  const values=scaleAt(entry,factor);
  const exact=steps.find(step=>sameValues(entry,values,scaleValues(entry,step)));
  if(exact)return {variables:exact.variables,constraints:exact.constraints,nonzeros:exact.nonzeros,source:'measured'};
  const formula=formulaSizes(entry,values);
  if(formula)return {...formula,source:'formula'};
  const last=steps[steps.length-1];
  const along=(low:ScaleStep,high:ScaleStep,share:number)=>(key:SizeKey)=>{
    const a=low[key],b=high[key];
    return a==null||b==null?null:Math.round(Math.exp(Math.log(Math.max(a,1))*(1-share)+Math.log(Math.max(b,1))*share));
  };
  if(factor>last.factor&&steps.length>=2){
    const before=steps[steps.length-2];
    const size=along(before,last,Math.log(factor/before.factor)/Math.log(last.factor/before.factor));
    return {variables:size('variables')!,constraints:size('constraints')!,nonzeros:size('nonzeros'),source:'extrapolated'};
  }
  const upper=steps.find(step=>step.factor>=factor)||last;
  const lower=[...steps].reverse().find(step=>step.factor<=factor)||steps[0];
  const size=along(lower,upper,upper.factor===lower.factor?0:Math.log(factor/lower.factor)/Math.log(upper.factor/lower.factor));
  return {variables:size('variables')!,constraints:size('constraints')!,nonzeros:size('nonzeros'),source:'interpolated'};
}
/** The nonzeros of an objective matrix at a scale factor (a QP's Q with ``quadratic_nonzeros``, an SDP's C with
 * ``objective_nonzeros``): the measured step's, else interpolated on a log scale between the measured steps
 * (extrapolated past the last); null for a model without one. */
export function objectiveNonzeros(entry:LibraryEntry,factor:number,key:'quadratic_nonzeros'|'objective_nonzeros'):{value:number;measured:boolean}|null{
  const steps=(entry.scale?.steps||[]).filter(step=>step[key]!=null);
  if(!steps.length)return null;
  // The measured step these values are, as the other sizes find it (two factors can round to one step).
  const values=scaleAt(entry,factor);
  const exact=steps.find(step=>sameValues(entry,values,scaleValues(entry,step)));
  if(exact)return {value:exact[key]!,measured:true};
  const last=steps[steps.length-1];
  let low=[...steps].reverse().find(step=>step.factor<=factor)||steps[0],high=steps.find(step=>step.factor>=factor)||last;
  if(factor>last.factor&&steps.length>=2){low=steps[steps.length-2];high=last;}
  if(low===high)return {value:low[key]!,measured:false};
  const share=Math.log(factor/low.factor)/Math.log(high.factor/low.factor);
  const value=Math.exp(Math.log(Math.max(low[key]!,1))*(1-share)+Math.log(Math.max(high[key]!,1))*share);
  return {value:Math.round(value),measured:false};
}
/** The sizes at the defaults, as built (the scale's factor-1 step). */
/** The sizes of the model at the defaults: the scale's step at factor 1, else the default search's measurement. */
export function defaultSizes(entry:LibraryEntry):{variables:number;constraints:number|null;nonzeros?:number|null}|null{
  const step=entry.scale?.steps.find(item=>item.factor===1);
  if(step)return step;
  const measured=entry.defaults;
  return measured?.variables!=null?{variables:measured.variables,constraints:measured.constraints??null,nonzeros:null}:null;
}
/** The scale step these values are, if any. */
export function matchingScale(entry:LibraryEntry,values:Values){
  return (entry.scale?.steps||[]).find(step=>sameValues(entry,values,scaleValues(entry,step)));
}
/** The scale step nearest to the values, by their size parameters on a log scale. */
export function nearestScale(entry:LibraryEntry,values:Values){
  const steps=entry.scale?.steps||[];
  const distance=(step:ScaleStep)=>Object.entries(step.set).reduce((sum,[name,value])=>{
    const current=Number(values[name]);
    return sum+(current>0&&value>0?Math.log(current/value)**2:current===value?0:1);
  },0);
  return steps.reduce<ScaleStep|undefined>((best,step)=>!best||distance(step)<distance(best)?step:best,undefined);
}
/** The factor whose scaled size parameters these values hold (the slider's, else a measured step's), if any. */
export function scaleOf(entry:LibraryEntry,values:Values,factor?:number|null){
  const sizes=new Set(entry.scale?.parameters||[]);
  const holds=(candidate:number)=>{const scaled=scaleAt(entry,candidate);
    return entry.parameters.every(parameter=>!sizes.has(parameter.name)||same(values[parameter.name],scaled[parameter.name]))};
  if(factor!=null&&factor!==1&&holds(factor))return factor;
  return (entry.scale?.steps||[]).find(step=>step.factor!==1&&holds(step.factor))?.factor;
}
/** The nonzero pattern for a factor: the measured step at it, else the largest measured step below it (the first one
 * below them all), with that step's factor. */
export function patternAt(patterns:{factor:number;pattern:MatrixPattern}[],factor:number){
  if(!patterns.length)return null;
  const below=patterns.filter(item=>item.factor<=factor*(1+1e-9));
  return below.length?below[below.length-1]:patterns[0];
}

/** Slider position in [0, 1]: geometric for wide positive ranges. */
export function isGeometric(parameter:LibraryParameter){
  return parameter.minimum!>0&&parameter.maximum!/parameter.minimum!>20;
}
/** A parameter's slider: its declared range on a linear or log scale; a parameter the scale multiplies runs on a log
 * scale up to its value at the largest scale, where `generate.py --scale` (and `--set`) take it. */
export type Range={low:number;high:number;log:boolean};
export function rangeOf(entry:LibraryEntry,parameter:LibraryParameter):Range{
  const low=parameter.minimum!,high=parameter.maximum!;
  if((entry.scale?.parameters||[]).includes(parameter.name)&&low>0)
    return {low,high:Math.max(high,scaledValue(parameter,MAX_SCALE)),log:true};
  return {low,high,log:isGeometric(parameter)};
}
export function toPosition(range:Range,value:number){
  const {low,high,log}=range;
  const position=log?Math.log(value/low)/Math.log(high/low):(value-low)/(high-low);
  return Math.min(1,Math.max(0,position));
}
function rounded(value:number,parameter:LibraryParameter,range:Range){
  if(parameter.type==='integer')return Math.round(value);
  const step=range.log?Math.abs(value)/1000:(range.high-range.low)/1000;
  const decimals=Math.max(0,Math.min(6,-Math.floor(Math.log10(step||1))));
  return Number(value.toFixed(decimals));
}
export function fromPosition(range:Range,parameter:LibraryParameter,position:number){
  const {low,high,log}=range;
  const value=log?low*Math.pow(high/low,position):low+(high-low)*position;
  return Math.min(high,Math.max(low,rounded(value,parameter,range)));
}

/** The command that generates the current values in a downloaded problem folder: `--scale` for a scale factor's size
 * parameters, `--set` for every other value that differs from what the defaults (or the factor) give. */
export function makeCommand(entry:LibraryEntry,values?:Values,seeds='1-10',factor?:number|null){
  const scale=values&&!isDefault(entry,values)?scaleOf(entry,values,factor):undefined;
  const base=scale!=null?scaleAt(entry,scale):defaultValues(entry);
  const settings=values?entry.parameters.filter(parameter=>!same(values[parameter.name],base[parameter.name]))
    .map(parameter=>`--set ${parameter.name}=${JSON.stringify(values[parameter.name])}`):[];
  const parts=['python generate.py',...(scale!=null?[`--scale ${scale}`]:[]),...settings,`--seeds ${seeds} --out instances/`];
  return parts.length>2?parts.join(' \\\n  '):parts.join(' ');
}
export function formatValue(value:unknown){
  if(typeof value==='number')return Number.isInteger(value)?value.toLocaleString('en-US'):String(Math.round(value*1e4)/1e4);
  return String(value);
}
export function count(value:number|null|undefined){return value==null?'–':value.toLocaleString('en-US');}
