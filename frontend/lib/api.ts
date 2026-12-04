export type Language = "en" | "hi";
export type JobStatus = "queued" | "processing" | "completed" | "failed";
export type Category = "rent" | "deposit" | "maintenance" | "termination" | "notice" | "penalty" | "renewal" | "liability" | "dispute_resolution" | "other";
export type Level = "high" | "medium" | "low";
export type Provider = "local" | "cloud";

export interface User {
  user_id: string;
  email: string;
  created_at: string;
}

export interface Capabilities {
  max_upload_mb: number;
  max_document_pages: number;
  cloud_available: boolean;
  cloud_display_name: string | null;
}

export interface Uploaded {
  document_id: string;
  filename: string;
  status: "uploaded" | "processing" | "ready" | "failed";
}

export interface DocumentInfo extends Uploaded {
  kind: "pdf" | "docx";
  mime_type: string;
  size_bytes: number;
  page_count: number | null;
  language_hint: Language | null;
  created_at: string;
  latest_analysis_id: string | null;
  error_code: string | null;
}

export interface DocumentList { items: DocumentInfo[]; next_cursor: string | null }

export interface SourcePage {
  page_number: number;
  text: string;
  extraction_method: "native_pdf" | "ocr" | "docx" | "no_text";
  quality: "good" | "low" | "empty";
  ocr_confidence: number | null;
}

export interface Explanation { plain_language: string; key_points: string[]; uncertain: boolean }

export interface Clause {
  clause_id: string;
  position: number;
  title: string;
  category: Category;
  page_start: number;
  page_end: number;
  offset_start: number;
  offset_end: number;
  original_text: string;
  explanations: Partial<Record<Language, Explanation>>;
}

export interface Observation {
  observation_id: string;
  clause_id: string;
  page_number: number;
  category: "contractual_ambiguity" | "commercial_concern" | "legal_concern";
  level: Level;
  title: string;
  reason: string;
  supporting_excerpt: string;
  suggested_question: string;
  legal_source_ids: string[];
  confidence: "high" | "moderate" | "low";
  origin: "rule" | "model";
}

export interface AnalysisJob { analysis_id: string; status: JobStatus }

export interface Analysis extends AnalysisJob {
  document_id: string;
  created_at: string;
  completed_at: string | null;
  options: { languages: Language[]; include_risk_observations: boolean; inference: { provider: Provider; cloud_consent: boolean } };
  model_provider: Provider | "fallback" | null;
  model_name: string | null;
  used_fallback: boolean;
  summary: Partial<Record<Language, string>> | null;
  clause_ids: string[];
  observations: Observation[];
  legal_source_ids: string[];
  error_code: string | null;
}

export interface LegalSource {
  source_id: string;
  title: string;
  publisher: string;
  url: string;
  jurisdiction: string;
  document_type: string;
  provision: string;
  version_metadata: Record<string, string>;
  overview: string;
}

export interface Citation {
  type: "document_clause" | "legal_source";
  clause_id: string | null;
  page_number: number | null;
  source_id: string | null;
  excerpt: string;
}

export interface ChatSession { session_id: string; analysis_id: string; created_at: string; updated_at: string }
export interface ChatMessage {
  message_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  insufficient_evidence: boolean;
  created_at: string;
}
export interface ChatHistory extends ChatSession { messages: ChatMessage[] }
export interface Answer {
  session_id: string;
  message_id: string;
  analysis_id: string;
  answer: string;
  insufficient_evidence: boolean;
  citations: Citation[];
}
export interface Report { report_id: string; status: JobStatus; expires_at: string; error_code: string | null }

export interface DemoExample {
  topic: string;
  questions: Record<Language, string>;
  answers: Record<Language, Answer>;
}
export interface DemoFixture {
  document: DocumentInfo;
  analysis: Analysis;
  clauses: Clause[];
  pages: SourcePage[];
  sources: LegalSource[];
  examples: DemoExample[];
}

const base = "/api/v1";
export const sessionExpiredEvent = "legal-lite:session-expired";

