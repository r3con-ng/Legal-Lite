"use client";

import {
  ArrowDownToLine, ArrowLeft, ArrowRight, BookOpen, ChevronLeft, ChevronRight, CircleAlert, ExternalLink,
  FileSearch, FileText, Languages, ListChecks, MessageCircle, RotateCcw, ScanLine, ShieldCheck,
  Trash2, TriangleAlert,
} from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  api, type Analysis, type Capabilities, categoryLabel, type Citation, type Clause, type DemoFixture,
  type DocumentInfo, downloadReport, jobErrors, type Language, type LegalSource, message, poll, type Provider, type SourcePage,
} from "../lib/api";
import { ChatPanel } from "./chat";
import { Modal, Notice, Waiting } from "./ui";

type Tab = "clauses" | "observations" | "chat" | "pages";
const labels = { contractual_ambiguity: "Contractual ambiguity", commercial_concern: "Commercial concern", legal_concern: "Legal concern" };
const order = { high: 0, medium: 1, low: 2 };

export function Workspace({ id, caps, demo, back, removed, onLiveDemo }: {
  id: string; caps: Capabilities; demo?: DemoFixture; back: () => void; removed: () => void; onLiveDemo: () => void;
}) {
  const [document, setDocument] = useState<DocumentInfo | null>(demo?.document ?? null);
  const [analysis, setAnalysis] = useState<Analysis | null>(demo?.analysis ?? null);
  const [clauses, setClauses] = useState<Clause[]>(demo?.clauses ?? []);
  const [pages, setPages] = useState<SourcePage[]>(demo?.pages ?? []);
  const [loading, setLoading] = useState(!demo);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [requestedAnalysisId, setRequestedAnalysisId] = useState<string | null>(null);
  const [newAnalysis, setNewAnalysis] = useState(false);
  const [working, setWorking] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    if (demo) return;
    const abort = new AbortController();
    const signal = abort.signal;
    async function load() {
      try {
        const doc = await poll(() => api.document(id, signal), (doc) => doc.status === "ready" || doc.status === "failed", setDocument, signal);
        setPages(await api.pages(id, signal));
        const latest = requestedAnalysisId ?? doc.latest_analysis_id;
        if (latest) {
          const item = await poll(() => api.analysis(latest, signal), (entry) => entry.status === "completed" || entry.status === "failed", setAnalysis, signal);
          if (item.status === "completed") setClauses(await api.clauses(latest, signal));
        }
      } catch (cause) { if (!signal.aborted) setError(message(cause)); }
      finally { if (!signal.aborted) setLoading(false); }
    }
    void load();
    return () => abort.abort();
  }, [demo, id, reload, requestedAnalysisId]);

  function refresh() { setLoading(true); setError(null); setReload((n) => n + 1); }

  async function analyze(provider: Provider, consent: boolean) {
    setWorking(true); setActionError(null);
    try {
      const job = await api.analyze(id, provider, consent);
      setRequestedAnalysisId(job.analysis_id);
      setAnalysis(null); setClauses([]); setNewAnalysis(false); refresh();
    } catch (cause) { setActionError(message(cause)); }
    finally { setWorking(false); }
  }

  async function deleteDoc() {
    setDeleting(true); setActionError(null);
    try { await api.deleteDocument(id); removed(); }
    catch (cause) { setActionError(message(cause)); setDeleting(false); }
  }

  const complete = analysis?.status === "completed" && !loading && !error;
  const extracting = !!document && (document.status === "uploaded" || document.status === "processing");
  const hasError = error || actionError;
  return <div className="workspace">
    <button className="back-link" type="button" onClick={back}><ArrowLeft size={16} /> {demo ? "Back to upload" : "Back to my documents"}</button>
    <div className="workspace-heading">
      <div>
        <p className="eyebrow"><span className="status-dot" /> {demo ? "OFFLINE SAMPLE" : "PRIVATE DOCUMENT REVIEW"}</p>
        <h1>{document?.filename ?? "Agreement workspace"}</h1>
        <p>{demo ? "A fictional agreement, with a pre-run review. No account or local model needed." :
          document?.kind === "docx" ? "Word agreement · references use logical sections and page breaks." : "Read the wording, review flags, and follow answers back to the agreement."}</p>
      </div>
      <div className="workspace-actions">
        {demo ? <button className="button button--secondary" type="button" onClick={onLiveDemo}><FileSearch size={16} /> Run live review</button> :
          document && <button className="button button--secondary button--danger" type="button" aria-label="Delete document" onClick={() => { setActionError(null); setConfirm(true); }}><Trash2 size={16} /> Delete</button>}
      </div>
    </div>
    {hasError && !confirm && <Notice error>{hasError} {error && <button className="link-button" onClick={refresh}>Retry status</button>}</Notice>}
    {loading && !error && <div className="card processing-card"><Waiting>
      {extracting ? "Extracting text and matching source pages…" : analysis?.status === "processing" || analysis?.status === "queued"
        ? "Reviewing clauses, language, and source evidence…" : "Loading the review workspace…"}
    </Waiting><p>You can return later. The latest status is saved in My documents.</p></div>}
    {document?.status === "failed" && <Notice error>{jobErrors[document.error_code ?? ""] ?? "Text extraction did not finish. Try uploading a fresh or smaller copy."}</Notice>}
    {!loading && analysis?.status === "failed" && <Notice error>{jobErrors[analysis.error_code ?? ""] ?? "Analysis failed. Try starting it again."}</Notice>}
    {!demo && !loading && !error && document?.status === "ready" && (!complete || newAnalysis) &&
      <AnalysisControls caps={caps} busy={working} onAnalyze={analyze} cancel={complete ? () => setNewAnalysis(false) : undefined} />}
    {complete && document && analysis && <ReviewBoard key={analysis.analysis_id} doc={document} analysis={analysis} clauses={clauses}
      pages={pages} demo={demo} onReanalyze={!demo && !newAnalysis ? () => setNewAnalysis(true) : undefined} />}
    {!loading && !complete && !!pages.length && document && <PageViewer doc={document} pages={pages} page={1} standalone />}
    {confirm && <Modal heading="Delete this document?" close={() => { if (!deleting) setConfirm(false); }}>
      <p className="dialog-copy">The original, extracted pages, analyses, chats and reports will be removed from this workspace. This cannot be undone.</p>
      {actionError && <Notice error>{actionError}</Notice>}
      <div className="dialog-actions"><button className="button button--secondary" disabled={deleting} onClick={() => setConfirm(false)}>Keep document</button>
        <button className="button button--destructive" disabled={deleting} onClick={() => void deleteDoc()}>{deleting ? "Deleting…" : "Delete permanently"}</button></div>
    </Modal>}
  </div>;
}

