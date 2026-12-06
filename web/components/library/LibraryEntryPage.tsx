import {Fragment,useEffect,useState} from 'react';
import {ArrowUpRight,Download} from 'lucide-react';
import {sitePath} from '../../lib/site-path';
import {classLabel,collectionPath,defaultValues,formatPath,libraryRoute,makeCommand,sourceOf,useLibrary,usePatterns} from '../../lib/library';
import {CodeBlock} from '../product/SiteChrome';
import {FileNames,Fold,LevelTag,ParameterControls,ScaleControl,SourceLink} from './LibraryParts';
import {Tex,TexPhrase,TexText,useKatex,variableHeads} from './Tex';
import type {Formulation,LibraryCollection,LibraryDefinition,LibraryEntry,LibraryField,LibraryReference,Values} from '../../lib/library';
import './Library.css';

const indexed=(name:string,indices:string[]|null)=>indices?.length?`${name}[${indices.join(',')}]`:name;

/** A field's name in code, free to wrap after each underscore. */
function FieldName({name}:{name:string}){
  return <code>{name.split('_').map((part,at,parts)=><Fragment key={at}>{part}{at<parts.length-1&&<>_<wbr/></>}</Fragment>)}</code>;
}

/** The fields of data.json or of a solution, each with what its value means. */
function FieldTable({fields,label}:{fields:LibraryField[];label:string}){
  return <div className="lib-table-wrap"><table className="lib-table lib-fields" aria-label={label}>
    <thead><tr><th scope="col">Field</th><th scope="col">Meaning</th></tr></thead>
    <tbody>{fields.map(field=><tr key={field.name}><th scope="row"><FieldName name={field.name}/></th><td>{field.description}</td></tr>)}</tbody>
  </table></div>;
}

/** The solution format of an entry and, when the download holds its checker, the command that checks a solution of a
 * generated instance. */
function CheckingBody({entry}:{entry:LibraryEntry}){
  const fields=entry.solution_fields||[];
  return <>
    {fields.length>0&&<><p className="lib-prose lib-fields-intro">A solution is a JSON object with these fields
      (see <a className="lib-file-link" href={sitePath(formatPath('solution-json'))}><code>solution.json</code></a>).</p>
      <FieldTable fields={fields} label="Solution fields"/></>}
    {entry.checker&&<div className="lib-check">
      <p className="lib-prose">The download holds <code>problem_checker.py</code>, which checks a solution against the
        problem's own rules. In the unpacked folder, run:</p>
      <CodeBlock code={`python generate.py --check instances/${entry.family}/seed_1 solution.json`} label="COMMAND"/>
      <p className="lib-note">It reports whether the solution is feasible. It gives the objective value of a feasible
        solution and lists each requirement that an infeasible solution violates.</p>
    </div>}
  </>;
}

/** The steps of a recipe written as "1. … 2. …", cut only at the next expected number; null for other text. */
function stepsOf(text:string):string[]|null{
  const body=text.trim();
  if(!/^1\.\s/.test(body))return null;
  const steps:string[]=[];
  let rest=body.replace(/^1\.\s*/,'');
  for(let next=2;;next++){
    const match=new RegExp(`\\s${next}\\.\\s`).exec(rest);
    if(!match){steps.push(rest.trim());break}
    steps.push(rest.slice(0,match.index).trim());
    rest=rest.slice(match.index+match[0].length);
  }
  return steps.length>1?steps:null;
}

/** A data recipe written as numbered steps (or a list of them) becomes a list; anything else stays a paragraph. */
function Recipe({text}:{text:string|string[]}){
  const steps=Array.isArray(text)?text:stepsOf(text);
  if(!steps)return <p>{text}</p>;
  return <ol className="lib-steps">{steps.map((step,index)=><li key={index}>{step}</li>)}</ol>;
}

