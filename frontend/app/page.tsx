"use client";

import {
  ArrowRight, ChevronRight, CircleHelp, FilePlus2, FileText, FolderOpen, LockKeyhole, LogOut, Scale, ShieldCheck,
  Sparkles, UserRound,
} from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Home, HowItWorks, PrivacyGuide } from "../components/home";
import { Modal, Notice, Waiting } from "../components/ui";
import { Workspace } from "../components/workspace";
import { api, ApiError, type Capabilities, type DemoFixture, disclaimer, type DocumentInfo,
  type Language, message, uploadFile, type User } from "../lib/api";
import demoData from "../lib/demo.json";

const demo = demoData as DemoFixture;
const defaultCaps: Capabilities = { max_upload_mb: 20, max_document_pages: 100, cloud_available: false, cloud_display_name: null };
const sampleKind = "sample";
type View = "new" | "documents" | "workspace" | "guide" | "privacy";
type AuthMode = "register" | "login";

export default function LegalLite() {
  const [view, setView] = useState<View>("new");
  const [id, setId] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [caps, setCaps] = useState(defaultCaps);
  const [auth, setAuth] = useState<AuthMode | null>(null);
  const [requestedLibrary, setRequestedLibrary] = useState(false);
  const [capsError, setCapsError] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [recent, setRecent] = useState<{ file: File; hint: Language } | null>(null);
  const [upload, setUpload] = useState<{ filename: string; progress: number; busy: boolean } | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);
  const uploadController = useRef<AbortController | null>(null);
  const startup = useRef(false);

  useEffect(() => {
    const ctrl = new AbortController();
    const key = new URLSearchParams(window.location.search).get("document");
    if (key === sampleKind && !startup.current) {
      // Resolve shared synthetic demo URLs without requiring an API session.
      queueMicrotask(() => { if (!ctrl.signal.aborted && !startup.current) { setId(sampleKind); setView("workspace"); } });
    }
    api.capabilities(ctrl.signal).then(setCaps).catch(() => { if (!ctrl.signal.aborted) setCapsError(true); });
    api.me(ctrl.signal).then((account) => {
      if (ctrl.signal.aborted) return;
      setUser(account);
      if (!startup.current && key && /^[0-9a-f-]{36}$/i.test(key)) { setId(key); setView("workspace"); }
    }).catch(() => { /* A signed-out visitor can use the offline sample. */ });
    return () => ctrl.abort();
  }, []);

  useEffect(() => () => uploadController.current?.abort(), []);

  function navigate(target: View, key: string | null = null) {
    startup.current = true;
    const url = new URL(window.location.href);
    if (key) url.searchParams.set("document", key);
    else url.searchParams.delete("document");
    window.history.replaceState(null, "", url);
    setId(key); setView(target); setStatus(null); window.scrollTo(0, 0);
  }

  async function doUpload(file: File, hint: Language) {
    if (uploadController.current) return;
    navigate("new"); setUploadError(null); setUpload({ filename: file.name, progress: 0, busy: true });
    const ctrl = new AbortController(); uploadController.current = ctrl;
    try {
      const saved = await uploadFile(file, (progress) => setUpload({ filename: file.name, progress, busy: true }), ctrl.signal, hint);
      if (ctrl.signal.aborted) return;
      setUpload(null); setRecent(null); navigate("workspace", saved.document_id);
    } catch (cause) {
      setUpload({ filename: file.name, progress: 0, busy: false });
      if (ctrl.signal.aborted) setUploadError("Upload canceled. Try again when you’re ready.");
      else {
        setUploadError(message(cause));
        if (cause instanceof ApiError && cause.status === 401) { setUser(null); setAuth("login"); }
      }
    } finally { uploadController.current = null; }
  }

  function chooseFile(file: File, hint: Language) {
    setUploadError(null); setRecent(null); setUpload(null);
    if (!/\.(pdf|docx)$/i.test(file.name)) { setUploadError("Choose a PDF (.pdf) or Word document (.docx)."); return; }
    if (!file.size) { setUploadError("This file is empty. Choose another copy."); return; }
    if (file.size > caps.max_upload_mb * 1024 * 1024) { setUploadError(`This file exceeds the ${caps.max_upload_mb} MB upload limit.`); return; }
    setRecent({ file, hint });
    if (!user) { setUpload({ filename: file.name, progress: 0, busy: false }); setAuth("register"); return; }
    void doUpload(file, hint);
  }

  function openLibrary() {
    if (user) navigate("documents");
    else { setRequestedLibrary(true); setAuth("login"); }
  }

  function closeAuth() {
    setAuth(null); setRequestedLibrary(false);
    if (!user && recent) { setRecent(null); setUpload(null); setUploadError(null); }
  }

  function onAuth(account: User) {
    setUser(account); setAuth(null); setCapsError(false);
    if (recent) void doUpload(recent.file, recent.hint);
    else if (requestedLibrary) navigate("documents");
    setRequestedLibrary(false);
    void api.capabilities().then(setCaps).catch(() => {});
  }

  async function liveDemo() {
    navigate("new"); setUploadError(null);
    try {
      const response = await fetch("/demo/rental-agreement.pdf");
      if (!response.ok) throw new Error("The sample file could not be loaded. Try again.");
      chooseFile(new File([await response.blob()], "Sample Rental Agreement.pdf", { type: "application/pdf" }), "en");
    } catch (cause) { setUploadError(message(cause)); }
  }

  async function logout() {
    setSigningOut(true); setStatus(null);
    try {
      await api.logout(); uploadController.current?.abort(); setUser(null); setRecent(null); setUpload(null);
      navigate("new");
    } catch (cause) { setStatus(message(cause)); }
    finally { setSigningOut(false); }
  }

  const sample = () => navigate("workspace", sampleKind);
  const viewName = view === "new" ? "New analysis" : view === "documents" ? "My documents" : view === "workspace" ?
    (id === sampleKind ? "Sample review" : "Agreement review") : view === "guide" ? "How it works" : "Privacy & limits";
  return <div className="app-shell">
    <a className="skip-link" href="#main-content">Skip to content</a>
    <aside className="sidebar" aria-label="Main navigation">
      <button className="brand" type="button" onClick={() => navigate("new")}><span className="brand-mark"><Scale size={23} strokeWidth={1.65}/></span>
        <span><strong>Legal Lite</strong><small>AGREEMENT REVIEW</small></span></button>
      <nav className="side-nav">
        <span className="nav-label">WORKSPACE</span>
        <button type="button" className={view === "new" ? "selected" : ""} aria-current={view === "new" ? "page" : undefined} onClick={() => navigate("new")}><FilePlus2 size={19}/> New analysis</button>
        <button type="button" className={view === "documents" || (view === "workspace" && id !== sampleKind) ? "selected" : ""}
          aria-current={view === "documents" ? "page" : undefined} onClick={openLibrary}><FolderOpen size={19}/> My documents</button>
        <span className="nav-label nav-label--resources">RESOURCES</span>
        <button type="button" className={view === "guide" ? "selected" : ""} aria-current={view === "guide" ? "page" : undefined} onClick={() => navigate("guide")}><CircleHelp size={19}/> How it works</button>
        <button type="button" className={view === "privacy" ? "selected" : ""} aria-current={view === "privacy" ? "page" : undefined} onClick={() => navigate("privacy")}><ShieldCheck size={19}/> Privacy &amp; limits</button>
      </nav>
      <div className="sidebar-bottom"><span className="rail-accent"><LockKeyhole size={19} /></span><div><strong>Private by design.</strong><p>Your documents are only visible to you.</p></div></div>
    </aside>
    <div className="main-shell">
      <header className="topbar">
        <div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14} aria-hidden="true" /><strong>{viewName}</strong></div>
        <div className="top-actions"><span className="top-badge"><span className="status-dot" />Local-first</span>
          {user ? <><span className="user-label" title={user.email}><UserRound size={16} />{user.email}</span>
            <button className="icon-button" type="button" onClick={() => void logout()} disabled={signingOut} aria-label="Sign out" title="Sign out"><LogOut size={17}/></button></> :
            <button className="button button--secondary top-auth" type="button" onClick={() => setAuth("login")}><UserRound size={15} /> Sign in</button>}
        </div>
      </header>
      <main className="main-content" id="main-content" tabIndex={-1}>
        {status && <Notice error>{status}</Notice>}
        {capsError && user && view !== "workspace" && <Notice error>The API could not be reached. The synthetic sample remains available.</Notice>}
        {view === "new" && <Home caps={caps} upload={upload} onFile={chooseFile} onSample={sample}
          cancel={() => uploadController.current?.abort()} error={uploadError} retry={() => { if (recent) chooseFile(recent.file, recent.hint); }} />}
        {view === "documents" && <Library open={(documentId) => navigate("workspace", documentId)} create={() => navigate("new")} />}
        {view === "guide" && <HowItWorks onSample={sample} />}
        {view === "privacy" && <PrivacyGuide />}
        {view === "workspace" && id && <Workspace key={id} id={id} caps={caps} demo={id === sampleKind ? demo : undefined}
          back={() => navigate(id === sampleKind ? "new" : "documents")} removed={() => {navigate("documents"); setStatus(null);}} onLiveDemo={() => void liveDemo()} />}
        <footer className="site-footer"><span><Scale size={14} /> Legal Lite</span><p>{disclaimer}</p></footer>
      </main>
    </div>
    {auth && <AuthForm key={auth} mode={auth} close={closeAuth} toggle={() => setAuth(auth === "register" ? "login" : "register")}
      pendingFile={recent?.file.name} onAuth={onAuth} />}
  </div>;
}

