import { ArrowRight, ArrowUpRight, BookOpenText, FileUp, LockKeyhole, MessageSquareText } from "lucide-react";
import Link from "next/link";
import { Brand } from "../components/brand";
import { disclaimer } from "../lib/api";
import { privacyHref, sampleHref, signInHref, workspacePath } from "../lib/routes";
import "./landing.css";

const steps = [
  { icon: FileUp, title: "Upload an agreement", description: "Bring a PDF or Word file. Scanned PDFs can be read with English or Hindi OCR when it’s enabled." },
  { icon: BookOpenText, title: "Read the clauses", description: "Compare the original with an explanation in English or Hindi. Follow each flag back to the wording that prompted it." },
  { icon: MessageSquareText, title: "Ask and export", description: "Ask about a term, check the cited page, or save a PDF with both languages and the evidence." },
];

export default function Landing() {
  return <div className="landing" id="top">
    <a className="skip-link" href="#main-content">Skip to content</a>
    <div className="public-utility"><div className="site-width">
      <span>Document guide / India</span>
      <Link href={signInHref} prefetch={false}>Sign in <ArrowUpRight size={13} aria-hidden="true" /></Link>
    </div></div>
    <header className="public-header"><div className="site-width public-nav-row">
      <Brand />
      <nav aria-label="About Legal Lite">
        <a href="#project">The project</a>
        <a href="#how-it-works">How it works</a>
        <a href="#privacy">Privacy</a>
      </nav>
      <Link className="button button--primary" href={workspacePath} prefetch={false}>Open workspace <ArrowUpRight size={15} aria-hidden="true" /></Link>
    </div></header>

    <main id="main-content" tabIndex={-1}>
      <section className="landing-hero" aria-labelledby="hero-title">
        <div className="site-width hero-layout">
          <div className="hero-copy">
            <p className="eyebrow accent-rule">Indian rental agreements</p>
            <h1 id="hero-title">Read between<br /> the legal lines.</h1>
            <p className="hero-lede">Understand what your rental agreement says, what it leaves out, and where to look before you sign.</p>
            <div className="hero-actions">
              <Link className="button button--paper" href={workspacePath} prefetch={false}>Open workspace <ArrowRight size={17} aria-hidden="true" /></Link>
              <Link className="button button--outline" href={sampleHref} prefetch={false}>Try a sample <ArrowUpRight size={16} aria-hidden="true" /></Link>
            </div>
            <p className="hero-note">The fictional sample doesn’t require an account.</p>
          </div>
          <AgreementIllustration />
        </div>
        <div className="site-width hero-index">
          <nav className="explore-strip" aria-label="Explore Legal Lite">
            <a href="#project"><span className="strip-index">01 / THE PROJECT</span><strong>See the wording</strong>
              <span>What a deposit clause can leave unsaid.</span><i><ArrowRight size={15} aria-hidden="true" /></i></a>
            <Link href={sampleHref} prefetch={false}><span className="strip-index">02 / THE DEMO</span><strong>Explore a sample review</strong>
              <span>Try the complete review with a fictional lease.</span><i><ArrowUpRight size={15} aria-hidden="true" /></i></Link>
            <a href="#privacy"><span className="strip-index">03 / PRIVACY</span><strong>Know what’s shared</strong>
              <span>How Legal Lite handles your agreement.</span><i><ArrowRight size={15} aria-hidden="true" /></i></a>
          </nav>
          <div className="hero-meta"><span>PDF &amp; DOCX</span><span>English &amp; <span lang="hi">हिन्दी</span></span><span>Page-linked evidence</span></div>
        </div>
      </section>

      <section id="project" className="site-width landing-section project-section" aria-labelledby="project-title">
        <div className="landing-section-copy">
          <p className="eyebrow accent-rule">01 / The project</p>
          <h2 id="project-title">The wording matters.</h2>
          <p>A refundable deposit is one thing. Knowing when you’ll get it back is another. Legal Lite keeps the agreement in view so you can check the details yourself.</p>
          <Link className="text-arrow" href={sampleHref} prefetch={false}>Open the sample review <ArrowUpRight size={16} aria-hidden="true" /></Link>
        </div>
        <figure className="evidence-card" aria-labelledby="evidence-title">
          <figcaption id="evidence-title"><span>Fictional agreement</span><span>§ 03 / P. 01</span></figcaption>
          <div className="evidence-body">
            <p className="eyebrow">Original wording</p>
            <blockquote>“The landlord will refund the balance after handover, minus unpaid rent and documented damage.”</blockquote>
            <div className="evidence-note"><span className="eyebrow">Question to ask</span><p>How long after handover will I get my deposit back?</p></div>
          </div>
        </figure>
      </section>

      <section id="how-it-works" className="landing-workflow" aria-labelledby="workflow-title">
        <div className="site-width landing-section">
          <p className="eyebrow accent-rule">02 / How it works</p>
          <h2 id="workflow-title">From file to review.</h2>
          <ol className="workflow-list">
            {steps.map(({ icon: Icon, title, description }, index) => <li key={title}>
              <div className="workflow-step"><span>0{index + 1}</span><Icon size={26} strokeWidth={1.55} aria-hidden="true" /></div>
              <h3>{title}</h3><p>{description}</p>
            </li>)}
          </ol>
          <Link className="button button--primary" href={workspacePath} prefetch={false}>Start a review <ArrowRight size={17} aria-hidden="true" /></Link>
        </div>
      </section>

      <section id="privacy" className="landing-privacy" aria-labelledby="privacy-title">
        <div className="site-width landing-section privacy-layout">
          <div className="landing-section-copy">
            <p className="eyebrow accent-rule">03 / Privacy</p>
            <h2 id="privacy-title">Your agreement stays in your workspace.</h2>
            <Link className="text-arrow" href={privacyHref} prefetch={false}>Read the privacy and usage limits <ArrowUpRight size={16} aria-hidden="true" /></Link>
          </div>
          <dl className="privacy-list">
            <div><dt><LockKeyhole size={17} aria-hidden="true" /> Private access</dt><dd>Sign in to upload or reopen a real agreement. You can delete it and its review from the active workspace.</dd></div>
            <div><dt>Local inference by default</dt><dd>The server hosting Legal Lite processes the agreement, not necessarily your device. Chat never uses a cloud model.</dd></div>
            <div><dt>Consent before cloud use</dt><dd>If the optional provider is enabled, only limited rental terms are sent, and only if you choose cloud analysis for that run.</dd></div>
          </dl>
        </div>
      </section>
    </main>

    <footer className="public-footer"><div className="site-width">
      <div className="public-footer-row"><Brand /><span>A reading aid for Indian rental agreements.</span>
        <a className="text-arrow" href="#top">Back to top <ArrowUpRight size={15} aria-hidden="true" /></a></div>
      <p>{disclaimer}</p>
    </div></footer>
  </div>;
}

function AgreementIllustration() {
  return <figure className="agreement-art" aria-hidden="true">
    <div className="artboard">
      <div className="art-frame"><span>FIG. 01</span><span>LEASE / 01</span></div>
      <div className="art-sheet art-sheet--rear" />
      <div className="art-sheet art-sheet--middle">
        <span className="art-middle-mark">02</span><div className="art-lines" /><div className="art-lines" />
      </div>
      <div className="art-sheet art-sheet--front">
        <div className="art-sheet-head"><span>Specimen / India</span><span>01</span></div>
        <p className="art-title">Rental<br />Agreement</p>
        <div className="art-lines" />
        <div className="art-highlight"><span>§ 03 / Security deposit</span><strong>INR 24,000</strong></div>
        <div className="art-lines art-lines--short" />
        <div className="art-sheet-foot"><span>Example property</span><span>1 of 3</span></div>
      </div>
      <div className="art-connector" />
      <div className="art-annotation"><div><span /> Page 01 · § 03</div><p>No refund deadline given.</p></div>
    </div>
    <figcaption><span /> Annotated fictional agreement</figcaption>
  </figure>;
}
