'use client';

import {useEffect,useId,useRef,type ReactNode} from 'react';
import {motion,useInView,useScroll,useSpring,useTransform} from 'motion/react';
import {ActionLink} from './ui';

export function LandingHero(){
  const lead=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    let cancelled=false,frame=0;
    // Prepare font metrics and a painted layer before starting the entrance.
    // No fixed delay: the next two frames separate preparation from playback.
    const start=()=>{if(cancelled)return;frame=requestAnimationFrame(()=>{
      frame=requestAnimationFrame(()=>{if(!cancelled&&lead.current)lead.current.dataset.entered='true';});
    });};
    void (document.fonts?.ready??Promise.resolve()).then(start,start);
    return()=>{cancelled=true;cancelAnimationFrame(frame);};
  },[]);
  return <div className="hero-intro">
      <noscript><style>{'.landing-lead{animation:hero-lead-enter .8s cubic-bezier(.2,.8,.2,1) both}'}</style></noscript>
      <div ref={lead} className="landing-lead">
        <h1>Hire a choreographer. <span>Give your business a better rhythm.</span></h1>
        <p>An AI front desk that brings every enquiry, quote and booking into harmony.</p>
        <div className="hero-actions"><ActionLink href="/demo">Start the demo</ActionLink></div>
      </div>
  </div>;
}

export function ScrollReveal({children,className='',as='div',travel=56}:{children:ReactNode;className?:string;as?:'div'|'article';travel?:number}){
  const target=useRef<HTMLElement|null>(null);
  const {scrollYProgress}=useScroll({target,offset:['start 0.96','start 0.52']});
  const progress=useSpring(scrollYProgress,{stiffness:160,damping:30});
  const y=useTransform(progress,[0,1],[travel,0]);
  const opacity=useTransform(progress,[0,.75,1],[.32,1,1]);
  const scale=useTransform(progress,[0,1],[.975,1]);
  const Element=as==='article'?motion.article:motion.div;
  return <Element ref={node=>{target.current=node;}} className={className} style={{y,opacity,scale}}>{children}</Element>;
}

export function ProductReveal({children}:{children:ReactNode}){
  return <motion.div className="product-reveal" initial={{opacity:.35,y:48,scale:.975}} whileInView={{opacity:1,y:0,scale:1}} viewport={{once:true,amount:.12}} transition={{duration:.85,ease:[.16,1,.3,1]}}>{children}</motion.div>;
}

const mainSparkle = 'M22 10c2.8 11.5 7.5 16.2 19 19-11.5 2.8-16.2 7.5-19 19C19.2 36.5 14.5 31.8 3 29c11.5-2.8 16.2-7.5 19-19Z';
const upperSparkle = 'M43 2c1.3 5.5 3.5 7.7 9 9-5.5 1.3-7.7 3.5-9 9-1.3-5.5-3.5-7.7-9-9 5.5-1.3 7.7-3.5 9-9Z';
const lowerSparkle = 'M47 29c.9 3.7 2.3 5.1 6 6-3.7.9-5.1 2.3-6 6-.9-3.7-2.3-5.1-6-6 3.7-.9 5.1-2.3 6-6Z';

export function LandingMcpSparkle() {
  const id = useId();
  const target = useRef<SVGSVGElement>(null);
  const inView = useInView(target, {amount: .3});
  return <svg ref={target} aria-hidden="true" className="landing-mcp-sparkle" data-in-view={inView || undefined} viewBox="0 0 56 52">
    <defs>
      <linearGradient id={`${id}-blue`} x1="0" y1="0" x2=".9" y2="1">
        <stop stopColor="var(--blue-200)"/>
        <stop offset=".44" stopColor="var(--blue-700)"/>
        <stop offset="1" stopColor="var(--blue-800)"/>
      </linearGradient>
      <linearGradient id={`${id}-red`} x1="0" y1="0" x2=".85" y2="1">
        <stop stopColor="var(--red-100)"/>
        <stop offset=".56" stopColor="var(--red-700)"/>
        <stop offset="1" stopColor="var(--red-700)"/>
      </linearGradient>
      <linearGradient id={`${id}-reflection`} x1="0" y1="0" x2="1" y2="0">
        <stop stopColor="white" stopOpacity="0"/>
        <stop offset=".46" stopColor="white" stopOpacity=".96"/>
        <stop offset=".66" stopColor="white" stopOpacity=".62"/>
        <stop offset="1" stopColor="white" stopOpacity="0"/>
      </linearGradient>
      <clipPath id={`${id}-lens`}><path d={mainSparkle}/></clipPath>
    </defs>
    <g className="landing-mcp-sparkle-lens">
      <path className="landing-mcp-sparkle-halo" d={mainSparkle} fill="var(--blue-700)"/>
      <path d={mainSparkle} fill={`url(#${id}-blue)`} stroke="white" strokeWidth=".8" strokeLinejoin="round"/>
      <path d="M8 29c7-2.1 11.8-7 14-14" fill="none" stroke="white" strokeOpacity=".88" strokeWidth="1.4" strokeLinecap="round"/>
      <g clipPath={`url(#${id}-lens)`}>
        <path className="landing-mcp-sparkle-reflection" d="M-5 49 19 8h17L12 49Z" fill={`url(#${id}-reflection)`}/>
      </g>
    </g>
    <g className="landing-mcp-sparkle-satellite red">
      <path className="landing-mcp-sparkle-halo" d={upperSparkle} fill="var(--red-700)"/>
      <path d={upperSparkle} fill={`url(#${id}-red)`} stroke="white" strokeWidth=".8" strokeLinejoin="round"/>
      <path d="M37 11c3-1.1 4.8-2.8 6-6" fill="none" stroke="white" strokeOpacity=".88" strokeLinecap="round"/>
    </g>
    <path className="landing-mcp-sparkle-satellite blue" d={lowerSparkle} fill="var(--blue-700)" stroke="white" strokeWidth=".7"/>
  </svg>;
}