export class ApiError extends Error {
  constructor(message: string, public readonly status: number, public readonly code: string) { super(message); }
}

function readError(body: unknown, status: number, notifySession = true): ApiError {
  const error = (body as { error?: { code?: string; message?: string } } | undefined)?.error;
  if (notifySession && status === 401 && error?.code === "AUTH_REQUIRED" && typeof window !== "undefined") {
    window.dispatchEvent(new Event(sessionExpiredEvent));
  }
  const message = status === 413 ? "This upload is too large." : status === 401 ? "Sign in to continue." :
    status >= 500 ? "The service is unavailable. Check your connection and try again." : "The request could not be completed.";
  return new ApiError(error?.message || message, status, error?.code || "REQUEST_FAILED");
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const result = await fetch(base + path, {
    credentials: "same-origin", cache: "no-store", ...options,
    headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
  });
  if (result.status === 204) return undefined as T;
  const json = await result.json().catch(() => undefined);
  if (!result.ok || !json || typeof json !== "object" || !("data" in json)) {
    throw readError(json, result.status, path !== "/auth/me");
  }
  return json.data as T;
}

const doc = (id: string) => `/documents/${encodeURIComponent(id)}`;
const analysis = (id: string) => `/analyses/${encodeURIComponent(id)}`;
const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const api = {
  me: (signal?: AbortSignal) => request<User>("/auth/me", { signal }),
  capabilities: (signal?: AbortSignal) => request<Capabilities>("/capabilities", { signal }),
  auth: (mode: "register" | "login", email: string, password: string) => request<User>(`/auth/${mode}`, post({ email, password })),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  documents: (cursor?: string | null, signal?: AbortSignal) => request<DocumentList>(`/documents${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, { signal }),
  document: (id: string, signal?: AbortSignal) => request<DocumentInfo>(doc(id), { signal }),
  deleteDocument: (id: string) => request<void>(doc(id), { method: "DELETE" }),
  pages: (id: string, signal?: AbortSignal) => request<SourcePage[]>(`${doc(id)}/pages`, { signal }),
  preview: (id: string, page: number) => `${base}${doc(id)}/pages/${page}/preview`,
  analyze: (id: string, provider: Provider, consent: boolean) => request<AnalysisJob>(`${doc(id)}/analyze`, post({
    languages: ["en", "hi"], include_risk_observations: true, inference: { provider, cloud_consent: consent },
  })),
  analysis: (id: string, signal?: AbortSignal) => request<Analysis>(analysis(id), { signal }),
  clauses: (id: string, signal?: AbortSignal) => request<Clause[]>(`${analysis(id)}/clauses`, { signal }),
  source: (id: string, signal?: AbortSignal) => request<LegalSource>(`/legal-sources/${encodeURIComponent(id)}`, { signal }),
  sessions: (id: string, analysisId: string, signal?: AbortSignal) => request<ChatSession[]>(`${doc(id)}/chat?analysis_id=${encodeURIComponent(analysisId)}`, { signal }),
  history: (id: string, session: string, signal?: AbortSignal) => request<ChatHistory>(`${doc(id)}/chat/${encodeURIComponent(session)}`, { signal }),
  ask: (id: string, analysisId: string, session: string | null, message: string, language: Language) => request<Answer>(`${doc(id)}/chat`,
    post({ analysis_id: analysisId, session_id: session, message, language })),
  createReport: (id: string) => request<Report>(`${analysis(id)}/reports`, { method: "POST" }),
  report: (id: string, signal?: AbortSignal) => request<Report>(`/reports/${encodeURIComponent(id)}`, { signal }),
};

export function uploadFile(file: File, progress: (percent: number) => void, signal: AbortSignal, language?: Language) {
  return new Promise<Uploaded>((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason);
    const xhr = new XMLHttpRequest();
    const cancel = () => xhr.abort();
    signal.addEventListener("abort", cancel, { once: true });
    xhr.open("POST", `${base}/documents/upload`);
    xhr.timeout = 90_000;
    xhr.upload.onprogress = (event) => { if (event.lengthComputable) progress(Math.round(event.loaded / event.total * 100)); };
    xhr.onload = () => {
      let body;
      try { body = JSON.parse(xhr.responseText); } catch { /* A proxy can return non-JSON. */ }
      if (xhr.status === 202 && body?.data) resolve(body.data);
      else reject(readError(body, xhr.status));
    };
    xhr.onerror = xhr.ontimeout = () => reject(new ApiError("Upload interrupted. Check your connection and retry.", 0, "NETWORK_ERROR"));
    xhr.onabort = () => reject(signal.reason);
    xhr.onloadend = () => signal.removeEventListener("abort", cancel);
    const form = new FormData();
    form.append("file", file);
    if (language) form.append("language_hint", language);
    xhr.send(form);
  });
}

export async function downloadReport(id: string, signal?: AbortSignal) {
  const result = await fetch(`${base}/reports/${encodeURIComponent(id)}/download`, { cache: "no-store", signal });
  if (!result.ok) throw readError(await result.json().catch(() => undefined), result.status);
  const href = URL.createObjectURL(await result.blob());
  const element = Object.assign(document.createElement("a"), { href, download: "legal-lite-review.pdf" });
  document.body.appendChild(element);
  element.click();
  element.remove();
  window.setTimeout(() => URL.revokeObjectURL(href), 1000);
}

function pause(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason);
    const cancel = () => { window.clearTimeout(timer); reject(signal.reason); };
    const timer = window.setTimeout(() => { signal.removeEventListener("abort", cancel); resolve(); }, ms);
    signal.addEventListener("abort", cancel, { once: true });
  });
}

export async function poll<T>(load: () => Promise<T>, finished: (data: T) => boolean,
  update: (data: T) => void, signal: AbortSignal, timeout = 360_000): Promise<T> {
  const deadline = Date.now() + timeout;
  while (!signal.aborted) {
    const value = await load();
    if (signal.aborted) throw signal.reason;
    update(value);
    if (finished(value)) return value;
    if (Date.now() >= deadline) throw new Error("This is taking longer than expected. Refresh to check the latest status.");
    await pause(1400, signal);
  }
  throw signal.reason;
}

export function message(error: unknown) {
  return error instanceof TypeError ? "The service could not be reached. Check your connection and try again." :
    error instanceof Error ? error.message : "Something went wrong. Try again.";
}

export const jobErrors: Record<string, string> = {
  NO_READABLE_TEXT: "No readable text was found. If this is a scan, try a clearer copy or a searchable PDF.",
  PAGE_LIMIT_EXCEEDED: "This document exceeds the configured page limit.",
  EXTRACTED_TEXT_LIMIT: "There is too much text in this agreement to process at once.",
  EXTRACTION_TIMEOUT: "Extraction timed out. Try a smaller file or a clearer scan.",
  EXTRACTION_FAILED: "The document could not be read. Try exporting it again.",
  INVALID_PDF: "The PDF could not be read. Export a fresh copy and try again.",
  INVALID_DOCX: "The Word document could not be read. Try exporting it to PDF.",
  JOB_INTERRUPTED: "The service stopped processing before this finished. You can try again.",
  MODEL_UNAVAILABLE: "The selected model was unavailable. Nothing was sent to another provider. Try local analysis or retry later.",
  ANALYSIS_FAILED: "The analysis could not be completed. Please try again.",
  REPORT_FAILED: "The report could not be generated. Please try again.",
};

export const categoryLabel: Record<Category, string> = {
  rent: "Rent", deposit: "Deposit", maintenance: "Maintenance", termination: "Termination", notice: "Notice",
  penalty: "Penalty", renewal: "Renewal", liability: "Liability", dispute_resolution: "Dispute resolution", other: "General terms",
};

export const disclaimer = "For document understanding only. Not legal advice or a determination of legality, validity, or enforceability.";
