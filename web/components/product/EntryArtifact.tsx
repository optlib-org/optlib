import {useEffect,useState} from 'react';
import type {ReactNode} from 'react';
import {ArrowUpRight,FileCode2,Grid3x3} from 'lucide-react';
import {sitePath} from '../../lib/site-path';
import {entryPath,loadLibrary,patternAt} from '../../lib/library';
import type {LibraryEntry,MatrixPattern} from '../../lib/library';

/** One rendered line of an excerpt. `n` is the line number in the real file. */
export type CodeLine={n?:number;text:string;kind?:'gap'|'add'|'del'};
type Language='py'|'json'|'text';

const pythonToken=/(#.*$)|("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|\b(def|for|in|if|else|return|import|from|as|None|True|False)\b|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_]\w*)(?=\()/g;
const jsonToken=/("(?:[^"\\]|\\.)*")(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?)/g;

function highlight(text:string,language:Language):ReactNode[]{
  if(language==='text')return [text];
  const parts:ReactNode[]=[];
  const pattern=new RegExp(language==='py'?pythonToken:jsonToken);
  let last=0,match:RegExpExecArray|null;
  while((match=pattern.exec(text))){
    if(match.index>last)parts.push(text.slice(last,match.index));
    let kind:string;
    if(language==='py')kind=match[1]?'comment':match[2]?'string':match[3]?'keyword':match[4]?'number':'function';
    else kind=match[1]?(match[2]?'key':'string'):match[3]?'keyword':'number';
    if(language==='json'&&match[2]){parts.push(<span key={match.index} className="tok-key">{match[1]}</span>,match[2]);}
    else parts.push(<span key={match.index} className={`tok-${kind}`}>{match[0]}</span>);
    last=match.index+match[0].length;
  }
  if(last<text.length)parts.push(text.slice(last));
  return parts;
}

export function CodeView({lines,language,numbered=false,label}:{lines:CodeLine[];language:Language;numbered?:boolean;label?:string}){
  const diff=lines.some(line=>line.kind==='add'||line.kind==='del');
  return <pre className={`lp-code lang-${language}${numbered?' numbered':''}${diff?' diff':''}`} aria-label={label}><code>{lines.map((line,index)=>{
    const Line=line.kind==='add'?'ins':line.kind==='del'?'del':'span';
    return <Line key={index} className={`lp-code-line${line.kind?` is-${line.kind}`:''}`}>
      {numbered&&<span className="lp-code-number" aria-hidden="true">{line.kind==='gap'?'':line.n}</span>}
      {diff&&<span className="lp-code-sign" aria-hidden="true">{line.kind==='add'?'+':line.kind==='del'?'−':''}</span>}
      <span className="lp-code-text">{line.kind==='gap'?'⋯':highlight(line.text,language)}</span>{'\n'}
    </Line>;
  })}</code></pre>;
}

/** The library entry the workflow page shows: its generator, as the workflow wrote it, and its model. */
export const FEATURED='air05';

/** Lines of a generator that show its shape, with their numbers in the file: the two functions, the seeded random
 * generator, the first variable and constraint the model adds, and its objective. */
