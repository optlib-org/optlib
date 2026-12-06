import {useState} from 'react';
import {ArrowUpRight,ChevronDown} from 'lucide-react';
import {sitePath} from '../../lib/site-path';
import {MAX_SCALE,classLabel,collectionPath,count,entryPath,formatPath,formatValue,fromPosition,isRanged,listed,matchingScale,
  objectiveNonzeros,exactSize,nearestScale,patternAt,rangeOf,sameValues,scaleAt,scaleSizes,sourceOf,toPosition} from '../../lib/library';
import type {CollectionFile,LibraryCollection,LibraryEntry,LibraryIndex,LibraryLevel,LibraryParameter,MatrixPattern,Range,SizeKey,
  Sizes,Values} from '../../lib/library';
import './Library.css';

type Sort={key:'title'|'collection'|'class'|'level'|'source';descending:boolean};

/** An entry's level as a tag; its meaning shows on hover. */
export function LevelTag({level}:{level:LibraryLevel}){
  return <span className={`lib-level lib-level-${level.rank}`} title={level.meaning}>{level.name}</span>;
}

/** A file's name, linked to the section of the file formats page that describes it; with ``title``, the file describes
 * itself on hover. */
export function FileLink({file,title=false}:{file:CollectionFile;title?:boolean}){
  return <a className="lib-file-link" href={sitePath(formatPath(file.anchor))} title={title?file.description:undefined}>
    <code>{file.name}</code></a>;
}

/** The files each seed of a collection writes, their names joined as in a sentence, each linked to its format and
 * describing itself on hover. */
export function FileNames({collection,last=', '}:{collection:LibraryCollection;last?:string}){
  return <>{listed(collection.files,file=><FileLink key={file.name} file={file} title/>,last)}</>;
}

/** A link to every problem and one per collection, each with its number of problems; the current page is marked. */
export function CollectionNav({index,current}:{index:LibraryIndex;current?:string}){
  return <nav className="lib-collections" aria-label="Collections">
    <a href={sitePath('/library')} aria-current={current?undefined:'page'}>All problems{' '}<small>{index.entries.length}</small></a>
    {index.collections.map(collection=><a key={collection.id} href={sitePath(collectionPath(collection.id))} title={collection.title}
      aria-current={current===collection.id?'page':undefined}>{collection.acronym}{' '}<small>{collection.count}</small></a>)}
  </nav>;
}

/** The problems as a table: name, class, level and source (the MIPLIB 2017 instance, else the paper that states the
 * model), and with ``collections`` each problem's collection; columns sort. */
export function EntryTable({entries,collections}:{entries:LibraryEntry[];collections?:LibraryCollection[]}){
  const [sort,setSort]=useState<Sort>({key:'title',descending:false});
  const collectionOf=(entry:LibraryEntry)=>collections?.find(item=>item.id===entry.collection);
  const value=(entry:LibraryEntry)=>sort.key==='title'?entry.title.toLowerCase():sort.key==='class'
    ?classLabel(entry.problem_class):sort.key==='collection'?`${collectionOf(entry)?.acronym||entry.collection} ${entry.title.toLowerCase()}`
    :sort.key==='level'?`${entry.level?.rank??9} ${entry.title.toLowerCase()}`
    :(entry.miplib_instance?`0 ${entry.miplib_instance}`:`1 ${sourceOf(entry)?.label||'~'}`);
  const rows=[...entries].sort((first,second)=>{const a=value(first),b=value(second);
    return (a<b?-1:a>b?1:0)*(sort.descending?-1:1)});
  const header=(key:Sort['key'],label:string)=><th scope="col" aria-sort={sort.key===key?(sort.descending?'descending':'ascending'):'none'}>
    <button type="button" onClick={()=>setSort({key,descending:sort.key===key&&!sort.descending})}>{label}
      {sort.key===key&&<span aria-hidden="true">{sort.descending?' ▾':' ▴'}</span>}</button></th>;
  return <div className="lib-table-wrap"><table className="lib-table lib-problems">
    <thead><tr>{header('title','Problem')}{collections&&header('collection','Collection')}{header('class','Class')}
      {header('level','Level')}{header('source','Source')}</tr></thead>
    <tbody>{rows.map(entry=><tr key={`${entry.collection}/${entry.family}`}>
      <th scope="row"><a href={sitePath(entryPath(entry))}>{entry.title}</a><small>{entry.family}</small></th>
      {collections&&<td><a href={sitePath(collectionPath(entry.collection))} title={collectionOf(entry)?.title}>
        {collectionOf(entry)?.acronym||entry.collection}</a></td>}
      <td>{classLabel(entry.problem_class)}</td>
      <td>{entry.level?<LevelTag level={entry.level}/>:<span className="lib-muted">Not rated</span>}</td>
      <td><SourceLink entry={entry}/></td>
    </tr>)}</tbody>
  </table></div>;
}