const BASES:Record<string,string>={parameter:'Parameter',source:'From the sources',fitted:'Fitted to the original instance',assumed:'Assumed'};

type DataRule=NonNullable<Formulation['data_rules']>[number];

/** The evidence for a rule: a text, a list of texts, or the evidence of each of its parts by name, with the part's
 * basis. */
function Evidence({evidence}:{evidence:DataRule['evidence']}){
  if(typeof evidence==='string')return <small>{evidence}</small>;
  const items:[string|null,string][]=Array.isArray(evidence)?evidence.map(item=>[null,String(item)])
    :Object.entries(evidence||{}).map(([name,item])=>[name,typeof item==='string'?item
      :`${item?.basis?`${BASES[item.basis]||item.basis}. `:''}${item?.evidence??''}`]);
  return <ul className="lib-rule-evidence">{items.map(([name,text],index)=><li key={index}><small>
    {name&&<><code>{name}</code>: </>}{text}</small></li>)}</ul>;
}

/** How generate_data draws each field and on what basis (`library datarules`). A rule may cover several fields,
 * named together, and may take several steps, listed in order. */
function DataRules({rules}:{rules:DataRule[]}){
  return <div className="lib-table-wrap"><table className="lib-table lib-rules">
    <thead><tr><th scope="col">Data</th><th scope="col">How it is drawn</th><th scope="col">Basis</th></tr></thead>
    <tbody>{rules.map((rule,index)=><tr key={index}>
      <th scope="row">{(Array.isArray(rule.field)?rule.field:[rule.field]).map((name,at)=><Fragment key={at}>{at?', ':''}<code>{name}</code></Fragment>)}</th>
      <td>{Array.isArray(rule.rule)?<ol className="lib-steps lib-rule-steps">{rule.rule.map((step,at)=><li key={at}>{step}</li>)}</ol>:rule.rule}</td>
      <td><strong>{BASES[rule.basis]||rule.basis}</strong>{rule.basis!=='parameter'&&<Evidence evidence={rule.evidence}/>}</td>
    </tr>)}</tbody>
  </table></div>;
}

function source(url:string){
  try{const parsed=new URL(url);return `${parsed.hostname.replace(/^www\./,'')}${parsed.pathname.replace(/\/$/,'')}`}catch{return url}
}

/** The source that defines the problem: its author-year citation and title, linked, and its relation to the
 * instance. */
function DefinedBy({definition}:{definition:LibraryDefinition}){
  return <p className="lib-defined-by"><strong>Defined by</strong>{' '}
    {definition.url?<>{definition.citation&&<>{definition.citation}, </>}<a href={definition.url} target="_blank" rel="noreferrer">
      {definition.title||definition.url}<ArrowUpRight size={13} aria-hidden="true"/></a>. </>:null}
    <span className="lib-muted">{definition.relation_label}</span></p>;
}

/** A paper as a reference: authors and year, title, venue, linked by its DOI. */
function Reference({reference}:{reference:LibraryReference}){
  const authors=reference.authors.length>1?`${reference.authors.slice(0,-1).join(', ')} and ${reference.authors[reference.authors.length-1]}`:reference.authors[0];
  return <span className="lib-reference">{authors} ({reference.year}). <a href={reference.url} target="_blank" rel="noreferrer">{reference.title}
    <ArrowUpRight size={13} aria-hidden="true"/></a>. <cite>{reference.venue}</cite>.</span>;
}

/** Whether the formulation carries its LaTeX (from `library typeset`) for every part the model block shows. */
function typeset(formulation:Formulation){
  return Boolean(formulation.objective?.latex)&&formulation.constraints.every(constraint=>constraint.rows?.length)
    &&formulation.variables.every(variable=>variable.symbol&&variable.domain);
}

type Katex=ReturnType<typeof useKatex>;