function AnalysisControls({ caps, busy, onAnalyze, cancel }: { caps: Capabilities; busy: boolean;
  onAnalyze: (provider: Provider, consent: boolean) => void; cancel?: () => void;
}) {
  const [provider, setProvider] = useState<Provider>("local");
  const [consent, setConsent] = useState(false);
  function submit(event: FormEvent) { event.preventDefault(); onAnalyze(provider, provider === "cloud" && consent); }
  return <form className="card analysis-controls" onSubmit={submit}>
    <div className="section-heading"><span className="feature-icon"><ScanLine size={20} aria-hidden="true" /></span>
      <div><h2>Ready to analyze</h2><p>Review clauses, reading notes, and attention flags in English and Hindi.</p></div></div>
    {caps.cloud_available && <fieldset disabled={busy}>
      <legend>Processing provider</legend>
      <label><input type="radio" name="provider" checked={provider === "local"} onChange={() => {setProvider("local"); setConsent(false);}} /> Local (default)</label>
      <label><input type="radio" name="provider" checked={provider === "cloud"} onChange={() => {setProvider("cloud"); setConsent(false);}} /> Cloud ({caps.cloud_display_name})</label>
      {provider === "cloud" && <label className="consent"><input type="checkbox" required checked={consent} onChange={(event) => setConsent(event.target.checked)} />
        <span>I agree to send limited rental terms from this agreement to {caps.cloud_display_name} for this analysis. Other words and amounts are withheld. Cloud explanations may omit details. Chat stays local.</span></label>}
    </fieldset>}
    <div className="action-row"><button className="button button--primary" disabled={busy || (provider === "cloud" && !consent)}>{busy ? "Starting…" : "Analyze agreement"} <ArrowRight size={16} /></button>
      {cancel && <button className="button button--secondary" type="button" onClick={cancel}>Cancel</button>}</div>
  </form>;
}

