// Layered "strata" lines for hero backgrounds: one shared undulation keeps them nearly parallel.
export const strata=Array.from({length:22},(_,layer)=>{
  const points=Array.from({length:27},(_,step)=>{const x=-60+step*60;return [x,-10+layer*30+Math.sin(x/330+.6)*28+Math.sin(x/150+layer*.45)*(3+layer*.55)]});
  let d=`M${points[0][0]} ${points[0][1].toFixed(1)}`;
  for(let index=0;index<points.length-1;index++){
    const [p0,p1,p2,p3]=[points[Math.max(0,index-1)],points[index],points[index+1],points[Math.min(points.length-1,index+2)]];
    d+=`C${(p1[0]+(p2[0]-p0[0])/6).toFixed(1)} ${(p1[1]+(p2[1]-p0[1])/6).toFixed(1)} ${(p2[0]-(p3[0]-p1[0])/6).toFixed(1)} ${(p2[1]-(p3[1]-p1[1])/6).toFixed(1)} ${p2[0]} ${p2[1].toFixed(1)}`;
  }
  return d;
});