/** The model in mathematical notation: the objective, each constraint family with its index domain, the domains. */
function ModelBlock({formulation,katex,heads}:{formulation:Formulation;katex:Katex;heads:Map<string,boolean>}){
  const {objective,variables,constraints}=formulation;
  const sense=objective!.sense.toLowerCase().startsWith('max')?'\\max':'\\min';
  const side=(forall?:string|null,name?:string,notes:string[]=[])=><div className="lib-model-side">
    {forall&&<TexPhrase katex={katex} tex={`\\forall\\, ${forall}`}/>}
    {name&&<small><code>{name}</code>{notes.map(note=><span key={note}> · <TexText katex={katex} text={note}/></span>)}</small>}
  </div>;
  return <div className="lib-model-block" role="group" aria-label="Model">
    <div className="lib-model-row">
      <span className="lib-model-label"><Tex katex={katex} tex={sense} inline/></span>
      <div className="lib-model-expr"><Tex katex={katex} tex={objective!.latex!} variables={heads}/></div>
      {side()}
    </div>
    {constraints.map((constraint,index)=><div className="lib-model-row" key={constraint.name}>
      <span className="lib-model-label">{index===0&&<Tex katex={katex} tex={'\\text{s.t.}'} inline/>}</span>
      <div className="lib-model-expr">{constraint.rows!.map((row,line)=><div key={line}><Tex katex={katex} tex={row} variables={heads}/></div>)}</div>
      {side(constraint.forall,constraint.name,constraint.condition?[constraint.condition]:constraint.optional?['optional']:[])}
    </div>)}
    {variables.map((variable,index)=><div className={`lib-model-row${index===0?' lib-model-domains':''}`} key={variable.name}>
      <span className="lib-model-label"/>
      <div className="lib-model-expr"><Tex katex={katex} tex={variable.domain!} variables={heads}/></div>
      {side(variable.forall)}
    </div>)}
  </div>;
}

/** The model as the generator builds it, its variables, its sets and parameters, how the data are drawn, the sources. */
function FormulationBody({entry,formulation}:{entry:LibraryEntry;formulation:Formulation}){
  const {objective,variables,constraints,data,sources}=formulation;
  const katex=useKatex();
  const math=typeset(formulation);
  const heads=variableHeads(variables.map(variable=>variable.symbol));
  const symbols=math?formulation.symbols||[]:[];
  const rules=formulation.data_rules||[];
  return <>
    <section className="lib-model" aria-label="Model">
      {math?<><ModelBlock formulation={formulation} katex={katex} heads={heads}/>
        <p className="lib-model-key"><span className="lib-var">x</span>Decision variables</p></>
        :objective&&<p className="lib-objective"><span>{objective.sense}</span><code>{objective.expression}</code></p>}
    </section>
    {variables.length>0&&<section className="lib-block" aria-labelledby="variables-title">
      <h3 id="variables-title">Variables</h3>
      <div className="lib-table-wrap"><table className="lib-table">
        <thead><tr><th scope="col">Variable</th><th scope="col">Type</th><th scope="col">Meaning</th></tr></thead>
        <tbody>{variables.map((variable,index)=><tr key={index}>
          <th scope="row">{math?<Tex katex={katex} tex={variable.symbol!} inline variables={heads}/>:<code>{indexed(variable.name,variable.indices)}</code>}</th>
          <td>{variable.type}</td><td>{variable.description}</td>
        </tr>)}</tbody>
      </table></div>
    </section>}
    {symbols.length>0&&<section className="lib-block" aria-labelledby="symbols-title">
      <h3 id="symbols-title">Sets and parameters</h3>
      <div className="lib-table-wrap"><table className="lib-table lib-symbols">
        <thead><tr><th scope="col">Symbol</th><th scope="col">Meaning</th><th scope="col">Data field</th></tr></thead>
        <tbody>{symbols.map((item,index)=><tr key={index}>
          <th scope="row"><Tex katex={katex} tex={item.symbol} inline/></th>
          <td>{item.meaning}</td><td>{item.field?<FieldName name={item.field}/>:'derived'}</td>
        </tr>)}</tbody>
      </table></div>
    </section>}
    {!math&&constraints.length>0&&<section className="lib-block" aria-labelledby="constraints-title">
      <h3 id="constraints-title">Constraints</h3>
      <div className="lib-table-wrap"><table className="lib-table">
        <thead><tr><th scope="col">Constraint</th><th scope="col">Expression</th></tr></thead>
        <tbody>{constraints.map((constraint,index)=><tr key={index}>
          <th scope="row"><code>{constraint.name}</code>
            {(constraint.indices?.length||constraint.optional)&&<small>
              {constraint.indices?.length?`for each ${constraint.indices.join(', ')}`:''}
              {constraint.indices?.length&&constraint.optional?' · ':''}{constraint.optional?'optional':''}</small>}</th>
          <td><code className="lib-expression">{constraint.expression}</code></td>
        </tr>)}</tbody>
      </table></div>
    </section>}
    {(rules.length>0||data)&&<section className="lib-block" aria-labelledby="data-title">
      <h3 id="data-title">Instance data</h3>
      {rules.length>0?<DataRules rules={rules}/>:<Recipe text={data!}/>}
    </section>}
    {sources.length>0&&<section className="lib-block" aria-labelledby="sources-title">
      <h3 id="sources-title">Sources</h3>
      <ul className="lib-sources">{sources.map(url=><li key={url}>{url===entry.reference?.url?<Reference reference={entry.reference}/>
        :<a href={url} target="_blank" rel="noreferrer">{source(url)}<ArrowUpRight size={13} aria-hidden="true"/></a>}
        {url===entry.definition?.url&&<span className="lib-source-role"> defines the problem</span>}</li>)}</ul>
    </section>}
  </>;
}

