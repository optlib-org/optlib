/** The people who build OPTLIB and their institution. The Developers page links a name to its homepage and shows an
 * email only when they are set. */
export type Institution={name:string;url:string};
export type Developer={name:string;email:string;homepage:string;institution:Institution};

const IEMS:Institution={name:'IEMS, Northwestern University',url:'https://www.mccormick.northwestern.edu/industrial/'};

export const DEVELOPERS:Developer[]=[
  {name:'Hongpei Li',email:'hongpei.li@u.northwestern.edu',homepage:'https://hongpeili.github.io',institution:IEMS},
  {name:'Zikai Xiong',email:'zikai.xiong@northwestern.edu',homepage:'https://zikaixiong.github.io',institution:IEMS},
];