export function excerpt(code:string):CodeLine[]{
  const lines=code.split('\n');
  const find=(test:RegExp,from=0)=>{for(let index=Math.max(0,from);index<lines.length;index++)if(test.test(lines[index]))return index;return -1;};
  const generate=find(/^def generate_data\b/),build=find(/^def build_model\b/);
  const picks=[generate,find(/random\.Random\(|default_rng\(/,generate),build,find(/\baddVar\(/,build),find(/\baddCons\(/,build),
    find(/\bsetObjective\(/,build)].filter((index,position,all)=>index>=0&&all.indexOf(index)===position).sort((a,b)=>a-b);
  const shown:CodeLine[]=[];
  picks.forEach((index,position)=>{
    if(position>0&&index>picks[position-1]+1)shown.push({kind:'gap',text:''});
    shown.push({n:index+1,text:lines[index].replace(/\s+$/,'')});
  });
  return shown;
}

/** The binned nonzero pattern of a model, its longer side along the pane: ``tall`` for the narrow pane beside the code,
 * ``wide`` for a phone, where the pane sits below it. */
function MatrixPreview({pattern,orientation}:{pattern:MatrixPattern;orientation:'tall'|'wide'}){
  const {gridRows,gridColumns,cells}=pattern;
  const across=orientation==='wide'?gridColumns>=gridRows:gridColumns<gridRows;  // columns run left to right
  const width=across?gridColumns:gridRows,height=across?gridRows:gridColumns;
  const paths=['','','',''];
  for(let row=0;row<gridRows;row++){
    for(let column=0;column<gridColumns;){
      const level=Number(cells[row*gridColumns+column]);
      if(!level){column++;continue}
      const start=column;
      while(column<gridColumns&&Number(cells[row*gridColumns+column])===level)column++;
      paths[level-1]+=across?`M${start} ${row}h${column-start}v1h-${column-start}z`:`M${row} ${start}v${column-start}h1v-${column-start}z`;
    }
  }
  return <svg className={`lp-matrix lp-matrix-${orientation}`} viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none"
    shapeRendering="crispEdges" style={{aspectRatio:`${width}/${height}`}} aria-hidden="true">
    {paths.map((d,level)=>d&&<path key={level} d={d} className={`lp-matrix-level-${level}`}/>)}
  </svg>;
}

const number=new Intl.NumberFormat('en-US');

/** The featured library entry: an excerpt of its generator, the nonzero pattern of the model it builds at its
 * defaults, the model's size and the entry's level. */
export default function EntryArtifact(){
  const [entry,setEntry]=useState<LibraryEntry|null>(null);
  const [code,setCode]=useState<CodeLine[]>([]);
  const [pattern,setPattern]=useState<MatrixPattern|null>(null);
  useEffect(()=>{
    let live=true;
    loadLibrary().then(async index=>{
      const found=index.entries.find(item=>item.family===FEATURED);
      if(!found||!live)return;
      setEntry(found);
      const [text,steps]=await Promise.all([
        fetch(sitePath('/'+found.files.generator)).then(response=>response.ok?response.text():''),
        found.files.patterns?fetch(sitePath('/'+found.files.patterns)).then(response=>response.ok?response.json():{steps:[]}):{steps:[]}]);
      if(!live)return;
      setCode(excerpt(text));
      setPattern(patternAt(steps.steps||[],1)?.pattern||null);
    }).catch(()=>{});
    return()=>{live=false};
  },[]);
  return <figure className="lp-artifact" aria-label={`Library entry ${entry?.title||FEATURED}`}>
    <figcaption className="lp-artifact-bar">
      <span className="lp-artifact-title"><span className="lp-artifact-dot" aria-hidden="true"/>Library entry</span>
      {entry?<a className="lp-artifact-subtitle" href={sitePath(entryPath(entry))}>{entry.title} · {FEATURED}<ArrowUpRight size={13} aria-hidden="true"/></a>
        :<span className="lp-artifact-subtitle">{FEATURED}</span>}
    </figcaption>
    <div className="lp-artifact-body">
      <div className="lp-artifact-pane lp-artifact-code">
        <div className="lp-pane-label"><FileCode2 size={14} aria-hidden="true"/>generator.py</div>
        <CodeView lines={code} language="py" numbered label="Excerpt of generator.py"/>
      </div>
      <div className="lp-artifact-pane lp-artifact-matrix">
        <div className="lp-pane-label"><Grid3x3 size={14} aria-hidden="true"/>model.mps.gz</div>
        {pattern&&<div className="lp-matrix-frame" role="img" aria-label={`Nonzero pattern of the ${number.format(pattern.rows)} by ${number.format(pattern.columns)} constraint matrix at the defaults${pattern.order==='grouped'?', rows and columns grouped by kind':''}`}>
          <MatrixPreview pattern={pattern} orientation="tall"/>
          <MatrixPreview pattern={pattern} orientation="wide"/>
        </div>}
        {pattern&&<span className="lp-matrix-caption">{number.format(pattern.rows)} × {number.format(pattern.columns)}</span>}
      </div>
    </div>
    <dl className="lp-artifact-stats">
      <div><dt>Variables</dt><dd>{pattern?number.format(pattern.columns):'—'}</dd></div>
      <div><dt>Constraints</dt><dd>{pattern?number.format(pattern.rows):'—'}</dd></div>
      <div><dt>Nonzeros</dt><dd>{pattern?number.format(pattern.nonzeros):'—'}</dd></div>
      <div><dt>Level</dt><dd>{entry?.level?.name||'—'}</dd></div>
    </dl>
  </figure>;
}