/** The page of one entry: its title and source, description, formulation, scale, download with the generate
 * command, parameters, the fields of its data.json, and, folded, its solution format with the command that checks a
 * solution. ``bundleUrl`` is the generator folder to download, ``patternsUrl`` its nonzero patterns,
 * ``collection`` the collection the entry belongs to, whose file format each seed writes. */
export function EntryView({entry,bundleUrl,patternsUrl,collection}:{entry:LibraryEntry;bundleUrl:string;patternsUrl:string|null;
  collection?:LibraryCollection}){
  const patterns=usePatterns(patternsUrl);
  const katex=useKatex();
  const [chosen,setChosen]=useState<{family:string;values:Values;factor?:number}|null>(null);
  useEffect(()=>{document.title=`${entry.title} · OPTLIB`},[entry]);
  const values=chosen?.family===entry.family?chosen.values:defaultValues(entry);
  const factor=chosen?.family===entry.family?chosen.factor??null:null;
  const setValues=(next:Values)=>setChosen({family:entry.family,values:next});
  const setScaled=(next:Values,scale:number)=>setChosen({family:entry.family,values:next,factor:scale});
  const adjustable=entry.parameters.filter(parameter=>parameter.adjustable).length;
  const dataFields=entry.data_fields||[];
  const heads=variableHeads((entry.formulation?.variables||[]).map(variable=>variable.symbol));
  return <>
    <header className="lib-entry-head">
      <h1>{entry.title}</h1>
      <p className="lib-tags"><span>{classLabel(entry.problem_class)}</span>
        {entry.level&&<span><LevelTag level={entry.level}/></span>}
        {sourceOf(entry)&&<span><SourceLink entry={entry}/></span>}
        <span><code>{entry.family}</code></span></p>
      {entry.definition&&<DefinedBy definition={entry.definition}/>}
      {entry.level&&<p className="lib-level-note"><strong>{entry.level.name}.</strong> {entry.level.meaning}
        {entry.level.reason&&<> {entry.level.reason}</>}</p>}
    </header>

    <section className="lib-block" aria-labelledby="description-title">
      <h2 id="description-title">Description</h2>
      <p className="lib-description"><TexText katex={katex} text={entry.summary||entry.problem||''} variables={heads}/></p>
    </section>

    {entry.formulation&&<Fold id="formulation" title="Formulation" note="the model and how the data are drawn">
      <FormulationBody entry={entry} formulation={entry.formulation}/>
    </Fold>}

    {entry.scale&&<section className="lib-block" aria-labelledby="scale-title">
      <h2 id="scale-title">Scale</h2>
      <ScaleControl entry={entry} values={values} factor={factor} onScale={setScaled} patterns={patterns}/>
    </section>}

    <section className="lib-block" aria-labelledby="generate-title">
      <h2 id="generate-title">Generate instances</h2>
      <p className="lib-download">Download <a href={bundleUrl} download><Download size={14} aria-hidden="true"/>{entry.family}.zip</a>,
        which contains <code>generate.py</code> and the generator (version <code>{entry.version}</code>). Unpack it and run
        this command in the folder:</p>
      <CodeBlock code={makeCommand(entry,values,undefined,factor)} label="COMMAND"/>
      <p className="lib-note">{collection&&<>Each seed gives <FileNames collection={collection} last=" and "/>. </>}The
        generator requires Python 3.10 or later and the packages it imports. The command <code>python generate.py --describe</code>
        lists its parameters.</p>
    </section>

    <Fold id="parameters" title="Parameters" note={`${adjustable} adjustable`}>
      <ParameterControls entry={entry} values={values} onChange={(name,value)=>setValues({...values,[name]:value})}/>
    </Fold>

    {dataFields.length>0&&<Fold id="data-fields" title="Data fields" note={`${dataFields.length} fields of data.json`}>
      <p className="lib-prose lib-fields-intro">Each seed's <a className="lib-file-link"
        href={sitePath(formatPath('data-json'))}><code>data.json</code></a> holds these fields.</p>
      <FieldTable fields={dataFields} label="Data fields"/>
    </Fold>}

    {(entry.solution_fields?.length||entry.checker)&&<Fold id="checking" title="Checking a solution"
      note={entry.checker?'solution format and checker':'solution format'}>
      <CheckingBody entry={entry}/>
    </Fold>}

    <p className="lib-provenance">The OPTLIB workflow wrote and validated this generator.{entry.validation.evaluation?.agree?' Its model agrees with independently written models on new seeds.':''}</p>
  </>;
}