/** The problem's source as a link: MIPLIB and the instance name, or the author-year citation of the paper. */
export function SourceLink({entry}:{entry:LibraryEntry}){
  const source=sourceOf(entry);
  if(!source)return null;
  return <a className="lib-source-link" href={source.url} target="_blank" rel="noreferrer" title={source.title}>
    {entry.miplib_instance?<>MIPLIB <code>{source.label}</code></>:source.label}<ArrowUpRight size={12} aria-hidden="true"/></a>;
}

function NumberField({parameter,range,value,onChange}:{parameter:LibraryParameter;range:Range;value:number;onChange:(value:number)=>void}){
  const [draft,setDraft]=useState<string|null>(null);
  const {low,high}=range;
  const valid=(number:number)=>Number.isFinite(number)&&number>=low&&number<=high&&(parameter.type!=='integer'||Number.isInteger(number));
  function settle(){
    if(draft!=null&&draft.trim()!==''){
      const number=Number(draft);
      if(Number.isFinite(number))onChange(Math.min(high,Math.max(low,parameter.type==='integer'?Math.round(number):number)));
    }
    setDraft(null);
  }
  return <input className="lib-knob-value" type="number" inputMode={parameter.type==='integer'?'numeric':'decimal'}
    aria-label={`${parameter.name} value`} min={low} max={high} step={parameter.type==='integer'?1:'any'}
    value={draft??String(value)}
    onChange={event=>{setDraft(event.target.value);const number=Number(event.target.value);if(event.target.value.trim()!==''&&valid(number))onChange(number)}}
    onBlur={settle} onKeyDown={event=>{if(event.key==='Enter')settle()}}/>;
}

function Knob({parameter,range,value,onChange}:{parameter:LibraryParameter;range:Range;value:number;onChange:(value:number)=>void}){
  const id=`knob-${parameter.name}`;
  const steps=parameter.type==='integer'&&!range.log&&range.high-range.low<=2000;
  const slider=steps?{min:range.low,max:range.high,step:1,value:Math.min(range.high,value)}
    :{min:0,max:1000,step:1,value:Math.round(toPosition(range,value)*1000)};
  return <div className="lib-knob">
    <div className="lib-knob-head">
      <label htmlFor={id}><code>{parameter.name}</code><span>default {formatValue(parameter.default)}</span></label>
      <NumberField parameter={parameter} range={range} value={value} onChange={onChange}/>
    </div>
    <small>{parameter.description||""}</small>
    <input id={id} className="lib-range" type="range" {...slider} aria-valuetext={formatValue(value)}
      onChange={event=>{const raw=Number(event.target.value);onChange(steps?raw:fromPosition(range,parameter,raw/1000))}}/>
    <div className="lib-knob-foot"><span>{formatValue(range.low)}</span><span>{formatValue(range.high)}</span></div>
  </div>;
}

function Switch({parameter,value,onChange}:{parameter:LibraryParameter;value:boolean;onChange:(value:boolean)=>void}){
  return <label className="lib-switch">
    <input type="checkbox" checked={value} onChange={event=>onChange(event.target.checked)}/>
    <span><code>{parameter.name}</code>{parameter.description&&<small>{parameter.description}</small>}</span>
  </label>;
}

/** One control per adjustable parameter, size parameters first; fixed parameters listed below. */
export function ParameterControls({entry,values,onChange}:{entry:LibraryEntry;values:Values;onChange:(name:string,value:unknown)=>void}){
  const adjustable=entry.parameters.filter(parameter=>parameter.adjustable&&(isRanged(parameter)||parameter.type==='boolean'))
    .sort((first,second)=>Number(second.role==='size')-Number(first.role==='size'));
  const fixed=entry.parameters.filter(parameter=>!parameter.adjustable);
  return <div className="lib-knobs">
    {adjustable.map(parameter=>isRanged(parameter)
      ?<Knob key={parameter.name} parameter={parameter} range={rangeOf(entry,parameter)} value={Number(values[parameter.name])}
        onChange={value=>onChange(parameter.name,value)}/>
      :<Switch key={parameter.name} parameter={parameter} value={Boolean(values[parameter.name])} onChange={value=>onChange(parameter.name,value)}/>)}
    {fixed.length>0&&<p className="lib-note">Fixed: {fixed.map((parameter,index)=><span key={parameter.name}>{index?', ':''}<code>{parameter.name}={formatValue(parameter.default)}</code></span>)}</p>}
  </div>;
}

