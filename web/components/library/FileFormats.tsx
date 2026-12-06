import type {ReactNode} from 'react';
import {ArrowUpRight} from 'lucide-react';
import {sitePath} from '../../lib/site-path';
import {formatPath,type ModelFormatId} from '../../lib/library';
import {CodeBlock} from '../product/SiteChrome';
import {useActiveSection} from './Contents';
import {CONTRIBUTE_PROMPT,REQUEST_ISSUE} from '../../lib/contribute';
import {Tex,useKatex} from './Tex';
import './Library.css';

/** Pages that document each model format in detail. */
export const FORMAT_REFERENCES={
  mps:'https://lpsolve.sourceforge.net/5.5/mps-format.htm',
  qps:'https://doi.org/10.25561/95240',
  'dat-s':'https://plato.asu.edu/ftp/sdpa_format.txt',
};

/** The files of a seed and a solution: each file's section, the collections that write it, and its format. */
const FILES:{anchor:string;name:string;collections:string;format:string}[]=[
  {anchor:'data-json',name:'data.json',collections:'All',format:'JSON'},
  {anchor:'mps',name:'model.mps',collections:'MILP',format:'MPS'},
  {anchor:'qps',name:'model.qps',collections:'Convex QP, Nonconvex QP, MIQP, QUBO',format:'QPS'},
  {anchor:'dat-s',name:'model.dat-s',collections:'SDP',format:'SDPA sparse'},
  {anchor:'solution-json',name:'solution.json',collections:'All',format:'JSON'},
];

/** The options of generate.py. */
const OPTIONS:[string,string][]=[
  ['--describe','Prints the problem, its parameters with their defaults and ranges, the sizes each scale factor gives, and the fields of data.json and of a solution.'],
  ['--seeds 1-10','Sets the seeds as a range, a list such as 3,7,9, or a combination such as 1-5,10. Each seed gives one instance. The default is 1-5.'],
  ['--scale F','Multiplies the default of every size parameter by F, up to 1024. Integer sizes are rounded.'],
  ['--set NAME=VALUE','Sets one parameter and can be repeated. It applies after --scale. The value must lie in the parameter\'s range, except that a size parameter can exceed its maximum.'],
  ['--out DIR','Sets the output folder. The default is instances.'],
  ['--format data|model','Writes only data.json, or only the model file. The default writes both.'],
  ['--check INSTANCE SOLUTION','Checks a solution, as described under solution.json below.'],
  ['--list','Lists the problems in the repository.'],
];

/** A link to the page that documents a format in detail, opened in a new tab. */
function Reference({href,children}:{href:string;children:ReactNode}){
  return <p className="lib-format-ref"><a href={href} target="_blank" rel="noreferrer">{children}
    <ArrowUpRight size={13} aria-hidden="true"/></a></p>;
}

function Section({id,title,children}:{id:string;title:string;children:ReactNode}){
  return <section className="lib-block lib-format" id={id} aria-labelledby={`${id}-title`}>
    <h2 id={`${id}-title`}><code>{title}</code></h2>
    {children}
  </section>;
}

const REPOSITORY='https://github.com/optlib-org/optlib';


/** The contents of Usage, beside the page and its model format pages, which count as part of File formats. */
const USAGE_TOC:{label:string;href:string;formats?:boolean}[]=[
  {label:'Generate instances',href:'/usage#generate'},
  {label:'File formats',href:'/usage#files',formats:true},
  {label:'Add instances',href:'/usage#customize'},
  {label:'AI agents',href:'/usage#agents'},
];

const USAGE_SECTIONS=USAGE_TOC.map(item=>item.href.split('#')[1]);

/** The contents column: the section in view is marked as it scrolls by; on a model format page, File formats. */
function UsageContents({current}:{current?:ModelFormatId}){
  const active=useActiveSection(current?[]:USAGE_SECTIONS);
  return <nav className="lib-toc" aria-label="Usage contents"><ul>{USAGE_TOC.map(item=><li key={item.href}>
    <a href={sitePath(item.href)} aria-current={current?(item.formats?'page':undefined)
      :item.href.endsWith(`#${active}`)?'true':undefined}>{item.label}</a></li>)}</ul></nav>;
}