function ReviewBoard({ doc, analysis, clauses, pages, demo, onReanalyze }: { doc: DocumentInfo; analysis: Analysis;
  clauses: Clause[]; pages: SourcePage[]; demo?: DemoFixture; onReanalyze?: () => void;
}) {
  const [language, setLanguage] = useState<Language>("en");
  const [tab, setTab] = useState<Tab>("clauses");
  const [active, setActive] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [suggested, setSuggested] = useState("");
  const [source, setSource] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const reportController = useRef<AbortController | null>(null);
  const reviewStart = useRef<HTMLDivElement>(null);
  useEffect(() => () => reportController.current?.abort(), []);

  useEffect(() => {
    if (tab === "clauses" && active) {
      const target = document.getElementById(`clause-${active}`);
      target?.focus({ preventScroll: true });
      target?.scrollIntoView({ block: "nearest" });
    }
  }, [active, tab]);

  function goClause(id: string, pageNumber: number) { setActive(id); setPage(pageNumber); setTab("clauses"); }
  function showTab(next: Tab) {
    if (tab === next) return;
    if (next === "clauses") setActive(null);
    const start = reviewStart.current;
    if (start && start.getBoundingClientRect().top < 0) start.scrollIntoView({ block: "start" });
    setTab(next);
  }
  function onCitation(citation: Citation) {
    if (citation.clause_id) goClause(citation.clause_id, citation.page_number ?? 1);
    if (citation.source_id) setSource(citation.source_id);
  }

  async function exportPdf() {
    setExportError(null); setExporting(true);
    const ctrl = new AbortController(); reportController.current = ctrl;
    try {
      let report = await api.createReport(analysis.analysis_id);
      if (ctrl.signal.aborted) return;
      if (report.status !== "completed") report = await poll(() => api.report(report.report_id, ctrl.signal),
        (item) => item.status === "completed" || item.status === "failed", () => {}, ctrl.signal);
      if (report.status !== "completed") throw new Error(jobErrors[report.error_code ?? "REPORT_FAILED"] ?? jobErrors.REPORT_FAILED);
      await downloadReport(report.report_id, ctrl.signal);
    } catch (cause) { if (!ctrl.signal.aborted) setExportError(message(cause)); }
    finally { if (!ctrl.signal.aborted) setExporting(false); }
  }

  const observations = [...analysis.observations].sort((a, b) => order[a.level] - order[b.level]);
  const tabs = [{ key: "clauses", label: "Clauses", count: clauses.length, icon: BookOpen },
    { key: "observations", label: "Attention flags", count: observations.length, icon: TriangleAlert },
    { key: "chat", label: "Ask a question", icon: MessageCircle }, { key: "pages", label: "Source pages", icon: FileText }] as const;
  return <>
    <section className="card review-summary" aria-labelledby="summary-title">
      <div><h2 className="eyebrow" id="summary-title"><ListChecks size={16} aria-hidden="true" /> Review summary</h2><p lang={language}>{analysis.summary?.[language] ?? "No summary in this language."}</p>
        <div className="chip-row"><span className="tag tag--success"><ShieldCheck size={13} />{demo ? "Prepared sample" : analysis.model_provider === "cloud" ? "Consented cloud analysis" : analysis.model_provider === "local" ? "Local Ollama" : "Offline review"}</span>
          {!demo && analysis.used_fallback && <span className="tag" title="Some explanations are not available without a local model.">Fallback used</span>}
          {doc.kind === "docx" && <span className="tag">Logical pages</span>}</div>
        {!demo && analysis.options.inference.provider === "cloud" && analysis.model_provider !== "cloud" && <small>Cloud requested; no usable cloud explanations were returned.</small>}
        {!demo && analysis.model_provider === "cloud" && <small>Cloud explanations use only limited terms. Check missing details in the original.</small>}
      </div>
      <div className="summary-actions">
        {demo ? <a className="button button--primary" href="/demo/review.pdf" download="legal-lite-sample-review.pdf"><ArrowDownToLine size={16} /> Export PDF</a> :
          <button className="button button--primary" type="button" disabled={exporting} onClick={() => void exportPdf()}><ArrowDownToLine size={16} /> {exporting ? "Preparing PDF…" : "Export PDF"}</button>}
        {onReanalyze && <button className="link-button" type="button" onClick={onReanalyze}><RotateCcw size={14} /> Re-analyze</button>}
      </div>
    </section>
    {exportError && <Notice error>{exportError} <button className="link-button" onClick={() => void exportPdf()}>Retry export</button></Notice>}
    <div ref={reviewStart} aria-hidden="true" />
    <div className="workspace-toolbar">
      <nav className="view-tabs" aria-label="Review sections">{tabs.map(({ key, label, icon: Icon, ...rest }) => <button key={key} type="button" aria-pressed={tab === key}
        className={tab === key ? "active" : ""} onClick={() => showTab(key)}><Icon size={16} /> {label}{"count" in rest && <span>{rest.count}</span>}</button>)}</nav>
      <div className="language-tabs" role="group" aria-label="Explanation language"><Languages size={16} aria-hidden="true" />
        <button type="button" aria-pressed={language === "en"} onClick={() => setLanguage("en")}>English</button>
        <button type="button" aria-pressed={language === "hi"} onClick={() => setLanguage("hi")}><span lang="hi">हिन्दी</span> (Hindi)</button>
      </div>
    </div>
    {tab === "clauses" && <section className="clause-list" aria-label="Agreement clauses">
      {!clauses.length && <Notice>No readable clauses were found.</Notice>}
      {clauses.map((clause) => {
        const note = clause.explanations[language];
        return <article className={`card clause${clause.clause_id === active ? " clause--active" : ""}`} id={`clause-${clause.clause_id}`}
          key={clause.clause_id} tabIndex={-1} aria-label={clause.title}>
          <div className="clause-heading"><span className="clause-marker" aria-hidden="true">§</span>
            <div><h2>{clause.title}</h2><span className="tag">{categoryLabel[clause.category]}</span></div>
            <button className="citation-chip" type="button" onClick={() => { setPage(clause.page_start); showTab("pages"); }}><FileText size={13} />
              {clause.page_end === clause.page_start ? `Page ${clause.page_start}` : `Pages ${clause.page_start}–${clause.page_end}`}</button>
          </div>
          <div className="clause-columns"><div><h3>Original wording</h3><p className="source-copy">{clause.original_text}</p></div>
            <div lang={language}><h3>{language === "en" ? "Plain English" : "सरल हिन्दी"}</h3><p>{note?.plain_language ?? (language === "en" ? "No explanation in this language." : "इस भाषा में व्याख्या उपलब्ध नहीं है।")}</p>
              {!!note?.key_points?.length && <ul>{note.key_points.map((point, index) => <li key={index}>{point}</li>)}</ul>}
              {note?.uncertain && <span className="tag tag--amber"><CircleAlert size={13} /> {language === "en" ? "Check against original" : "मूल शब्दों से मिलाएँ"}</span>}
            </div>
          </div>
        </article>;
      })}
    </section>}
    {tab === "observations" && <section className="observation-list" aria-label="Attention flags">
      <Notice>Attention flags are prompts for review, not legal conclusions. A missing flag is not a sign that a clause is safe.</Notice>
      {!observations.length && <div className="card empty-card"><ShieldCheck size={24} /><h2>No attention flags to show</h2><p>Review the original clauses anyway.</p></div>}
      {observations.map((item) => <article className="card observation" key={item.observation_id}>
        <div className="chip-row"><span className={`tag tag--${item.level}`}>{item.level} attention</span><span className="tag">{labels[item.category]}</span>
          <span className="tag">{item.confidence} confidence · {item.origin === "rule" ? "Rule" : "AI"}</span></div>
        <h2>{item.title}</h2><p>{item.reason}</p>
        <blockquote>{item.supporting_excerpt}</blockquote><p className="question-label"><strong>Question to ask:</strong> {item.suggested_question}</p>
        <div className="citation-row"><button type="button" className="citation-chip" onClick={() => goClause(item.clause_id, item.page_number)}><FileText size={14} /> View source clause · p. {item.page_number}</button>
          {item.legal_source_ids.map((id) => <button className="citation-chip" key={id} type="button" onClick={() => setSource(id)}><BookOpen size={14} /> Legal background</button>)}
          <button className="link-button" type="button" onClick={() => { setSuggested(item.suggested_question); showTab("chat"); }}><MessageCircle size={14} /> Use in chat</button>
        </div>
      </article>)}
    </section>}
    {tab === "chat" && <ChatPanel docId={doc.document_id} analysisId={analysis.analysis_id} lang={language} demo={demo} suggested={suggested}
      onClearSuggestion={() => setSuggested("")} onCitation={onCitation} />}
    {tab === "pages" && <PageViewer doc={doc} pages={pages} page={page} pageChange={setPage} demo={!!demo} />}
    {source && <LegalModal key={source} id={source} demo={demo} close={() => setSource(null)} />}
  </>;
}