/** A binned nonzero pattern drawn as shaded cells, its rows and columns grouped by kind: columns by variable type and
 * whether they carry an objective coefficient, rows by constraint class, sense and the kinds of variables they hold,
 * each in order of first use, so that models of one structure look alike whatever names they give their parts. */
/** The pattern sits in a box of fixed size, scaled to fit with its shape kept (or, with ``fill``, stretched over the
 * box), so that a pattern of another shape moves nothing around it. */
/** The shaded cells of a pattern as one path per shade, its first grid row at ``top``. */
function shades({gridRows,gridColumns,cells}:MatrixPattern,top=0){
  const paths=['','','',''];
  for(let row=0;row<gridRows;row++){
    for(let column=0;column<gridColumns;){
      const level=Number(cells[row*gridColumns+column]);
      if(!level){column++;continue}
      const start=column;
      while(column<gridColumns&&Number(cells[row*gridColumns+column])===level)column++;
      paths[level-1]+=`M${start} ${row+top}h${column-start}v1h-${column-start}z`;
    }
  }
  return paths;
}

/** An objective matrix above the constraints' pattern, both over the same columns, each in its own frame and named
 * at its left: a QP's Q above its constraint matrix A (the variables, grouped by kind), whose A has at least a fifth of
 * the width in height, its grid rows stretched, so that a few constraints over many variables stay visible; an SDP's C
 * above its constraint matrices A_1 to A_m together (the entries of its block-diagonal matrix variable), each block
 * outlined when there are several. A QP without constraint rows (a QUBO, a box-constrained QP) is its Q alone. */
function ObjectiveFigure({pattern,caption}:{pattern:MatrixPattern;caption:string}){
  const sdp=!!pattern.objective,objective=(pattern.objective||pattern.quadratic)!;
  const unconstrained=!sdp&&isUnconstrained(pattern);
  const width=pattern.gridColumns,gap=Math.max(1,Math.round(width/24)),top=objective.gridRows+gap;
  const lower=sdp?pattern.gridRows:Math.max(pattern.gridRows,Math.round(width/5));
  const height=unconstrained?objective.gridRows:top+lower,font=Math.max(width,height)/16,margin=font*1.4;
  const panels=[{name:sdp?'C':'Q',grid:objective,y:0,tall:objective.gridRows},
    ...(unconstrained?[]:[{name:'A',grid:pattern,y:top,tall:lower}])];
  // Block boundaries in grid units, for a matrix variable of several blocks.
  const sizes=pattern.blocks&&pattern.blocks.length>1?pattern.blocks:[];
  const scale=width/Math.max(1,pattern.columns);
  const outlines=sizes.map((size,index)=>({start:sizes.slice(0,index).reduce((sum,item)=>sum+item,0)*scale,size:size*scale}));
  const label=sdp?`${caption}: objective matrix C, ${count(objective.nonzeros)} nonzeros on and above the diagonal; constraint `
      +`matrices together, ${count(pattern.nonzeros)} nonzeros on and above the diagonal, over ${count(pattern.rows)} rows and columns`
    :`${caption}: objective matrix Q, ${count(objective.rows)} rows and columns, ${count(objective.nonzeros)} `
      +`nonzeros on and below the diagonal`+(unconstrained?'':`; constraint matrix A, ${count(pattern.rows)} rows, `
      +`${count(pattern.columns)} columns, ${count(pattern.nonzeros)} nonzeros`);
  return <figure className={`lib-pattern ${sdp?'lib-pattern-sdp':'lib-pattern-qp'}`}>
    <div className="lib-pattern-box">
      <svg viewBox={`${-margin} 0 ${width+margin} ${height}`} preserveAspectRatio="xMidYMid meet" shapeRendering="crispEdges"
        role="img" aria-label={label}>
        {panels.map(({name,grid,y,tall})=><g key={name}>
          <g transform={`translate(0 ${y}) scale(1 ${tall/grid.gridRows})`}>
            <rect width={width} height={grid.gridRows} className="lib-pattern-ground"/>
            {shades(grid).map((d,level)=>d&&<path key={level} d={d} className={`lib-pattern-level-${level+1}`}/>)}
            <rect width={width} height={grid.gridRows} className="lib-pattern-frame" vectorEffect="non-scaling-stroke"/>
            {outlines.map(({start,size})=><rect key={start} x={start} y={start*grid.gridRows/width} width={size}
              height={size*grid.gridRows/width} className="lib-pattern-block" vectorEffect="non-scaling-stroke"/>)}
          </g>
          <text x={-margin/2} y={y+tall/2} fontSize={font} className="lib-pattern-label" textAnchor="middle"
            dominantBaseline="central">{name}</text>
        </g>)}
      </svg>
    </div>
    <figcaption>{caption}</figcaption>
  </figure>;
}

