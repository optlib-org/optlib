import {useEffect,useState} from 'react';

type Katex=typeof import('katex').default;
let loading:Promise<Katex>|null=null;

/** KaTeX and its stylesheet, loaded once, on the first page that shows a formula. */
function loadKatex(){
  loading??=Promise.all([import('katex'),import('katex/dist/katex.min.css')]).then(([module])=>module.default);
  return loading;
}

export function useKatex(){
  const [katex,setKatex]=useState<Katex|null>(null);
  useEffect(()=>{
    let live=true;
    loadKatex().then(loaded=>{if(live)setKatex(()=>loaded)}).catch(()=>{});
    return ()=>{live=false};
  },[]);
  return katex;
}

/** Commands whose braced argument is text or a name, not a product of variables. */
const ARGUMENT_COMMANDS=new Set(['text','textit','textbf','textrm','textsf','texttt','mathit','mathrm','mathbf','mathsf',
  'mathtt','mathbb','mathcal','mathfrak','boldsymbol','operatorname','mbox','begin','end']);
const INDEX_RUN=/^[i-np-z]+$/; // letters written together as one subscript (x_{ij}, x_{ikl})

/** Where a braced argument that starts at or after `index` ends, or `index` when none follows. */
function argumentEnd(tex:string,index:number){
  let probe=index;
  while(tex[probe]===' ')probe++;
  if(tex[probe]!=='{')return index;
  for(let depth=0;probe<tex.length;probe++){
    if(tex[probe]==='\\'){probe++;continue}
    if(tex[probe]==='{')depth++;
    else if(tex[probe]==='}'&&--depth===0)return probe+1;
  }
  return tex.length;
}

/** A multi-letter name set upright; an underscore's depth is smashed so the name's subscript sits at its height. */
function upright(name:string){
  return name.includes('\\_')?`\\smash[b]{\\text{${name}}}`:`\\text{${name}}`;
}

/**
 * Words and multi-letter names written as bare letters, which KaTeX would set as a product of italic variables: a
 * run of two or more letters in the formula, and in a sub- or superscript group a run of four or more or of letters
 * that are not index letters. A run followed by parentheses becomes an \operatorname, a name with a sub- or superscript
 * (bare or \mathit) upright text, and the rest \text, with the words and spaces after it as one phrase. The library's
 * typeset check (instance_factory/formulation.py, bare_words and word_names) rejects the same runs.
 */
export function wrapWords(tex:string){
  let out='';
  const scripts:boolean[]=[];
  for(let index=0;index<tex.length;){
    const char=tex[index];
    if(char==='\\'){
      const match=/^\\([A-Za-z]+)\*?/.exec(tex.slice(index));
      const end=!match?index+2:ARGUMENT_COMMANDS.has(match[1])?argumentEnd(tex,index+match[0].length):index+match[0].length;
      const name=match&&match[1]==='mathit'?/^\\mathit\s*\{([^]*)\}$/.exec(tex.slice(index,end)):null;
      out+=name&&name[1].replace(/[^A-Za-z]/g,'').length>1?upright(name[1]):tex.slice(index,end);index=end;continue;
    }
    if(char==='{')scripts.push(index>0&&'_^'.includes(tex[index-1])||Boolean(scripts.at(-1)));
    if(char==='}')scripts.pop();
    if(!/[A-Za-z]/.test(char)||index>0&&'_^'.includes(tex[index-1])){out+=char;index++;continue}
    const run=/^[A-Za-z]+/.exec(tex.slice(index))![0];
    const script=Boolean(scripts.at(-1));
    if(run.length<2||run.length<4&&script&&INDEX_RUN.test(run)){out+=run;index+=run.length;continue}
    // A word called with parentheses is a function; one carrying a sub- or superscript outside a script is a name.
    const next=tex[index+run.length];
    if(next==='('){out+=`\\operatorname{${run}}`;index+=run.length;continue}
    if(script){out+=`\\text{${run}}`;index+=run.length;continue}
    if(next==='_'||next==='^'){out+=upright(run);index+=run.length;continue}
    const phrase=/^[A-Za-z]+(?: +(?:[A-Za-z]{2,}|[A-Za-z](?= +[A-Za-z]{2,})))*/.exec(tex.slice(index))![0];
    const end=index+phrase.length;
    // Math mode drops spaces, so a phrase keeps the space that separates it from a symbol, not from an operator.
    const before=tex[index-1]===' '&&/[A-Za-z0-9)\]}]$/.test(out.trimEnd())?' ':'';
    const after=tex[end]===' '&&/^[A-Za-z0-9\\]/.test(tex.slice(end).trimStart())?' ':'';
    out+=`\\text{${before}${phrase}${after}}`;index=end;
  }
  return out;
}

const GREEK=new Set(['alpha','beta','gamma','delta','epsilon','varepsilon','zeta','eta','theta','vartheta','iota','kappa',
  'lambda','mu','nu','xi','pi','varpi','rho','sigma','tau','upsilon','phi','varphi','chi','psi','omega','Gamma','Delta',
  'Theta','Lambda','Xi','Pi','Sigma','Upsilon','Phi','Psi','Omega']);
const DECORATIONS=new Set(['mathcal','mathbb','mathbf','mathscr','boldsymbol','bar','hat','tilde','overline','underline','check',
  'mathit','mathrm','text','textrm','textit']);