function PageViewer({ doc, pages, page, pageChange, demo, standalone }: { doc: DocumentInfo; pages: SourcePage[]; page: number;
  pageChange?: (number: number) => void; demo?: boolean; standalone?: boolean;
}) {
  const [ownPage, setOwnPage] = useState(page);
  const [visual, setVisual] = useState(false);
  const [imageError, setImageError] = useState<string | null>(null);
  const total = doc.page_count ?? pages.length;
  const current = Math.max(1, Math.min(total, standalone ? ownPage : page));
  const content = pages.find((source) => source.page_number === current);
  const change = pageChange ?? setOwnPage;
  const image = demo ? `/demo/page-${current}.png` : api.preview(doc.document_id, current);
  return <section className="card page-viewer" aria-label="Source page viewer">
    <div className="section-heading page-top"><span className="feature-icon"><ScanLine size={20} /></span>
      <div><h2>Source pages</h2><p>{doc.kind === "docx" ? "Word references are logical, not printed page numbers." : "Check the extracted wording against the original page."}</p></div>
      <div className="page-nav"><button className="icon-button" type="button" aria-label="Previous page" disabled={current <= 1} onClick={() => change(current - 1)}><ChevronLeft size={17} /></button>
        <span aria-live="polite">{total ? `${current} / ${total}` : "No pages"}</span>
        <button className="icon-button" type="button" aria-label="Next page" disabled={current >= total} onClick={() => change(current + 1)}><ChevronRight size={17} /></button></div>
    </div>
    <div className="page-tools"><div className="chip-row">
      {content?.extraction_method === "ocr" && <span className="tag tag--amber">OCR · review accuracy{content.ocr_confidence !== null ? ` · ${Math.round(content.ocr_confidence * 100)}% confidence` : ""}</span>}
      {content?.quality === "low" && <span className="tag tag--amber">Low text quality</span>}
      {content?.extraction_method === "native_pdf" && <span className="tag">Native PDF text</span>}
    </div>
      {doc.kind === "pdf" && total > 0 && <button className="button button--secondary" type="button" onClick={() => {setImageError(null); setVisual(!visual);}}>{visual ? "Show extracted text" : "Show PDF preview"}</button>}
    </div>
    {visual ? imageError === image ? <Notice error>Preview could not be loaded. Use extracted text or toggle to retry.</Notice> :
      // This protected raster preview must not pass through a shared Next.js image cache.
      // eslint-disable-next-line @next/next/no-img-element
      <img className="page-image" key={image} src={image} width={840} height={1188} alt={`Original agreement page ${current}`} onError={() => setImageError(image)} /> :
      content?.text ? <pre className="page-text">{content.text}</pre> : <Notice>No readable text was found on this page.</Notice>}
  </section>;
}