/** A QP's constraint pattern with no nonzeros: the model has no constraint rows. */
function isUnconstrained(pattern:MatrixPattern){
  return !!pattern.quadratic&&!pattern.nonzeros;
}

export function PatternFigure({pattern,caption,fill=false}:{pattern:MatrixPattern;caption:string;fill?:boolean}){
  if(pattern.quadratic||pattern.objective)return <ObjectiveFigure pattern={pattern} caption={caption}/>;
  const {gridRows,gridColumns}=pattern;
  const paths=shades(pattern);
  return <figure className="lib-pattern">
    <div className="lib-pattern-box">
      <svg viewBox={`0 0 ${gridColumns} ${gridRows}`} preserveAspectRatio={fill?'none':'xMidYMid meet'} shapeRendering="crispEdges"
        role="img" aria-label={`${caption}: ${count(pattern.rows)} rows, ${count(pattern.columns)} columns, ${count(pattern.nonzeros)} nonzeros`}>
        <rect width={gridColumns} height={gridRows} className="lib-pattern-ground"/>
        {paths.map((d,level)=>d&&<path key={level} d={d} className={`lib-pattern-level-${level+1}`}/>)}
        <rect width={gridColumns} height={gridRows} className="lib-pattern-frame" vectorEffect="non-scaling-stroke"/>
      </svg>
    </div>
    <figcaption>{caption}</figcaption>
  </figure>;
}

const SCALE_POSITIONS=1000;

/**
 * One continuous slider, on a log scale, over the factors of `generate.py --scale` from the first measured step to
 * MAX_SCALE: every size parameter at its default times the factor, past its declared maximum when the factor takes it
 * there, the others at their defaults. The measured steps are ticks; a step's values read its built sizes, others the
 * entry's size formula (else sizes interpolated between steps, or extrapolated past the last). Beside it, the nonzero
 * pattern of the measured step at or below the factor.
 */
/** How closely the size formula matches the measured steps, count by count. */
function formulaNote(sizes:Sizes){
  const keys=(['variables','constraints','nonzeros'] as SizeKey[]).filter(key=>sizes.errors?.[key]!=null);
  const exact=keys.filter(key=>sizes.errors![key]===0),close=keys.filter(key=>sizes.errors![key]!==0);
  const list=(names:SizeKey[])=>names.length>1?`${names.slice(0,-1).join(', ')} and ${names[names.length-1]}`:names[0];
  const within=`within ${Math.max(1,Math.round(Math.max(...close.map(key=>sizes.errors![key]!))*100))}%`;
  if(!close.length)return "The sizes come from the generator's size formula, which is exact at every measured step (ticks).";
  if(!exact.length)return `The sizes come from the generator's size formula, which is ${within} of the measured steps (ticks).`;
  return `The sizes come from the generator's size formula. It is exact at every measured step (ticks) for the ${list(exact)} and ${within} for the ${list(close)}.`;
}

