"use client";

import {
  ArrowDownToLine, ArrowRight, ArrowUpRight, BookOpenText, Check, ChevronRight, CircleHelp, CloudUpload,
  FileSearch, Files, FileText, Fingerprint, Languages, LockKeyhole, MessageCircle, ScanLine, Scale,
  ShieldCheck, Sparkles,
} from "lucide-react";
import { type DragEvent, useRef, useState } from "react";
import { type Capabilities, type Language } from "../lib/api";
import { Notice } from "./ui";

export function AgreementArt() {
  return <div className="hero-art" aria-hidden="true">
    <span className="art-dot art-dot--top" /><span className="art-dot art-dot--bottom" />
    <span className="art-orbit" />
    <div className="art-sheet art-sheet--back" />
    <div className="art-sheet art-sheet--front">
      <span className="art-sheet-icon"><FileText size={19} strokeWidth={1.8} /></span>
      <span className="art-heading" /><span className="art-line" /><span className="art-line art-line--short" />
      <span className="art-highlight"><Check size={12} strokeWidth={2.5} /><i /></span>
      <span className="art-line" /><span className="art-line art-line--short" />
    </div>
    <span className="art-icon art-icon--spark"><Sparkles size={25} strokeWidth={1.7} /></span>
    <span className="art-icon art-icon--check"><ShieldCheck size={23} strokeWidth={1.8} /></span>
    <span className="art-caption">THE FINE PRINT, IN FOCUS.</span>
  </div>;
}

const features = [
  { icon: BookOpenText, title: "Plain-language clauses", body: "Read the original wording alongside a simpler explanation." },
  { icon: Languages, title: "English and Hindi", body: "Switch languages without losing your place in the agreement." },
  { icon: ScanLine, title: "Source-linked review flags", body: "See what deserves a closer look, and exactly where it’s written." },
  { icon: MessageCircle, title: "Answers with references", body: "Ask about your document and follow the answer back to the source." },
];

interface UploadState { filename: string; progress: number; busy: boolean }

export function Home({ caps, upload, onFile, onSample, cancel, retry, error }: {
  caps: Capabilities; upload: UploadState | null; onFile: (file: File, language: Language) => void; onSample: () => void;
  cancel: () => void; retry: () => void; error: string | null;
}) {
  const picker = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [hint, setHint] = useState<Language>("en");
  function onDrop(event: DragEvent) {
    event.preventDefault(); setDragging(false);
    const file = event.dataTransfer.files[0];
    if (file && !upload?.busy) onFile(file, hint);
  }
  return <>
    <section className="hero" aria-labelledby="home-title">
      <div>
        <span className="eyebrow hero-kicker"><span/>DOCUMENT INTELLIGENCE</span>
        <h1 id="home-title">Read between<br />the <em>legal lines.</em></h1>
        <p>Understand your Indian rental agreement in plain language, with every insight traced back to the original.</p>
      </div>
      <AgreementArt />
    </section>
    <div className="home-grid">
      <section className="card upload-card" aria-labelledby="upload-title">
        <div className="section-heading">
          <span className="feature-icon feature-icon--strong"><CloudUpload size={21} /></span>
          <div><h2 id="upload-title">Upload your agreement</h2><p>Start with a PDF or Word document.</p></div>
        </div>
        <div className={`drop-zone${dragging ? " drop-zone--active" : ""}`} onDragOver={(event) => {event.preventDefault(); setDragging(true);}}
          onDragLeave={(event) => {if (!event.currentTarget.contains(event.relatedTarget as Node)) setDragging(false);}} onDrop={onDrop}>
          <input ref={picker} className="visually-hidden" type="file" tabIndex={-1} aria-label="Rental agreement file" accept=".pdf,.docx" disabled={upload?.busy}
            onChange={(event) => { const file = event.target.files?.[0]; if (file) onFile(file, hint); event.target.value = ""; }} />
          {upload?.busy ? <div className="upload-progress" role="status">
            <FileText size={24} /><strong>{upload.filename}</strong>
            <progress max={100} value={upload.progress} aria-label="Upload progress" />
            <p>{upload.progress === 100 ? "Validating file…" : `Uploading · ${upload.progress}%`}</p>
            <button type="button" className="button button--subtle" onClick={cancel}>Cancel upload</button>
          </div> : <>
            <span className="drop-icon"><FileText size={25} strokeWidth={1.55} /></span>
            <strong>{dragging ? "Drop to upload" : "Drag and drop your file"}</strong>
            <p>PDF or DOCX · up to {caps.max_upload_mb} MB and {caps.max_document_pages} pages</p>
            <button type="button" className="button button--primary" onClick={() => picker.current?.click()}>Choose file <ArrowRight size={16} /></button>
          </>}
        </div>
        {error && <Notice error>{error} {upload && !upload.busy && <button className="link-button" type="button" onClick={retry}>Retry upload</button>}</Notice>}
        <div className="upload-foot">
          <span><LockKeyhole size={14} /> Private by default</span>
          <label>Scan language <select value={hint} disabled={upload?.busy} onChange={(event) => setHint(event.target.value as Language)}><option value="en">English</option><option value="hi">Hindi</option></select></label>
        </div>
      </section>
      <section className="card features-card" aria-labelledby="feature-title">
        <p className="eyebrow">THE REVIEW INCLUDES</p><h2 id="feature-title">Make the fine print clearer.</h2>
        <ul>{features.map(({ icon: Icon, title, body }) => <li key={title}>
          <span className="feature-icon"><Icon size={18} strokeWidth={1.8} /></span><div><h3>{title}</h3><p>{body}</p></div>
        </li>)}</ul>
      </section>
    </div>
    <div className="sample-callout">
      <div className="sample-copy"><span className="feature-icon"><FileSearch size={20} /></span><div><h2>No agreement handy?</h2><p>See how Legal Lite works with a fictional rental agreement.</p></div></div>
      <button className="button button--secondary" type="button" onClick={onSample}>Try a sample <ArrowUpRight size={16} /></button>
    </div>
  </>;
}