/** How to use the library: generate instances, the files each seed gets (a file's section id is the anchor
 * library/collections.json gives it), and how to check a solution. */
export default function FileFormats(){
  return <div className="site-container lib-page lib-formats lib-with-toc">
    <UsageContents/>
    <div className="lib-main">
    <header className="lib-intro">
      <h1>Usage</h1>
      <p>The generator of each problem produces instances of any size, and its checker tests solutions against the
        rules of the problem.</p>
    </header>

    <section className="lib-block" id="generate" aria-labelledby="generate-title">
      <h2 id="generate-title">Generate instances</h2>
      <p className="lib-prose">A generator is Python code that draws the instance data from a seed and builds the model
        from the data. The script <code>generate.py</code> runs it and writes one folder per instance.</p>
      <h3>One problem</h3>
      <p className="lib-prose">Open the problem's page in the <a href={sitePath('/library')}>library</a> and download
        {' '}<code>&lt;family&gt;.zip</code>. The unpacked folder contains <code>generate.py</code>, the generator, its
        checker and its metadata. Run the commands in that folder:</p>
      <CodeBlock label="PROBLEM FOLDER" code={'python generate.py --describe\npython generate.py --seeds 1-10\npython generate.py --scale 4 --seeds 1-10 --out instances/'}/>
      <h3>Every problem</h3>
      <p className="lib-prose">Clone the <a href={REPOSITORY} target="_blank" rel="noreferrer">repository</a> and run
        {' '}<code>library/generate.py</code> with the problem as the first argument. A problem is named by its family,
        as in <code>&lt;family&gt;.zip</code>, or by <code>family/version</code> for an older version. If a family name
        exists in two collections, add the collection, as in <code>milp/&lt;family&gt;</code>. The
        option <code>--list</code> prints every problem.</p>
      <CodeBlock label="REPOSITORY" code={`git clone ${REPOSITORY}.git\ncd optlib\npython library/generate.py --list\npython library/generate.py air05 --describe\npython library/generate.py air05 --scale 4 --seeds 1-10 --out instances/`}/>
      <h3>Options</h3>
      <div className="lib-table-wrap"><table className="lib-table" aria-label="Options">
        <thead><tr><th scope="col">Option</th><th scope="col">What it does</th></tr></thead>
        <tbody>{OPTIONS.map(([option,effect])=><tr key={option}><td><code>{option}</code></td><td>{effect}</td></tr>)}</tbody>
      </table></div>
      <p className="lib-prose">Without <code>--scale</code> or <code>--set</code>, a generator uses its defaults, which
        give a small instance that is not quick to solve. The same seed and parameters always give the same instance.</p>
      <h3>Requirements</h3>
      <p className="lib-prose"><code>generate.py</code> requires Python 3.10 or later and the packages the generator
        imports. Every generator outside the SDP collection builds its model with PySCIPOpt, and some generators and
        checkers use NumPy. The following command installs the packages for every problem:</p>
      <CodeBlock code="pip install pyscipopt numpy"/>
      <h3>Output</h3>
      <p className="lib-prose">Each seed gets a folder <code>&lt;out&gt;/&lt;family&gt;/seed_&lt;N&gt;/</code> with the
        instance data, the model file and <code>instance.json</code>. The files are described below.</p>
      <CodeBlock label="OUTPUT" code={'instances/air05/\n├── seed_1/\n│   ├── data.json\n│   ├── instance.json\n│   └── model.mps\n└── seed_2/\n    ├── data.json\n    ├── instance.json\n    └── model.mps'}/>
    </section>

    <h2 className="lib-files-title" id="files">File formats</h2>
    <p className="lib-prose">A seed's folder holds the instance data, <code>data.json</code>, and the model file. The model
      files follow standard formats that solvers read. Each file name in the table links to the description of its
      format.</p>
    <div className="lib-table-wrap"><table className="lib-table" aria-label="File formats">
      <thead><tr><th scope="col">File</th><th scope="col">Collections</th><th scope="col">Format</th></tr></thead>
      <tbody>{FILES.map(file=><tr key={file.anchor}>
        <th scope="row"><a className="lib-file-link" href={sitePath(formatPath(file.anchor))}><code>{file.name}</code></a></th>
        <td>{file.collections}</td><td>{file.format}</td>
      </tr>)}</tbody>
    </table></div>

    <Section id="data-json" title="data.json">
      <p className="lib-prose">Each instance has one JSON object, whose keys are the problem's data fields. The problem's
        page lists these fields under Data fields and gives the meaning, units and index order of each value. The
        command <code>python generate.py --describe</code> also lists them. Indexed data are lists, and sparse data are
        objects with string keys.</p>
      <p className="lib-prose">Most instances also contain <code>feasibility_witness</code>, a feasible solution built
        into the instance. It proves that the instance is feasible and is usually not optimal. In the MILP and QP
        collections it maps names of variables in the model file to values. It sets every integer variable and may omit
        continuous ones. In the SDP collection it is stated in the problem's own terms. The witness is not one of the
        data fields. Remove it before giving the data to a method under test.</p>
      <p className="lib-prose">Next to <code>data.json</code>, <code>instance.json</code> records the problem, the version
        of its generator, the seed, the scale factor and the parameter values.</p>
    </Section>

    <section className="lib-block lib-format" id="solution-json" aria-labelledby="solution-json-title">
      <h2 id="solution-json-title"><code>solution.json</code></h2>
      <p className="lib-prose">A solution is one JSON object, <code>solution.json</code>, whose keys are the problem's
        solution fields. Each problem's page lists these fields under Checking a solution, and <code>--describe</code>
        {' '}prints them. The values are the problem's decisions, not the model's variables. For example, a solution of
        the airline crew pairing problem air05 is <code>{'{"pairing_selected": [0, 1, 0, …]}'}</code>, with one value per
        candidate pairing.</p>
      <p className="lib-prose">Every problem's download contains <code>problem_checker.py</code>, which reads the instance
        data and a solution and checks the problem's own rules without the model. Give <code>--check</code> a seed's
        folder or its <code>data.json</code>, followed by the solution file:</p>
      <CodeBlock code={'python generate.py --check instances/air05/seed_1 solution.json\n\n# in the repository\npython library/generate.py air05 --check instances/air05/seed_1 solution.json'} label="COMMAND"/>
      <p className="lib-prose lib-format-after">It prints Feasible with the solution's objective value, or Infeasible with
        up to 20 requirements that the solution violates. The exit status is 0 for a feasible solution and 1
        otherwise.</p>
    </section>

    <section className="lib-block" id="customize" aria-labelledby="customize-title">
      <h2 id="customize-title">Add instances</h2>
      <p className="lib-prose">The AI workflow that wrote the library's generators can write one for a problem outside
        the library. The <a href={sitePath('/workflow')}>Customize</a> pages describe the workflow and explain how to
        run it.</p>
      <p className="lib-prose lib-format-after">A coding agent such as Claude Code or Codex can run the workflow on your
        machine and submit the new problem to the library. Give the agent the following instruction, together with the
        description of the problem and the paper that states it:</p>
      <CodeBlock label="INSTRUCTION FOR YOUR AGENT" code={CONTRIBUTE_PROMPT}/>
      <p className="lib-prose lib-format-after">The agent opens a pull request with the new problem, which is checked and
        reviewed before it joins the library. A problem can also be requested through
        a <a href={REQUEST_ISSUE} target="_blank" rel="noreferrer">GitHub
        issue</a> with its description and sources. The maintainers run approved requests.</p>
    </section>

    <section className="lib-block" id="agents" aria-labelledby="agents-title">
      <h2 id="agents-title">AI agents</h2>
      <p className="lib-prose">The repository includes two skills for AI coding agents:</p>
      <ul className="lib-steps lib-bullets">
        <li><a href={`${REPOSITORY}/blob/main/skills/optlib/SKILL.md`} target="_blank" rel="noreferrer"><code>optlib</code></a>:
          using the library</li>
        <li><a href={`${REPOSITORY}/blob/main/skills/optlib-workflow/SKILL.md`} target="_blank"
          rel="noreferrer"><code>optlib-workflow</code></a>: running the AI workflow</li>
      </ul>
      <p className="lib-prose">The following commands install both in Claude Code:</p>
      <CodeBlock label="CLAUDE CODE" code={'/plugin marketplace add optlib-org/optlib\n/plugin install optlib@optlib'}/>
      <p className="lib-prose lib-format-after">Agents that read the <a href="https://agentskills.io" target="_blank"
        rel="noreferrer">Agent Skills</a> format, such as Codex, load the skills once the folders in <code><a
        href={`${REPOSITORY}/tree/main/skills`} target="_blank" rel="noreferrer">skills</a></code> of the repository are
        copied to <code>~/.agents/skills/</code>.</p>
    </section>
    </div>
  </div>;
}

