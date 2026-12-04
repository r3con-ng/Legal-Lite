"use client";

import {
  ArrowDownToLine, ArrowRight, ArrowUpRight, BookOpenText, ChevronRight, CircleHelp, FileText,
  FileUp, Files, Fingerprint, LockKeyhole, Scale, ShieldCheck,
} from "lucide-react";
import { type DragEvent, useRef, useState } from "react";
import { type Capabilities, type Language } from "../lib/api";
import { Notice } from "./ui";

interface UploadState { filename: string; progress: number; busy: boolean }

export function UploadScreen({ caps, upload, onFile, onSample, onPrivacy, cancel, retry, error }: {
  caps: Capabilities; upload: UploadState | null; onFile: (file: File, language: Language) => void; onSample: () => void; onPrivacy: () => void;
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
  return <section className="intake" aria-labelledby="intake-title">
    <div className="workspace-heading"><div>
      <p className="eyebrow accent-rule">New analysis</p>
      <h1 id="intake-title">Review an agreement.</h1>
      <p>Check the original terms, read in English or Hindi, and note what to ask before you sign.</p>
    </div></div>
    <div className="intake-grid">
      <section className="card upload-card" aria-labelledby="upload-title">
        <div className="section-heading">
          <span className="feature-icon"><FileUp size={22} strokeWidth={1.6} aria-hidden="true" /></span>
          <div><h2 id="upload-title">Upload your agreement</h2><p>Your file is saved in your private workspace.</p></div>
        </div>
        <div className={`drop-zone${dragging ? " drop-zone--active" : ""}`} onDragOver={(event) => {event.preventDefault(); setDragging(true);}}
          onDragLeave={(event) => {if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setDragging(false);}} onDrop={onDrop}>
          <input ref={picker} className="visually-hidden" type="file" tabIndex={-1} aria-label="Rental agreement file" accept=".pdf,.docx" disabled={upload?.busy}
            onChange={(event) => { const file = event.target.files?.[0]; if (file) onFile(file, hint); event.target.value = ""; }} />
          {upload?.busy ? <div className="upload-progress" role="status">
            <FileText size={24} /><strong>{upload.filename}</strong>
            <progress max={100} value={upload.progress} aria-label="Upload progress" />
            <p>{upload.progress === 100 ? "Validating file…" : `Uploading · ${upload.progress}%`}</p>
            <button type="button" className="button button--subtle" onClick={cancel}>Cancel upload</button>
          </div> : <>
            <span className="drop-icon"><FileText size={28} strokeWidth={1.5} aria-hidden="true" /></span>
            <strong>{dragging ? "Drop to upload" : "Drag and drop your file"}</strong>
            <p>PDF or DOCX · up to {caps.max_upload_mb} MB and {caps.max_document_pages} pages</p>
            <button type="button" className="button button--primary" onClick={() => picker.current?.click()}>Choose file <ArrowRight size={16} /></button>
          </>}
        </div>
        {error && <Notice error>{error} {upload && !upload.busy && <button className="link-button" type="button" onClick={retry}>Retry upload</button>}</Notice>}
        <div className="upload-foot"><label>Scanned PDF language <select value={hint} disabled={upload?.busy}
          onChange={(event) => setHint(event.target.value as Language)}><option value="en">English</option><option value="hi">Hindi</option></select></label></div>
      </section>
      <aside className="intake-aside" aria-label="Sample and privacy">
        <section className="sample-panel" aria-labelledby="sample-title">
          <p className="eyebrow"><span className="status-dot" aria-hidden="true" /> Fictional agreement</p>
          <h2 id="sample-title">Read a sample first.</h2>
          <p>See how a deposit, a late fee, and a notice period appear in a completed review.</p>
          <button className="button button--outline" type="button" onClick={onSample}>Try a sample <ArrowUpRight size={16} aria-hidden="true" /></button>
          <div className="sample-panel-caption"><span>3 pages</span><span>No sign-in needed</span></div>
        </section>
        <div className="intake-privacy"><LockKeyhole size={18} strokeWidth={1.7} aria-hidden="true" />
          <div><strong>Local processing by default.</strong><p>Learn where the file goes and when cloud analysis is available.</p>
            <button className="link-button" type="button" onClick={onPrivacy}>Read about privacy <ArrowRight size={14} aria-hidden="true" /></button>
          </div>
        </div>
      </aside>
    </div>
  </section>;
}

export function HowItWorks({ onSample }: { onSample: () => void }) {
  return <div className="guide">
    <span className="eyebrow"><CircleHelp size={15} /> GETTING STARTED</span><h1>From fine print to plain language.</h1>
    <p className="lede">Legal Lite is a reading aid for Indian rental agreements, not a substitute for professional advice.</p>
    <div className="guide-grid">
      <section className="card"><span className="feature-icon"><FileUp size={21}/></span><h2>1. Upload</h2><p>Choose a PDF or DOCX. Legal Lite keeps extracted text tied to its source pages. Word files use logical pages rather than printed layout.</p></section>
      <section className="card"><span className="feature-icon"><BookOpenText size={21}/></span><h2>2. Review</h2><p>Compare original passages and English or Hindi explanations. Attention flags are questions to consider, not legal rulings.</p></section>
      <section className="card"><span className="feature-icon"><ArrowDownToLine size={21}/></span><h2>3. Ask and export</h2><p>Ask a question about the agreement, follow the citations, or export the review as a private PDF.</p></section>
    </div>
    <button className="button button--primary" onClick={onSample}>Explore the sample <ChevronRight size={17}/></button>
  </div>;
}

export function PrivacyGuide({ caps }: { caps: Capabilities }) {
  return <div className="guide">
    <span className="eyebrow"><Fingerprint size={15} /> YOUR DOCUMENTS</span><h1>Private by default.</h1>
    <p className="lede">Your agreement is not a public link. Use your workspace to manage the original, extracted pages, chat, and reports.</p>
    <div className="guide-grid">
      <section className="card"><span className="feature-icon"><ShieldCheck size={21}/></span><h2>Local first</h2><p>By default, inference stays on the server running Legal Lite and its private Ollama service, not an external model provider. This is not necessarily your device. A local model failure never triggers a cloud call.</p></section>
      <section className="card"><span className="feature-icon"><Files size={21}/></span><h2>You’re in control</h2><p>Deleting an agreement removes its original, extracted pages, analyses, chats and reports from the active workspace. If offered, sending limited redacted terms to {caps.cloud_available ? (caps.cloud_display_name ?? "a configured cloud provider") : "a configured cloud provider"} requires consent each time.</p></section>
      <section className="card"><span className="feature-icon"><Scale size={21}/></span><h2>Read with care</h2><p>Scans, unusual layout, AI output and changes in law can affect reliability. Always compare with the original. Legal background is not a determination of which rules apply.</p></section>
    </div>
  </div>;
}