export function ScaleControl({entry,values,factor,onScale,patterns}:{entry:LibraryEntry;values:Values;factor:number|null;
  onScale:(values:Values,factor:number)=>void;patterns:{factor:number;pattern:MatrixPattern}[]}){
  const steps=entry.scale?.steps||[];
  if(steps.length<2)return null;
  const low=Math.log(steps[0].factor),span=Math.log(MAX_SCALE)-low;
  const positionOf=(value:number)=>Math.round((Math.log(value)-low)/span*SCALE_POSITIONS);
  const factorAt=(position:number)=>position===SCALE_POSITIONS?MAX_SCALE:steps.find(step=>positionOf(step.factor)===position)?.factor
    ??Number(Math.exp(low+position/SCALE_POSITIONS*span).toPrecision(3));
  const current=factor!=null&&sameValues(entry,values,scaleAt(entry,factor))?factor:matchingScale(entry,values)?.factor;
  const shown=current??nearestScale(entry,values)!.factor;
  const sizes=scaleSizes(entry,shown);
  const about=(key:SizeKey)=>sizes[key]==null||exactSize(sizes,key)?'':'about ';
  const figure=patternAt(patterns,shown);
  // A QP's objective matrix Q (its nonzeros on and below the diagonal, as its QPS file lists them), or an SDP's C (on
  // and above it, as its SDPA file lists them).
  const sdp=entry.collection==='sdp';
  const quadratic=objectiveNonzeros(entry,shown,sdp?'objective_nonzeros':'quadratic_nonzeros');
  const at=(value:number)=>({left:`calc(8px + ${positionOf(value)/SCALE_POSITIONS} * (100% - 16px))`});
  return <div className="lib-scale">
    <div className="lib-scale-main">
      <div className="lib-scale-head">
        <label htmlFor="scale-slider"><strong>Scale ×{formatValue(shown)}</strong>
          <span>multiplies {entry.scale!.parameters.map((name,index)=><span key={name}>{index?', ':''}<code>{name}</code></span>)}</span></label>
      </div>
      <div className="lib-scale-track">
        {steps.map(step=><span key={step.factor} className="lib-scale-tick" style={at(step.factor)} aria-hidden="true"/>)}
        <span className="lib-scale-default" style={at(1)} aria-hidden="true"/>
        <input id="scale-slider" className="lib-range" type="range" min={0} max={SCALE_POSITIONS} step={1} value={positionOf(shown)}
          aria-valuetext={`${formatValue(shown)} times the default sizes, ${about('variables')}${count(sizes.variables)} variables`}
          onChange={event=>{const next=factorAt(Number(event.target.value));onScale(scaleAt(entry,next),next)}}/>
      </div>
      <div className="lib-scale-ends"><span>×{formatValue(steps[0].factor)}</span>
        {steps[0].factor<0.5&&<span className="lib-scale-at-default" style={at(1)}>defaults ×1</span>}<span>×{MAX_SCALE.toLocaleString('en-US')}</span></div>
      <table className="lib-table lib-sizes" role="status" aria-live="polite">
        <tbody>
          <tr><th scope="row">Variables</th><td>{about('variables')}{count(sizes.variables)}</td></tr>
          <tr><th scope="row">Constraints</th><td>{about('constraints')}{count(sizes.constraints)}</td></tr>
          {!(quadratic&&!sdp&&sizes.constraints===0)&&
            <tr><th scope="row">{quadratic?'Nonzeros in A':'Nonzeros'}</th><td>{about('nonzeros')}{count(sizes.nonzeros)}</td></tr>}
          {quadratic&&<tr><th scope="row">{sdp?'Nonzeros in C':'Nonzeros in Q'}</th><td>{quadratic.measured?'':'about '}{count(quadratic.value)}</td></tr>}
        </tbody>
      </table>
      <p className="lib-note">{current==null?'The parameters below are set individually. The slider shows the nearest measured step.'
        :sizes.source==='measured'?'These are the sizes of the models built at these values (median over seeds).'
        :sizes.source==='formula'?formulaNote(sizes)
        :sizes.source==='interpolated'?'The sizes are interpolated between the measured steps (ticks).':'The sizes are extrapolated from the last measured steps (ticks).'}</p>
    </div>
    {figure&&<PatternFigure pattern={figure.pattern} caption={(figure.factor===shown?`Nonzero entries at scale ×${formatValue(figure.factor)}`
      :`Nonzero entries at scale ×${formatValue(figure.factor)}, the largest measured step up to ×${formatValue(shown)}`)
      +(figure.pattern.quadratic?(isUnconstrained(figure.pattern)?' of the objective matrix Q'
        :' of the objective matrix Q (above) and the constraint matrix A (below), over the same columns'):'')
      +(figure.pattern.objective?' of the objective matrix C (above) and the constraint matrices A₁ to Aₘ together (below), '
        +'over the entries of the matrix variable'+((figure.pattern.blocks?.length||0)>1?', its blocks outlined':''):'')
      +(figure.pattern.order==='grouped'?', rows and columns grouped by kind':'')}/>}
  </div>;
}

/** A section that opens on request, titled like the rest of the page. */
export function Fold({id,title,note,children,open,onToggle}:{id:string;title:string;note?:string;children:React.ReactNode;
  open?:boolean;onToggle?:(open:boolean)=>void}){
  return <details className="lib-fold" id={id} open={open} onToggle={event=>onToggle?.(event.currentTarget.open)}>
    <summary><h2>{title}</h2>{note&&<span>{note}</span>}<ChevronDown size={18} aria-hidden="true"/></summary>
    <div className="lib-fold-body">{children}</div>
  </details>;
}
