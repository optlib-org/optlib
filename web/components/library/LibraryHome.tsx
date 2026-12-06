import {ArrowRight} from 'lucide-react';
import {sitePath} from '../../lib/site-path';
import {RELEASE,STAGE,VERSION} from '../../lib/version';
import {CodeBlock} from '../product/SiteChrome';
import {classLabel,classesOf,collectionPath,entriesOf,entryPath,levelCounts,useLibrary} from '../../lib/library';
import type {LibraryCollection,LibraryEntry,LibraryIndex,LibraryLevel} from '../../lib/library';
import {FileNames,LevelTag} from './LibraryParts';
import AddInstances from './AddInstances';
import './Library.css';

/** The reference for OPTLIB, as CITATION.cff states it. */
const CITATION=`@software{optlib,
  author  = {Li, Hongpei and Xiong, Zikai},
  title   = {{OPTLIB}: A Library of Instance Generators for Real-World Optimization Problems},
  year    = {2026},
  version = {${VERSION}-${STAGE}},
  url     = {https://optlib.org}
}`;

/** The three levels: where the data of a problem's instances come from. */
const LEVEL_ROWS:(LibraryLevel&{example:string})[]=[
  {rank:1,name:'Scenario',meaning:'Instances are built from a simulated application, following its rules.',reason:null,
    example:'Flights run between airports. Pairings are built under the duty rules, and costs come from the pay rules.'},
  {rank:2,name:'Synthetic',meaning:'Instances are drawn from a random model or a mathematical construction.',reason:null,
    example:'Flights and costs are random. Every pairing still follows the duty rules.'},
  {rank:3,name:'Imitation',meaning:'Instances copy the structure and statistics of an existing instance, or the problem has no available source.',reason:null,
    example:'Pairings are made of random flight legs, without airports or times.'},
];

/** One row of the collections table: the collection's name and abbreviation, its numbers of problems and classes,
 * its number of problems at each level (each linking to the collection filtered by that level), and its files. */
function CollectionRow({index,collection}:{index:LibraryIndex;collection:LibraryCollection}){
  const entries=entriesOf(index,collection.id);
  const levels=levelCounts(entries);
  return <tr>
    <th scope="row"><a href={sitePath(collectionPath(collection.id))}>{collection.title} ({collection.acronym})</a></th>
    <td className="lib-center">{collection.count}</td>
    <td className="lib-center">{classesOf(entries).size}</td>
    {LEVEL_ROWS.map(row=>{const level=levels.find(item=>item.name===row.name);
      return <td key={row.name} className="lib-center">{level?.count?<a href={sitePath(`${collectionPath(collection.id)}?level=${row.name.toLowerCase()}`)}
        title={row.meaning} aria-label={`${level.count} ${row.name}`}>{level.count}</a>:'–'}</td>})}
    <td><FileNames collection={collection}/></td>
  </tr>;
}