type Token={token:string;start:number;end:number;script:boolean};

/** The symbols of a formula, as instance_factory/formulation.py reads them: lone letters, Greek letters, and decorated
 * symbols or names with their argument; `script` marks those inside a sub- or superscript. */
function tokens(tex:string):Token[]{
  const found:Token[]=[];
  const scripts:boolean[]=[];
  for(let index=0;index<tex.length;){
    const char=tex[index];
    const script=Boolean(scripts.at(-1));
    if(char==='\\'){
      const match=/^\\([A-Za-z]+)\*?/.exec(tex.slice(index));
      if(!match){index+=2;continue}
      let end=index+match[0].length;
      if(GREEK.has(match[1]))found.push({token:tex.slice(index,end),start:index,end,script});
      else if(DECORATIONS.has(match[1])){end=argumentEnd(tex,end);found.push({token:tex.slice(index,end),start:index,end,script})}
      else if(ARGUMENT_COMMANDS.has(match[1]))end=argumentEnd(tex,end);
      index=end;continue;
    }
    if(char==='{')scripts.push(index>0&&'_^'.includes(tex[index-1])||script);
    else if(char==='}')scripts.pop();
    else if(/[A-Za-z]/.test(char)){
      const run=/^[A-Za-z]+/.exec(tex.slice(index))![0];
      const afterScript=index>0&&'_^'.includes(tex[index-1]);
      if(run.length===1||afterScript){found.push({token:char,start:index,end:index+1,script:script||afterScript});index++;continue}
      index+=run.length;continue;
    }
    index++;
  }
  return found;
}

/** The symbol a variable family's LaTeX names: x of x_{i,t}. */
export function symbolHead(tex:string){return tokens(tex.trim())[0]?.token??null}

/** Decision variables marked for their color: each head of `variables` outside a script, carrying a sub- or superscript
 * when its family is indexed. */
export function markVariables(tex:string,variables:Map<string,boolean>){
  let out='',last=0;
  for(const {token,start,end,script} of tokens(tex)){
    const indexed=variables.get(token);
    if(script||indexed===undefined||indexed&&!'_^'.includes(tex[end]??''))continue;
    out+=tex.slice(last,start)+`\\htmlClass{lib-var}{${token}}`;last=end;
  }
  return out+tex.slice(last);
}

/** The variable heads of a formulation, each with whether its family is indexed. */
export function variableHeads(symbols:(string|null|undefined)[]){
  const heads=new Map<string,boolean>();
  for(const symbol of symbols){
    const head=symbol&&symbolHead(symbol);
    if(head)heads.set(head,'_^'.includes(symbol!.trim()[head.length]??''));
  }
  return heads;
}

/** One formula, at display size and left-aligned; the LaTeX source shows until KaTeX has loaded. */
export function Tex({katex,tex,inline=false,variables}:{katex:Katex|null;tex:string;inline?:boolean;variables?:Map<string,boolean>}){
  if(!katex)return <code className="lib-tex-source">{tex}</code>;
  const words=variables?markVariables(wrapWords(tex),variables):wrapWords(tex);
  const html=katex.renderToString(inline?words:`\\displaystyle ${words}`,{throwOnError:false,strict:'ignore',
    output:'htmlAndMathml',trust:context=>context.command==='\\htmlClass'});
  return <span className="lib-tex" dangerouslySetInnerHTML={{__html:html}}/>;
}

/** LaTeX cut at its top-level \text{...} phrases: [math, words, math, ...]; braces inside the phrases stay. */
export function phrases(tex:string):string[]{
  const parts:string[]=[];
  let depth=0,start=0;
  for(let index=0;index<tex.length;index++){
    const char=tex[index];
    if(char==='\\'&&depth===0&&tex.startsWith('\\text{',index)){
      let level=1,end=index+6;
      for(;end<tex.length&&level;end++){
        if(tex[end]==='\\'){end++;continue}
        if(tex[end]==='{')level++;
        else if(tex[end]==='}')level--;
      }
      if(level)break;
      parts.push(tex.slice(start,index),tex.slice(index+6,end-1));
      start=end;index=end-1;
    }else if(char==='\\'){index++}
    else if(char==='{')depth++;
    else if(char==='}')depth--;
  }
  parts.push(tex.slice(start));
  return parts;
}

/** A formula whose top-level words render as text, so a long qualifier wraps with the line. */
export function TexPhrase({katex,tex}:{katex:Katex|null;tex:string}){
  return <span className="lib-tex-phrase">{phrases(wrapWords(tex)).map((part,index)=>index%2
    ?<span key={index} className="lib-tex-words">{part.replace(/\\([_{}%&#$ ])/g,'$1')}</span>
    :part.trim()&&<Tex key={index} katex={katex} tex={part} inline/>)}</span>;
}

/** Words with formulas between $ signs, as a constraint family's condition is written; unmatched $ leaves plain text. */
export function TexText({katex,text,variables}:{katex:Katex|null;text:string;variables?:Map<string,boolean>}){
  const parts=text.split('$');
  if(parts.length%2===0)return <>{text}</>;
  return <>{parts.map((part,index)=>index%2?<Tex key={index} katex={katex} tex={part} inline variables={variables}/>:part)}</>;
}
