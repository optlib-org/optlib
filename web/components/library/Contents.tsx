import {useEffect,useState} from 'react';

/** The section the reader is in: the last of the given ids whose element has reached the top of the window, below the
 * header, or the last one once the page is scrolled to its end. */
export function useActiveSection(ids:string[],offset=120){
  const [active,setActive]=useState<string|undefined>(ids[0]);
  const key=ids.join(' ');
  useEffect(()=>{
    let frame=0;
    const update=()=>{
      frame=0;
      let current=ids[0];
      for(const id of ids){
        const element=document.getElementById(id);
        if(element&&element.getBoundingClientRect().top<=offset)current=id;
      }
      if(window.innerHeight+window.scrollY>=document.documentElement.scrollHeight-2)current=ids[ids.length-1];
      setActive(current);
    };
    const schedule=()=>{if(!frame)frame=requestAnimationFrame(update)};
    update();
    window.addEventListener('scroll',schedule,{passive:true});
    window.addEventListener('resize',schedule);
    return()=>{
      window.removeEventListener('scroll',schedule);
      window.removeEventListener('resize',schedule);
      if(frame)cancelAnimationFrame(frame);
    };
    // The ids are compared by their joined text, so a new array with the same ids keeps the listener.
  },[key,offset]);
  return active;
}