export default function LibraryHome(){
  const {index,error}=useLibrary();
  const entries=index?.entries||[];
  const groups=new Map<string,LibraryEntry[]>();
  for(const entry of entries)groups.set(entry.problem_class||'other',[...(groups.get(entry.problem_class||'other')||[]),entry]);
  const classes=[...groups.keys()].sort((first,second)=>groups.get(second)!.length-groups.get(first)!.length||classLabel(first).localeCompare(classLabel(second)));
  return <div className="site-container lib-page lib-home">
    <header className="lib-intro">
      <div className="lib-title"><h1>OPTLIB</h1><span className="lib-release" title="Release">{RELEASE}</span></div>
      <p>OPTLIB is a library of generators that automatically produce realistic instances of real-world optimization
        problems. The instances support the development and evaluation of optimization solvers and serve as benchmark
        datasets for AI agents.</p>
      <p>Each generator is written by an AI workflow that studies the application underlying a problem, simulates that
        application, and implements an instance generator. Every generator is validated before it is added to the
        library. Each problem page presents the formulation and the command that generates instances of a chosen size,
        and the <a href={sitePath('/usage')}>Usage</a> page explains how to use the library.</p>
      <AddInstances/>
    </header>

    {error?<p className="lib-muted">The library could not be loaded.</p>:!index?<p className="lib-muted">Loading the library…</p>:<>
      <section className="lib-block" aria-labelledby="collections-title">
        <h2 id="collections-title">Collections</h2>
        <div className="lib-table-wrap"><table className="lib-table lib-facts">
          <thead><tr><th scope="col" rowSpan={2}>Collection</th><th scope="col" rowSpan={2} className="lib-center">Problems</th>
            <th scope="col" rowSpan={2} className="lib-center">Classes</th><th scope="colgroup" colSpan={3} className="lib-center">Levels</th>
            <th scope="col" rowSpan={2}>File format</th></tr>
            <tr>{LEVEL_ROWS.map(row=><th key={row.name} scope="col" className="lib-center lib-facts-level">{row.name}</th>)}</tr></thead>
          <tbody>{index.collections.map(collection=><CollectionRow key={collection.id} index={index} collection={collection}/>)}</tbody>
        </table></div>
      </section>

      <section className="lib-block" aria-labelledby="levels-title">
        <h2 id="levels-title">Levels</h2>
        <p className="lib-prose">A problem's level describes how its instances are generated. Two questions determine it.</p>
        <ol className="lib-steps lib-level-questions">
          <li><strong>Are the composite objects valid?</strong> A composite object, such as a crew pairing, must meet the
            conditions that define it. The flights of a valid crew pairing connect in place and time and follow the duty
            rules. If the composite objects are not valid, or the problem has no available source, the level is
            Imitation.</li>
          <li><strong>Is the instance built from a simulated application?</strong> If so, the level is Scenario. If the
            instance comes from a random model or a mathematical construction, the level is Synthetic.</li>
        </ol>
        <div className="lib-table-wrap"><table className="lib-table lib-levels">
          <thead><tr><th scope="col">Level</th><th scope="col">How the instances are made</th>
            <th scope="col">Example: airline crew scheduling</th></tr></thead>
          <tbody>{LEVEL_ROWS.map(level=><tr key={level.rank}>
              <th scope="row"><LevelTag level={level}/></th>
              <td>{level.meaning}</td>
              <td>{level.example}</td>
            </tr>)}</tbody>
        </table></div>
      </section>

      {entries.length>0&&<section className="lib-block" aria-labelledby="classes-title">
        <h2 id="classes-title">Problems by class</h2>
        <div className="lib-table-wrap"><table className="lib-table lib-classes">
          <thead><tr><th scope="col">Class</th><th scope="col" className="lib-number">Problems</th><th scope="col">Examples</th></tr></thead>
          <tbody>{classes.map(group=><tr key={group}>
            <th scope="row"><a href={sitePath(`/library?class=${encodeURIComponent(group)}`)}>{classLabel(group)}</a></th>
            <td className="lib-number">{groups.get(group)!.length}</td>
            <td>{groups.get(group)!.slice().sort((first,second)=>first.title.localeCompare(second.title)).slice(0,3)
              .map((entry,at)=><span key={`${entry.collection}/${entry.family}`}>{at?'; ':''}<a href={sitePath(entryPath(entry))}>{entry.title}</a></span>)}</td>
          </tr>)}</tbody>
        </table></div>
        <p className="lib-more-link"><a href={sitePath('/library')}>All {entries.length} problems<ArrowRight size={15} aria-hidden="true"/></a></p>
      </section>}
    </>}

    <section className="lib-block" aria-labelledby="custom-title">
      <h2 id="custom-title">Generate instances with the AI workflow</h2>
      <p className="lib-prose">The workflow that wrote these generators can write one for a new optimization problem.
        The <a href={sitePath('/workflow')}>Customize</a> page describes the workflow and how to run it.</p>
    </section>

    <section className="lib-block" id="cite" aria-labelledby="cite-title">
      <h2 id="cite-title">How to cite</h2>
      <p className="lib-prose">The following BibTeX entry cites OPTLIB. The file <code>CITATION.cff</code> in
        the <a href="https://github.com/optlib-org/optlib" target="_blank" rel="noreferrer">repository</a> gives the same
        reference.</p>
      <CodeBlock label="BIBTEX" code={CITATION}/>
    </section>
  </div>;
}