export function HowItWorks({ onSample }: { onSample: () => void }) {
  return <div className="guide">
    <span className="eyebrow"><CircleHelp size={15} /> GETTING STARTED</span><h1>From fine print to plain language.</h1>
    <p className="lede">Legal Lite is a reading aid for Indian rental agreements, not a substitute for professional advice.</p>
    <div className="guide-grid">
      <section className="card"><span className="feature-icon"><CloudUpload size={21}/></span><h2>1. Upload</h2><p>Choose a PDF or DOCX. Legal Lite keeps extracted text tied to its source pages. Word files use logical pages rather than printed layout.</p></section>
      <section className="card"><span className="feature-icon"><BookOpenText size={21}/></span><h2>2. Review</h2><p>Compare original passages and English or Hindi explanations. Attention flags are questions to consider, not legal rulings.</p></section>
      <section className="card"><span className="feature-icon"><ArrowDownToLine size={21}/></span><h2>3. Ask and export</h2><p>Ask a question about the agreement, follow the citations, or export the review as a private PDF.</p></section>
    </div>
    <button className="button button--primary" onClick={onSample}>Explore the sample <ChevronRight size={17}/></button>
  </div>;
}

export function PrivacyGuide() {
  return <div className="guide">
    <span className="eyebrow"><Fingerprint size={15} /> YOUR DOCUMENTS</span><h1>Private by default.</h1>
    <p className="lede">Your agreement is not a public link. Use your workspace to manage the original, extracted pages, chat, and reports.</p>
    <div className="guide-grid">
      <section className="card"><span className="feature-icon"><ShieldCheck size={21}/></span><h2>Local first</h2><p>By default, inference stays on the server running Legal Lite and its private Ollama service, not an external model provider. This is not necessarily your device. A local model failure never triggers a cloud call.</p></section>
      <section className="card"><span className="feature-icon"><Files size={21}/></span><h2>You’re in control</h2><p>Deleting an agreement removes its original, extracted pages, analyses, chats and reports from the active workspace. If offered, sending limited redacted terms to OpenAI requires consent each time.</p></section>
      <section className="card"><span className="feature-icon"><Scale size={21}/></span><h2>Read with care</h2><p>Scans, unusual layout, AI output and changes in law can affect reliability. Always compare with the original. Legal background is not a determination of which rules apply.</p></section>
    </div>
  </div>;
}
