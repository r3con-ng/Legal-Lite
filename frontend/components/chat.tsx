"use client";

import { BookOpen, FileText, MessageCircle, MessageSquareText, Plus, Send } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, type Answer, type ChatMessage, type ChatSession, type Citation, type DemoFixture, type Language, message } from "../lib/api";
import { Notice, Waiting } from "./ui";

const prompts = {
  en: ["When is my deposit returned?", "Who pays for repairs?", "What notice is needed to end the tenancy?"],
  hi: ["मेरी जमा राशि कब वापस होगी?", "मरम्मत का खर्च कौन देगा?", "किरायेदारी समाप्त करने के लिए कितना नोटिस चाहिए?"],
};

export function ChatPanel({ docId, analysisId, lang, demo, suggested, onClearSuggestion, onCitation }: {
  docId: string; analysisId: string; lang: Language; demo?: DemoFixture; suggested: string;
  onClearSuggestion: () => void; onCitation: (citation: Citation) => void;
}) {
  const [input, setInput] = useState(suggested);
  const [current, setCurrent] = useState<string | null>(null);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(!demo);
  const [sending, setSending] = useState(false);
  const [pending, setPending] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [retryHistory, setRetryHistory] = useState(0);
  const log = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (demo) return;
    const controller = new AbortController();
    async function load() {
      try {
        const saved = await api.sessions(docId, analysisId, controller.signal);
        if (controller.signal.aborted) return;
        setSessions(saved);
        if (saved.length) {
          const latest = await api.history(docId, saved[0].session_id, controller.signal);
          if (!controller.signal.aborted) { setCurrent(latest.session_id); setMessages(latest.messages); }
        }
      } catch (cause) { if (!controller.signal.aborted) setError(message(cause)); }
      finally { if (!controller.signal.aborted) setLoading(false); }
    }
    void load();
    return () => controller.abort();
  }, [analysisId, demo, docId, retryHistory]);

  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight; }, [messages, pending]);

  async function openHistory(id: string) {
    setError(null);
    if (!id) { setCurrent(null); setMessages([]); setInput(""); return; }
    setLoading(true);
    try {
      const saved = await api.history(docId, id);
      setCurrent(saved.session_id); setMessages(saved.messages); setInput("");
    } catch (cause) { setError(message(cause)); }
    finally { setLoading(false); }
  }

  function demoAnswer(question: string): Answer {
    const topic = /^.{0,200}$/s.test(question) ? question.toLowerCase() : "";
    const selected = demo?.examples.find((entry) => Object.values(entry.questions).some((text) => text.toLowerCase() === topic));
    if (selected) return selected.answers[lang];
    return { session_id: "sample", message_id: "sample-answer", analysis_id: analysisId, insufficient_evidence: true, citations: [],
      answer: lang === "en" ? "The offline sample includes prepared answers only. Try one of the suggested questions, or sign in to ask about your own agreement." :
        "ऑफ़लाइन नमूने में केवल तैयार जवाब हैं। सुझाया गया सवाल आज़माएँ या अपने समझौते के लिए साइन इन करें।" };
  }

  async function ask(event: FormEvent) {
    event.preventDefault();
    const question = input.trim();
    if (question.length < 2 || sending || loading) return;
    setSending(true); setError(null); setPending(question);
    try {
      const answer = demo ? demoAnswer(question) : await api.ask(docId, analysisId, current, question, lang);
      const date = new Date().toISOString();
      setMessages((prev) => [...prev,
        { role: "user", content: question, message_id: `${date}-user`, citations: [], insufficient_evidence: false, created_at: date },
        { role: "assistant", content: answer.answer, message_id: demo ? `${date}-answer` : answer.message_id,
          citations: answer.citations, insufficient_evidence: answer.insufficient_evidence, created_at: date },
      ]);
      if (!demo) {
        if (!current) setSessions((previous) => [{ session_id: answer.session_id, analysis_id: answer.analysis_id, created_at: date, updated_at: date }, ...previous]);
        setCurrent(answer.session_id);
      }
      setInput(""); onClearSuggestion();
    } catch (cause) { setError(message(cause)); }
    finally { setPending(""); setSending(false); }
  }

  const quick = demo ? demo.examples.map((example) => example.questions[lang]) : prompts[lang];
  return <section className="card chat-card" aria-label="Document chat">
    <div className="section-heading chat-top">
      <span className="feature-icon"><MessageCircle size={20} /></span>
      <div><h2>Ask this agreement</h2><p>{demo ? "Prepared offline answers for this fictional agreement." : "Answers refer to this document and any relevant legal background. Chat stays local."}</p></div>
      {!demo && <div className="history-picker">
        <select aria-label="Chat conversation" value={current ?? ""} disabled={loading || sending} onChange={(event) => void openHistory(event.target.value)}>
          <option value="">New conversation</option>
          {sessions.map((session, index) => <option value={session.session_id} key={session.session_id}>Conversation {sessions.length - index} · {new Date(session.updated_at).toLocaleDateString()}</option>)}
        </select>
        {current && <button type="button" className="icon-button" aria-label="New conversation" disabled={loading || sending} onClick={() => void openHistory("")}><Plus size={18} /></button>}
      </div>}
    </div>
    <div className="chat-log" ref={log} role="log" aria-live="polite">
      {loading && <Waiting>Loading conversation…</Waiting>}
      {!loading && !messages.length && !pending && <div className="chat-empty"><span className="feature-icon"><MessageSquareText size={20} aria-hidden="true" /></span>
        <h3>What would you like to understand?</h3><p>Start with a specific term, amount, responsibility, or deadline.</p></div>}
      {messages.map((item) => <article key={item.message_id} className={`chat-message chat-message--${item.role}`}>
        <span className="chat-byline">{item.role === "user" ? "You" : "Legal Lite"}</span>
        <p>{item.content}</p>
        {item.insufficient_evidence && <small>Limited evidence · Check the original wording.</small>}
        {!!item.citations.length && <div className="citation-row">{item.citations.map((citation, index) => <button
          type="button" className="citation-chip" onClick={() => onCitation(citation)} key={`${citation.clause_id || citation.source_id}-${index}`} title={citation.excerpt}>
          {citation.type === "document_clause" ? <FileText size={13} /> : <BookOpen size={13} />}
          {citation.type === "document_clause" ? `Page ${citation.page_number}` : "Legal background"}
        </button>)}</div>}
      </article>)}
      {pending && <><article className="chat-message chat-message--user"><span className="chat-byline">You</span><p>{pending}</p></article><Waiting>Checking the evidence…</Waiting></>}
    </div>
    <div className="suggestions" aria-label="Suggested questions">{quick.map((text) => <button key={text} type="button" disabled={loading || sending}
      onClick={() => { setInput(text); inputRef.current?.focus(); }}>{text}</button>)}</div>
    {error && <Notice error>{error} {!messages.length && !input && !demo && <button className="link-button" type="button" onClick={() => { setLoading(true); setError(null); setRetryHistory((n) => n + 1); }}>Retry history</button>}</Notice>}
    <form onSubmit={ask} className="chat-form">
      <textarea ref={inputRef} aria-label="Question about this agreement" placeholder={lang === "en" ? "Ask a question about this agreement…" : "इस समझौते के बारे में सवाल पूछें…"}
        rows={2} maxLength={2000} value={input} onChange={(event) => setInput(event.target.value)} disabled={sending || loading} />
      <button className="button button--primary" type="submit" disabled={input.trim().length < 2 || sending || loading}>Ask <Send size={16} /></button>
    </form>
  </section>;
}