type Katex=ReturnType<typeof useKatex>;

/** One line of the problem a model file states: the sense or s.t. before it, its formula, and the parts of the file
 * that hold it; `domains` marks the first line of the variables' domains. */
type ProblemLine={label?:string;tex:string;parts:string;domains?:boolean};

/** The optimization problem a model file states, laid out as a problem's formulation, with the parts of the file
 * beside each line. */
function Problem({katex,lines}:{katex:Katex;lines:ProblemLine[]}){
  return <div className="lib-model"><div className="lib-model-block" role="group" aria-label="Optimization problem">
    {lines.map(line=><div className={`lib-model-row${line.domains?' lib-model-domains':''}`} key={line.tex}>
      <span className="lib-model-label">{line.label&&<Tex katex={katex} tex={line.label} inline/>}</span>
      <div className="lib-model-expr"><Tex katex={katex} tex={line.tex}/></div>
      <div className="lib-model-side"><small>{line.parts}</small></div>
    </div>)}
  </div></div>;
}

/** Inline mathematics in a format page's prose. */
const inline=(katex:Katex)=>(tex:string)=><Tex katex={katex} tex={tex} inline/>;

const SENSE='\\min \\text{ or } \\max';
const ROWS:ProblemLine={label:'\\text{s.t.}',tex:'b^{\\mathrm{L}} \\le A x \\le b^{\\mathrm{U}}',parts:'ROWS, COLUMNS, RHS, RANGES'};
const BOUNDS:ProblemLine={tex:'x^{\\mathrm{L}} \\le x \\le x^{\\mathrm{U}}',parts:'BOUNDS',domains:true};