export default function LibraryEntryPage({path}:{path:string}){
  const {index,error}=useLibrary();
  const {collection,family}=libraryRoute(path)||{};
  const entry=index?.entries.find(item=>item.collection===collection&&item.family===family);
  const record=index?.collections.find(item=>item.id===collection);
  if(error)return <section className="site-container lib-page"><p className="lib-muted">The library could not be loaded.</p></section>;
  if(!index)return <section className="site-container lib-page"><p className="lib-muted">Loading the problem…</p></section>;
  if(!entry)return <section className="site-container lib-page"><h1>No such problem</h1><p>There is no problem at this address. <a
    href={sitePath(record?collectionPath(record.id):'/library')}>{record?`Browse the ${record.acronym} collection`:'Browse the library'}</a>.</p></section>;
  return <article className="site-container lib-page lib-entry">
    <nav className="lib-breadcrumb" aria-label="Breadcrumb"><a href={sitePath('/library')}>Library</a><span aria-hidden="true">/</span>
      <a href={sitePath(collectionPath(entry.collection))} title={record?.title}>{record?.acronym||entry.collection}</a>
      <span aria-hidden="true">/</span><span>{entry.family}</span></nav>
    <EntryView entry={entry} bundleUrl={sitePath(entry.files.bundle)} patternsUrl={entry.files.patterns?sitePath(`/${entry.files.patterns}`):null}
      collection={record}/>
  </article>;
}