function AuthForm({ mode, close, toggle, pendingFile, onAuth }: {
  mode: AuthMode; close: () => void; toggle: () => void; pendingFile?: string; onAuth: (user: User) => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const register = mode === "register";
  async function signIn(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null);
    try { onAuth(await api.auth(mode, email, password)); }
    catch (cause) { setError(message(cause)); setBusy(false); }
  }
  return <Modal heading={register ? "Create an account" : "Sign in to Legal Lite"} close={() => { if (!busy) close(); }}>
    <p className="dialog-copy">{pendingFile ? `Sign in or create an account to privately upload ${pendingFile}.` : "Open your private agreement workspace. You can try the fictional sample without an account."}</p>
    <form className="auth-form" onSubmit={signIn}>
      <label>Email<input type="email" name="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} maxLength={254} required /></label>
      <label>Password<input type="password" name="password" autoComplete={register ? "new-password" : "current-password"}
        value={password} onChange={(event) => setPassword(event.target.value)} minLength={12} maxLength={128} required />
        {register && <small>Use at least 12 characters.</small>}</label>
      {error && <Notice error>{error}</Notice>}
      <button className="button button--primary" disabled={busy}>{busy ? "Please wait…" : register ? "Create account" : "Sign in"} <ArrowRight size={16} /></button>
    </form>
    <p className="dialog-switch">{register ? "Already have an account?" : "New to Legal Lite?"} <button type="button" className="link-button" disabled={busy} onClick={toggle}>
      {register ? "Sign in" : "Create an account"}</button></p>
  </Modal>;
}