function LegalModal({ id, demo, close }: { id: string; demo?: DemoFixture; close: () => void }) {
  const [source, setSource] = useState<LegalSource | null>(demo?.sources.find((entry) => entry.source_id === id) ?? null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (demo) return;
    const controller = new AbortController();
    api.source(id, controller.signal).then(setSource).catch((cause) => { if (!controller.signal.aborted) setError(message(cause)); });
    return () => controller.abort();
  }, [demo, id]);
  return <Modal heading="Legal background" close={close}>
    {error ? <Notice error>{error}</Notice> : source ? <div className="legal-source">
      <p className="eyebrow">{source.publisher} · {source.jurisdiction}</p><h3>{source.title}, {source.provision}</h3>
      <p>{source.overview}</p><p><small>Curated overview only. Check the official text and whether it applies.</small></p>
      <div className="chip-row">
        <a className="button button--secondary" href={source.url} target="_blank" rel="noreferrer">Open India Code <ExternalLink size={15} /></a>
        {source.version_metadata.archive_url && <a className="button button--secondary" href={source.version_metadata.archive_url} target="_blank" rel="noreferrer">Archived PDF · p. {source.version_metadata.pdf_pages} <ExternalLink size={15} /></a>}
      </div>
    </div> : demo ? <Notice>No offline reference was saved for this source.</Notice> : <Waiting>Loading reference…</Waiting>}
  </Modal>;
}
