import {ArrowUpRight} from 'lucide-react';
import {DEVELOPERS} from '../../lib/developers';
import '../library/Library.css';

/** The people who build OPTLIB (lib/developers.ts): each one's name, linked to the homepage when it is set, the
 * institution, linked to its site, and the email when it is set. */
export default function Developers(){
  return <div className="site-container lib-page">
    <header className="lib-intro"><h1>Developers</h1></header>
    <ul className="lib-people" aria-label="Developers">{DEVELOPERS.map(person=><li key={person.name}>
      <strong>{person.homepage?<a href={person.homepage} target="_blank" rel="noreferrer">{person.name}
        <ArrowUpRight size={14} aria-hidden="true"/></a>:person.name}</strong>
      <span><a href={person.institution.url} target="_blank" rel="noreferrer">{person.institution.name}</a></span>
      {person.email&&<a href={`mailto:${person.email}`}>{person.email}</a>}
    </li>)}</ul>
  </div>;
}
