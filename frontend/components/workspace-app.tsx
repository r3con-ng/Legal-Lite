"use client";

import {
  ArrowRight, ChevronRight, FilePlus2, FileText, FolderOpen, LockKeyhole, LogOut, Moon, Sun, UserRound,
} from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, ApiError, type Capabilities, type DemoFixture, disclaimer, type DocumentInfo,
  type Language, message, sessionExpiredEvent, uploadFile, type User } from "../lib/api";
import demoData from "../lib/demo.json";
import { sampleId, type Theme, themeCookie, workspaceHref, type WorkspaceLocation, workspaceLocation, workspacePath } from "../lib/routes";
import { Brand } from "./brand";
import { HowItWorks, PrivacyGuide, UploadScreen } from "./intake";
import { Modal, Notice, Waiting } from "./ui";
import { Workspace } from "./workspace";

const demo = demoData as DemoFixture;
const defaultCaps: Capabilities = { max_upload_mb: 20, max_document_pages: 100, cloud_available: false, cloud_display_name: null };
type AuthMode = "register" | "login";

export function WorkspaceApp({ initialLocation, initialTheme, startSignIn }: {
  initialLocation: WorkspaceLocation; initialTheme: Theme; startSignIn: boolean;
}) {
  const [location, setLocation] = useState(initialLocation);
  const [theme, setTheme] = useState(initialTheme);
  const [user, setUser] = useState<User | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [caps, setCaps] = useState(defaultCaps);
  const [auth, setAuth] = useState<AuthMode | null>(startSignIn ? "login" : null);
  const [capsError, setCapsError] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [recent, setRecent] = useState<{ file: File; hint: Language } | null>(null);
  const [upload, setUpload] = useState<{ filename: string; progress: number; busy: boolean } | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);
  const uploadController = useRef<AbortController | null>(null);
  const sessionRevision = useRef(0);
  const content = useRef<HTMLElement>(null);
  const { view } = location;
  const id = view === "workspace" ? location.id : null;
  const isSample = id === sampleId;

  useEffect(() => {
    if (isSample) return;
    const ctrl = new AbortController();
    const revision = sessionRevision.current;
    api.capabilities(ctrl.signal).then((value) => {
      if (!ctrl.signal.aborted) { setCaps(value); setCapsError(false); }
    }).catch(() => { if (!ctrl.signal.aborted) setCapsError(true); });
    api.me(ctrl.signal).then((account) => {
      if (!ctrl.signal.aborted && revision === sessionRevision.current) setUser(account);
    }).catch((cause) => {
      if (!ctrl.signal.aborted && revision === sessionRevision.current && cause instanceof ApiError && cause.status === 401) setUser(null);
    })
      .finally(() => { if (!ctrl.signal.aborted) setCheckingSession(false); });
    return () => ctrl.abort();
  }, [isSample]);

  useEffect(() => {
    function expire() { sessionRevision.current += 1; setUser(null); setCheckingSession(false); }
    window.addEventListener(sessionExpiredEvent, expire);
    return () => window.removeEventListener(sessionExpiredEvent, expire);
  }, []);

  useEffect(() => () => uploadController.current?.abort(), []);
  useEffect(() => {
    function restoreView() {
      if (window.location.pathname !== workspacePath) return;
      const query = new URLSearchParams(window.location.search);
      setLocation(workspaceLocation(query.get("document"), query.get("view")));
      setAuth(query.get("sign-in") === "1" ? "login" : null);
      setStatus(null);
      if (!uploadController.current) { setRecent(null); setUpload(null); setUploadError(null); }
    }
    window.addEventListener("popstate", restoreView);
    return () => window.removeEventListener("popstate", restoreView);
  }, []);

  function navigate(target: WorkspaceLocation, replace = false) {
    const href = workspaceHref(target);
    if (href !== `${window.location.pathname}${window.location.search}`) {
      if (replace) window.history.replaceState(null, "", href);
      else window.history.pushState(null, "", href);
    }
    setLocation(target); setStatus(null); window.scrollTo(0, 0);
    content.current?.focus({ preventScroll: true });
  }

  function toggleTheme() {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    const secure = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${themeCookie}=${next}; Path=${workspacePath}; Max-Age=31536000; SameSite=Lax${secure}`;
  }

  function clearSignInUrl() {
    if (new URLSearchParams(window.location.search).has("sign-in")) {
      window.history.replaceState(null, "", workspaceHref(location));
    }
  }

  async function doUpload(file: File, hint: Language) {
    if (uploadController.current) return;
    navigate({ view: "new" }); setUploadError(null); setUpload({ filename: file.name, progress: 0, busy: true });
    const ctrl = new AbortController(); uploadController.current = ctrl;
    try {
      const saved = await uploadFile(file, (progress) => setUpload({ filename: file.name, progress, busy: true }), ctrl.signal, hint);
      if (ctrl.signal.aborted) return;
      setUpload(null); setRecent(null); navigate({ view: "workspace", id: saved.document_id });
    } catch (cause) {
      if (uploadController.current !== ctrl) return;
      setUpload({ filename: file.name, progress: 0, busy: false });
      if (ctrl.signal.aborted) setUploadError("Upload canceled. Try again when you’re ready.");
      else {
        setUploadError(message(cause));
        if (cause instanceof ApiError && cause.status === 401) setAuth("login");
      }
    } finally { if (uploadController.current === ctrl) uploadController.current = null; }
  }

  function chooseFile(file: File, hint: Language, account = user) {
    if (uploadController.current || signingOut) return;
    setUploadError(null); setRecent(null); setUpload(null);
    if (!/\.(pdf|docx)$/i.test(file.name)) { setUploadError("Choose a PDF (.pdf) or Word document (.docx)."); return; }
    if (!file.size) { setUploadError("This file is empty. Choose another copy."); return; }
    if (file.size > caps.max_upload_mb * 1024 * 1024) { setUploadError(`This file exceeds the ${caps.max_upload_mb} MB upload limit.`); return; }
    setRecent({ file, hint });
    if (!account) { setUpload({ filename: file.name, progress: 0, busy: false }); setAuth("register"); return; }
    void doUpload(file, hint);
  }

  function closeAuth() {
    setAuth(null); clearSignInUrl();
    if (!user && recent) { setRecent(null); setUpload(null); setUploadError(null); }
  }

  function onAuth(account: User) {
    sessionRevision.current += 1;
    setUser(account); setCheckingSession(false); setAuth(null); setCapsError(false); clearSignInUrl();
    if (recent) void doUpload(recent.file, recent.hint);
    if (!isSample) void api.capabilities().then(setCaps).catch(() => {});
  }

  async function liveDemo() {
    navigate({ view: "new" }); setUploadError(null);
    try {
      const [response, account] = await Promise.all([
        fetch("/demo/rental-agreement.pdf"),
        checkingSession ? api.me().catch(() => null) : user,
      ]);
      if (!response.ok) throw new Error("The sample file could not be loaded. Try again.");
      chooseFile(new File([await response.blob()], "Sample Rental Agreement.pdf", { type: "application/pdf" }), "en", account);
    } catch (cause) { setUploadError(message(cause)); }
  }

  async function logout() {
    setSigningOut(true); setStatus(null);
    try {
      await api.logout();
      const controller = uploadController.current;
      uploadController.current = null;
      controller?.abort();
      sessionRevision.current += 1;
      setUser(null); setRecent(null); setUpload(null); setUploadError(null);
      navigate({ view: "new" }, true);
    } catch (cause) { setStatus(message(cause)); }
    finally { setSigningOut(false); }
  }

  const openUpload = () => navigate({ view: "new" });
  const openLibrary = () => navigate({ view: "documents" });
  const sample = () => navigate({ view: "workspace", id: sampleId });
  const needsSession = view === "documents" || (view === "workspace" && !isSample);
  const viewName = view === "new" ? "New analysis" : view === "documents" ? "My documents" : view === "workspace" ?
    (isSample ? "Sample review" : "Agreement review") : view === "guide" ? "How it works" : "Privacy & limits";
  return <div className="workspace-shell" data-theme={theme}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <header className="workspace-header">
      <div className="site-width workspace-nav-row">
        <Brand href={workspacePath} />
        <nav className="workspace-nav" aria-label="Workspace">
          <button type="button" aria-current={view === "new" ? "page" : undefined} onClick={openUpload}><FilePlus2 size={17} aria-hidden="true" /> New analysis</button>
          <button type="button" aria-current={view === "documents" ? "page" : undefined} onClick={openLibrary}><FolderOpen size={17} aria-hidden="true" /> My documents</button>
        </nav>
        <div className="workspace-account">
          <button className="icon-button theme-switch" type="button" aria-label="Dark mode" aria-pressed={theme === "dark"}
            title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"} onClick={toggleTheme}>
            {theme === "dark" ? <Sun size={17} aria-hidden="true" /> : <Moon size={17} aria-hidden="true" />}
          </button>
          {user ? <><span className="user-label" title={user.email}>{user.email}</span>
            <button className="icon-button" type="button" onClick={() => void logout()} disabled={signingOut} aria-label="Sign out" title="Sign out"><LogOut size={17} aria-hidden="true" /></button></> :
            <button className="button button--secondary" type="button" onClick={() => setAuth("login")}><UserRound size={15} aria-hidden="true" /> Sign in</button>}
        </div>
      </div>
      <div className="workspace-path"><div className="site-width workspace-path-inner">
        <div><span>Workspace</span><ChevronRight size={14} aria-hidden="true" /><strong>{viewName}</strong></div>
        <span className="workspace-path-status"><span className="status-dot" aria-hidden="true" />{isSample ? "Fictional document" : "Local-first processing"}</span>
      </div></div>
    </header>
    <main className="site-width workspace-content" id="main-content" ref={content} tabIndex={-1}>
      {status && <Notice error>{status}</Notice>}
      {capsError && !isSample && <Notice error>The API could not be reached. The fictional sample is still available.</Notice>}
      {view === "new" && <UploadScreen caps={caps} upload={upload} onFile={chooseFile} onSample={sample} onPrivacy={() => navigate({ view: "privacy" })}
        cancel={() => uploadController.current?.abort()} error={uploadError} retry={() => { if (recent) chooseFile(recent.file, recent.hint); }} />}
      {needsSession && checkingSession && !user && <div className="card processing-card"><Waiting>Checking your session…</Waiting></div>}
      {needsSession && !checkingSession && !user && <section className="access-screen">
        <div className="workspace-heading"><div><p className="eyebrow">Private workspace</p><h1>{viewName}</h1></div></div>
        <div className="card empty-card"><LockKeyhole size={24} aria-hidden="true" /><h2>Sign in to continue</h2>
          <p>{view === "documents" ? "Only you can see the agreements in your library." : "This link only opens for the agreement’s owner."}</p>
          <button className="button button--primary" type="button" onClick={() => setAuth("login")}>Sign in to your account <ArrowRight size={16} aria-hidden="true" /></button>
        </div>
      </section>}
      {view === "documents" && user && <Library open={(documentId) => navigate({ view: "workspace", id: documentId })} create={openUpload} />}
      {view === "guide" && <HowItWorks onSample={sample} />}
      {view === "privacy" && <PrivacyGuide caps={caps} />}
      {id && (isSample || user) && <Workspace key={id} id={id} caps={caps} demo={isSample ? demo : undefined}
        back={isSample ? openUpload : openLibrary} removed={() => navigate({ view: "documents" }, true)} onLiveDemo={() => void liveDemo()} />}
    </main>
    <footer className="site-width workspace-footer">
      <p>{disclaimer}</p>
      <nav aria-label="Workspace resources">
        <button className="link-button" type="button" onClick={() => navigate({ view: "guide" })}>How it works</button>
        <button className="link-button" type="button" onClick={() => navigate({ view: "privacy" })}>Privacy &amp; limits</button>
      </nav>
    </footer>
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
    {!loading && !items.length && !error && <div className="card empty-card"><span className="feature-icon"><FolderOpen size={22} aria-hidden="true" /></span>
      <h2>No agreements yet</h2><p>Upload a PDF or DOCX to build your document library.</p><button className="button button--primary" onClick={create}>Upload an agreement <ArrowRight size={16}/></button></div>}
    {!!items.length && <ul className="card library-list">{items.map((doc) => <li key={doc.document_id}>
      <button type="button" onClick={() => open(doc.document_id)}><span className="feature-icon"><FileText size={20}/></span><span className="library-name"><strong>{doc.filename}</strong>
        <small>{doc.kind.toUpperCase()} · {doc.page_count ? `${doc.page_count} ${doc.page_count === 1 ? "page" : "pages"} · ` : ""}{new Date(doc.created_at).toLocaleDateString()}</small></span>
        <span className={`tag${doc.status === "ready" ? " tag--success" : doc.status === "failed" ? " tag--high" : ""}`}>
          {doc.status === "ready" ? doc.latest_analysis_id ? "Review saved" : "Ready" : doc.status === "failed" ? "Needs attention" : "Processing"}</span><ChevronRight size={18}/></button>
    </li>)}</ul>}
    {cursor && <button className="button button--secondary" type="button" disabled={loading} onClick={() => void more()}>Load more documents</button>}
  </section>;
}