/** The model files a generator writes, in their standard formats: one page each, at the path formatPath gives the
 * anchor that library/collections.json gives the file. Each page states the problem the file holds and where the file
 * holds each part of it. */
const MODEL_PAGES:Record<ModelFormatId,{file:string;body:(katex:Katex)=>ReactNode;reference:ReactNode}>={
  mps:{file:'model.mps',body:katex=>{const m=inline(katex);return <>
    <p className="lib-prose">The file holds the model of a mixed-integer linear program in MPS format, the standard text
      format for linear and mixed-integer programs. It uses free MPS, in which fields are separated by spaces and
      names can be longer than eight characters. The model is the following problem.</p>
    <Problem katex={katex} lines={[
      {label:SENSE,tex:'c^\\top x + c_0',parts:'OBJSENSE, COLUMNS, RHS'},
      ROWS,
      BOUNDS,
      {tex:'x_j \\in \\mathbb{Z}, \\quad j \\in J',parts:'MARKER lines, BV'},
    ]}/>
    <p className="lib-prose lib-format-after">The vector {m('x \\in \\mathbb{R}^n')} holds the variables, one per
      column. Inequalities between vectors hold entry by entry, and a bound can be infinite. After comment lines that
      start with <code>*</code>, the file has the sections NAME, OBJSENSE, ROWS, COLUMNS, RHS, BOUNDS and ENDATA, with
      RANGES for constraints bounded on both sides. Rows and columns carry the names of the generator's model.</p>
    <p className="lib-prose">OBJSENSE gives the sense, MIN or MAX. ROWS names the objective row, of type N, and the
      {' '}{m('m')} constraint rows, each of type E, L or G. COLUMNS lists the nonzero coefficients of each
      column {m('j')}: its entry in the objective row is {m('c_j')}, and its entry in row {m('i')} is {m('A_{ij}')}. RHS
      gives the right-hand side {m('b_i')} of row {m('i')}, which is 0 when the row has no entry. A row of type E
      has {m('b^{\\mathrm{L}}_i = b^{\\mathrm{U}}_i = b_i')}, a row of type L
      has {m('b^{\\mathrm{L}}_i = -\\infty')} and {m('b^{\\mathrm{U}}_i = b_i')}, and a row of type G
      has {m('b^{\\mathrm{L}}_i = b_i')} and {m('b^{\\mathrm{U}}_i = +\\infty')}. An entry {m('R_i')} in RANGES gives a
      row of type L the lower side {m('b^{\\mathrm{L}}_i = b_i - |R_i|')} and a row of type G the upper
      side {m('b^{\\mathrm{U}}_i = b_i + |R_i|')}. The right-hand side of the objective row is {m('-c_0')}, so
      {' '}<code>RHS Obj -417</code> adds 417 to the objective.</p>
    <p className="lib-prose">A column without an entry in BOUNDS has {m('x^{\\mathrm{L}}_j = 0')} and
      {' '}{m('x^{\\mathrm{U}}_j = +\\infty')}. The bound type LO sets {m('x^{\\mathrm{L}}_j')}, UP
      sets {m('x^{\\mathrm{U}}_j')} and FX sets both to one value. MI sets {m('x^{\\mathrm{L}}_j = -\\infty')}, PL
      sets {m('x^{\\mathrm{U}}_j = +\\infty')} and FR makes the column free. The integer columns form the
      set {m('J')} and lie between MARKER lines with INTORG and INTEND. A binary column has the bound type BV, which
      puts {m('j')} in {m('J')} with {m('x^{\\mathrm{L}}_j = 0')} and {m('x^{\\mathrm{U}}_j = 1')}.</p>
  </>},reference:<Reference href={FORMAT_REFERENCES.mps}>The MPS format, section by section, with fixed and free MPS and every
    bound type</Reference>},
  qps:{file:'model.qps',body:katex=>{const m=inline(katex);return <>
    <p className="lib-prose">The file holds the model of a quadratic program in QPS format, which extends MPS with a
      QUADOBJ section after BOUNDS for the quadratic part of the objective. The model is the following problem.</p>
    <Problem katex={katex} lines={[
      {label:SENSE,tex:'\\tfrac{1}{2}\\, x^\\top Q x + c^\\top x + c_0',parts:'OBJSENSE, QUADOBJ, COLUMNS, RHS'},
      ROWS,
      BOUNDS,
      {tex:'x_j \\in \\mathbb{Z}, \\quad j \\in J',parts:'MARKER lines'},
    ]}/>
    <p className="lib-prose lib-format-after">The matrix {m('Q')} is symmetric. Each line of QUADOBJ gives one nonzero
      entry {m('Q_{ij}')} on or below the diagonal as two column names and a value, and {m('Q_{ji} = Q_{ij}')}. The
      quadratic term is
      {' '}{m('\\tfrac{1}{2}\\, x^\\top Q x = \\tfrac{1}{2} \\sum_j Q_{jj} x_j^2 + \\sum_{i > j} Q_{ij} x_i x_j')}, so a
      diagonal entry is twice the coefficient of {m('x_j^2')}, and an off-diagonal entry is the coefficient
      of {m('x_i x_j')}.</p>
    <p className="lib-prose">The other sections follow <a href={sitePath(formatPath('mps'))}>MPS</a> and
      give {m('c')}, {m('c_0')}, {m('A')}, the bounds and {m('J')} in the same way. Every variable's bounds are written
      out in BOUNDS. Integer and binary columns lie between MARKER lines, and a binary column has the bounds 0 and 1.</p>
    <p className="lib-prose">{m('Q')} is positive semidefinite in the Convex QP collection and can be indefinite in the
      others. In the Convex QP and Nonconvex QP collections every variable is continuous and {m('J')} is empty. In the
      MIQP collection {m('J')} holds the integer and binary columns. In the QUBO collection every column is binary and
      the file has no constraint rows.</p>
  </>},reference:<Reference href={FORMAT_REFERENCES.qps}>Maros and Mészáros (1997), A repository of convex quadratic
    programming problems: the report that defines QPS</Reference>},
  'dat-s':{file:'model.dat-s',body:katex=>{const m=inline(katex);return <>
    <p className="lib-prose">The file holds the model of a semidefinite program in SDPA sparse format, the format of the
      SDPLIB test set. It states the model in SDPA's dual form.</p>
    <Problem katex={katex} lines={[
      {label:'\\max',tex:'\\langle F_0, Y \\rangle',parts:'matrix 0'},
      {label:'\\text{s.t.}',tex:'\\langle F_i, Y \\rangle = c_i, \\quad i = 1, \\dots, m',parts:'vector c, matrices 1 to m'},
      {tex:'Y = \\operatorname{diag}(Y_1, \\dots, Y_K) \\succeq 0',parts:'block sizes',domains:true},
    ]}/>
    <p className="lib-prose lib-format-after">Here
      {' '}{m('\\langle A, B \\rangle = \\operatorname{tr}(A^\\top B) = \\sum_{r,s} A_{rs} B_{rs}')}. The
      matrices {m('F_0, \\dots, F_m')} are symmetric and have the same blocks as {m('Y')}. The matrix {m('Y')} has one
      block {m('Y_k')} of size {m('n_k')} for each matrix variable larger than {m('1 \\times 1')}, in order. When the
      model has scalar variables, {m('1 \\times 1')} matrix variables or slacks of inequality constraints, a final
      block {m('Y_K')}, which is diagonal, holds them as its diagonal entries. Its size is written as the negative
      number {m('-n_K')}, and {m('Y \\succeq 0')} makes these entries nonnegative.</p>
    <p className="lib-prose">The file opens with two comment lines that start with <code>"</code>. The second gives the
      model's objective as {m('\\sigma \\langle F_0, Y \\rangle + d')} with a sign {m('\\sigma')} and a
      constant {m('d')}. The sign is 1 for a maximization. For a minimization it is −1, and {m('F_0')} holds the
      negated objective. Next come {m('m')}, the number of blocks {m('K')}, the block
      sizes {m('n_1, \\dots, n_K')} and the vector {m('c')}. Each remaining line gives one nonzero entry as matrix
      number {m('i')} (0 for {m('F_0')}), block {m('k')}, row, column and value. Only entries on or above the diagonal
      are listed. Since {m('\\langle F_i, Y \\rangle')} counts an off-diagonal entry twice, a
      term {m('\\alpha X_{rs}')} of the model with {m('r \\ne s')} appears as the entry {m('\\alpha / 2')}.</p>
  </>},reference:<Reference href={FORMAT_REFERENCES['dat-s']}>The SDPA sparse format, with an example</Reference>},
};

/** The page of one model format, below the Usage page. */
export function ModelFormat({format}:{format:ModelFormatId}){
  const page=MODEL_PAGES[format];
  const katex=useKatex();
  return <div className="site-container lib-page lib-formats lib-with-toc">
    <UsageContents current={format}/>
    <div className="lib-main">
    <nav className="lib-breadcrumb" aria-label="Breadcrumb"><a href={sitePath('/usage')}>Usage</a><span>/</span>
      <span>{page.file}</span></nav>
    <section className="lib-format" id={format} aria-labelledby={`${format}-title`}>
      <header className="lib-intro"><h1 id={`${format}-title`}><code>{page.file}</code></h1></header>
      {page.body(katex)}
      {page.reference}
    </section>
    </div>
  </div>;
}