function Library({ create, open }: { create: () => void; open: (id: string) => void }) {
  const [items, setItems] = useState<DocumentInfo[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    api.documents(null, controller.signal).then((data) => { setItems(data.items); setCursor(data.next_cursor); }).catch((cause) => {
      if (!controller.signal.aborted) setError(message(cause));
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [revision]);

  async function more() {
    if (!cursor || loading) return;
    setLoading(true); setError(null);
    try { const data = await api.documents(cursor); setItems((previous) => [...previous, ...data.items]); setCursor(data.next_cursor); }
    catch (cause) { setError(message(cause)); }
    finally { setLoading(false); }
  }

  return <section className="library" aria-labelledby="library-title">
    <div className="workspace-heading"><div><p className="eyebrow"><FolderOpen size={15} /> YOUR WORKSPACE</p><h1 id="library-title">My documents</h1>
      <p>Continue a review or start a new one. Only you can access these files.</p></div>
      <button className="button button--primary" type="button" onClick={create}><FilePlus2 size={17} /> New analysis</button></div>
    {error && <Notice error>{error} <button className="link-button" type="button" onClick={() => {setLoading(true); setError(null); setRevision((n) => n + 1);}}>Retry library</button></Notice>}
    {loading && <Waiting>Loading documents…</Waiting>}
    {!loading && !items.length && !error && <div className="card empty-card"><span className="feature-icon"><Sparkles size={22}/></span>
      <h2>No agreements yet</h2><p>Upload a PDF or DOCX to build your document library.</p><button className="button button--primary" onClick={create}>Upload an agreement <ArrowRight size={16}/></button></div>}
    {!!items.length && <ul className="card library-list">{items.map((doc) => <li key={doc.document_id}>
      <button type="button" onClick={() => open(doc.document_id)}><span className="feature-icon"><FileText size={20}/></span><span className="library-name"><strong>{doc.filename}</strong>
        <small>{doc.kind.toUpperCase()} · {doc.page_count ? `${doc.page_count} ${doc.page_count === 1 ? "page" : "pages"} · ` : ""}{new Date(doc.created_at).toLocaleDateString()}</small></span>
        <span className={`tag${doc.status === "ready" ? " tag--green" : doc.status === "failed" ? " tag--high" : ""}`}>
          {doc.status === "ready" ? doc.latest_analysis_id ? "Review saved" : "Ready" : doc.status === "failed" ? "Needs attention" : "Processing"}</span><ChevronRight size={18}/></button>
    </li>)}</ul>}
    {cursor && <button className="button button--secondary" type="button" disabled={loading} onClick={() => void more()}>Load more documents</button>}
  </section>;
}
