import {useEffect,useMemo,useState} from 'react';
import type {ReactNode} from 'react';
import {Search} from 'lucide-react';
import {sitePath} from '../../lib/site-path';
import {classLabel,entriesOf,useLibrary} from '../../lib/library';
import type {CollectionFormulation,CollectionFormulationRow,LibraryCollection,LibraryEntry} from '../../lib/library';
import {CollectionNav,EntryTable,FileLink} from './LibraryParts';
import {Tex,TexPhrase,TexText,useKatex} from './Tex';
import './Library.css';

const initial=(key:string)=>()=>{try{return new URLSearchParams(window.location.search).get(key)||'all'}catch{return 'all'}};
/** The level filter's value of an entry: its level's name in lower case, or 'unrated'. */
const levelKey=(entry:LibraryEntry)=>entry.level?entry.level.name.toLowerCase():'unrated';

/** What a collection is: the number of its problems and the files each seed writes, with what each holds, each name
 * linked to its format. */
function CollectionFacts({collection}:{collection:LibraryCollection}){
  return <dl className="lib-collection-facts">
    <div><dt>Problems</dt><dd>{collection.count}</dd></div>
    <div><dt>File format</dt><dd><ul className="lib-collection-files">{collection.files.map(file=><li key={file.name}>
      <FileLink file={file}/>{' '}<span>{file.description}</span></li>)}</ul></dd></div>
  </dl>;
}

/** The form of a collection's problems in mathematical notation, set as a problem page sets its model: the objective
 * to minimize with the condition on its data, the constraints, and the domains of the variables below a rule, each
 * with its index range beside it; then the note on the symbols. */
function CollectionModel({formulation}:{formulation:CollectionFormulation}){
  const katex=useKatex();
  const side=(content?:ReactNode)=><div className="lib-model-side">{content}</div>;
  const row=(item:CollectionFormulationRow,label:ReactNode,key:string,className='lib-model-row')=><div className={className} key={key}>
    <span className="lib-model-label">{label}</span>
    <div className="lib-model-expr"><Tex katex={katex} tex={item.latex}/></div>
    {side(item.forall&&<TexPhrase katex={katex} tex={`\\forall\\, ${item.forall}`}/>)}
  </div>;
  return <section className="lib-model lib-collection-model" aria-label="Formulation">
    <div className="lib-model-block">
      <div className="lib-model-row">
        <span className="lib-model-label"><Tex katex={katex} tex={'\\min'} inline/></span>
        <div className="lib-model-expr"><Tex katex={katex} tex={formulation.objective}/></div>
        {side(formulation.condition&&<Tex katex={katex} tex={formulation.condition} inline/>)}
      </div>
      {formulation.constraints.map((item,index)=>row(item,index===0&&<Tex katex={katex} tex={'\\text{s.t.}'} inline/>,`constraint-${index}`))}
      {formulation.domains.map((item,index)=>row(item,null,`domain-${index}`,`lib-model-row${index===0?' lib-model-domains':''}`))}
    </div>
    <p className="lib-muted">{formulation.note&&<><TexText katex={katex} text={formulation.note}/>{' '}</>}
      A problem that maximizes its objective takes this form with the objective negated.</p>
  </section>;
}

/** The problems of a collection (``/library/<collection>``), or of every collection (``/library``): a link to each
 * collection, then the problems with class and level filters (also ``?class=`` and ``?level=`` in the address) and a
 * search. A collection's page states the form of its problems, in words and as a formulation, and its file format. */
export default function LibraryCatalog({collection}:{collection?:string}){
  const {index,error}=useLibrary();
  const [query,setQuery]=useState('');
  const [group,setGroup]=useState<string>(initial('class'));
  const [level,setLevel]=useState<string>(initial('level'));
  const record=index?.collections.find(item=>item.id===collection);
  useEffect(()=>{if(record)document.title=`${record.title} · OPTLIB`},[record]);
  const entries=useMemo(()=>index?entriesOf(index,collection):[],[index,collection]);
  const classes=useMemo(()=>[...new Set(entries.map(entry=>entry.problem_class||'other'))].sort((a,b)=>classLabel(a).localeCompare(classLabel(b))),[entries]);
  const levels=useMemo(()=>{
    const seen=new Map<string,{key:string;label:string;meaning:string;rank:number}>();
    for(const entry of entries)if(!seen.has(levelKey(entry)))seen.set(levelKey(entry),entry.level
      ?{key:levelKey(entry),label:entry.level.name,meaning:entry.level.meaning,rank:entry.level.rank}
      :{key:'unrated',label:'Not rated',meaning:'',rank:9});
    return [...seen.values()].sort((a,b)=>a.rank-b.rank);
  },[entries]);
  if(error)return <div className="site-container lib-page"><p className="lib-muted">The library could not be loaded.</p></div>;
  if(!index)return <div className="site-container lib-page"><p className="lib-muted">Loading the library…</p></div>;
  if(collection&&!record)return <div className="site-container lib-page"><h1>No such collection</h1>
    <p>There is no collection at this address. <a href={sitePath('/library')}>Browse the library</a>.</p></div>;
  const words=query.trim().toLowerCase();
  const shown=entries.filter(entry=>(group==='all'||(entry.problem_class||'other')===group)
    &&(level==='all'||levelKey(entry)===level)
    &&(!words||`${entry.title} ${entry.family} ${entry.miplib_instance||''} ${entry.summary||''}`.toLowerCase().includes(words)));
  const collections=index.collections.length;
  return <div className="site-container lib-page">
    <CollectionNav index={index} current={collection}/>
    <header className="lib-intro">
      {record?<><h1>{record.title}</h1><p>{record.form}</p></>
        :<><h1>Problems</h1><p>{entries.length} {entries.length===1?'problem':'problems'} in {collections} {collections===1?'collection':'collections'}.
          Each problem page presents the formulation and the generator.</p></>}
    </header>
    {record?.formulation&&<CollectionModel formulation={record.formulation}/>}
    {record&&<CollectionFacts collection={record}/>}
    {entries.length>0&&<>
      <div className="lib-filters">
        <label className="lib-select"><span>Class</span>
          <select value={group} onChange={event=>setGroup(event.target.value)}>
            <option value="all">All classes ({entries.length})</option>
            {classes.map(item=><option key={item} value={item}>{classLabel(item)} ({entries.filter(entry=>(entry.problem_class||'other')===item).length})</option>)}
          </select>
        </label>
        <label className="lib-select"><span>Level</span>
          <select value={level} onChange={event=>setLevel(event.target.value)}
            title={levels.find(item=>item.key===level)?.meaning||'How the data of a problem are generated'}>
            <option value="all">All levels ({entries.length})</option>
            {levels.map(item=><option key={item.key} value={item.key} title={item.meaning}>{item.label} ({entries.filter(entry=>levelKey(entry)===item.key).length})</option>)}
          </select>
        </label>
        <label className="lib-search"><Search size={15} aria-hidden="true"/><span className="lib-visually-hidden">Search problems</span>
          <input type="search" placeholder="Search problems" value={query} onChange={event=>setQuery(event.target.value)}/></label>
        <span className="lib-count" role="status">{shown.length} of {entries.length}</span>
      </div>
      {shown.length?<EntryTable entries={shown} collections={record?undefined:index.collections}/>
        :<p className="lib-muted">No problems match these filters.</p>}
    </>}
  </div>;
}
