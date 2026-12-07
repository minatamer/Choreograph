import {AppHeader,Wordmark,ActionLink} from '@/components/ui';
import {BusinessStatistics} from '@/components/business-statistics';
import {LandingHero,LandingMcpSparkle,ProductReveal,ScrollReveal} from '@/components/landing-motion';
import {HeroSchedule} from '@/components/hero-schedule';
import {HeroCollage} from '@/components/hero-collage';
import {HeroScrollCue} from '@/components/hero-scroll-cue';
import {WorkflowSteps} from '@/components/workflow-steps';
import {Suspense} from 'react';
import {connection} from 'next/server';
import {configuredMcpResources} from '@/lib/mcp-oauth';
import {LandingJuniperInfo} from '@/components/landing-juniper-info';
import {McpLandingDemo} from '@/components/mcp-landing-demo';
import './landing-hero.css';
import './landing-sections.css';

export default function Landing(){return <main id="main" className="landing">
  <HeroCollage/>
  <section className="landing-hero" id="idea">
    <div className="hero-canvas">
      <AppHeader><nav className="landing-nav" aria-label="Main navigation"><ActionLink href="/demo">Try demo</ActionLink></nav></AppHeader>
      <LandingHero/>
      <HeroScrollCue/>
    </div>
  </section>
  <section id="flow" className="landing-flow">
    <ScrollReveal className="flow-heading"><span className="eyebrow blue-text">How it works</span><h2>From enquiry to booking</h2></ScrollReveal>
    <WorkflowSteps/>
    <ProductReveal><HeroSchedule/></ProductReveal>
  </section>
  <BusinessStatistics/>
  <Suspense fallback={null}><LandingMcp/></Suspense>
  <footer className="landing-footer"><Wordmark/></footer>
</main>;}

async function LandingMcp(){
  await connection();
  const {customer,relay}=configuredMcpResources(
    process.env.CHOREOGRAPH_MCP_RESOURCE,process.env.CHOREOGRAPH_ORIGIN,process.env.CHOREOGRAPH_MCP_RELAY_ENDPOINT,
  );
  const endpoint=relay??customer;
  if(!endpoint)return null;
  return <section id="mcp" className="landing-mcp" aria-labelledby="landing-mcp-title">
    <ScrollReveal className="landing-section-intro landing-mcp-story">
      <span className="eyebrow blue-text">Tools</span>
      <h2 id="landing-mcp-title">
        Try out the demo{' '}
        <span className="landing-mcp-heading-end">with <span className="landing-mcp-accent"><LandingMcpSparkle/>MCP</span></span>
      </h2>
      <p>In the <LandingJuniperInfo/> demo, ask your agent about services, get a quote, or find an opening. Give your agent booking access to reserve a time from chat.</p>
    </ScrollReveal>
    <McpLandingDemo endpoint={endpoint}/>
  </section>;
}
