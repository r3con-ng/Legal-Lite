"use client";

import { AlertCircle, LoaderCircle, X } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";

export function Notice({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return <div className={`notice ${error ? "notice--error" : ""}`} role={error ? "alert" : undefined}>
    <AlertCircle size={17} aria-hidden="true" /><div>{children}</div>
  </div>;
}

export function Waiting({ children }: { children: ReactNode }) {
  return <p className="waiting" role="status"><LoaderCircle size={19} className="spin" aria-hidden="true" />{children}</p>;
}

export function Modal({ heading, close, children }: { heading: string; close: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { const node = dialog.current; node?.showModal(); return () => node?.close(); }, []);
  return <dialog ref={dialog} className="dialog" aria-label={heading} onCancel={(event) => { event.preventDefault(); close(); }}>
    <div className="dialog-heading"><h2>{heading}</h2><button className="icon-button" type="button" onClick={close} aria-label="Close"><X size={19} /></button></div>
    {children}
  </dialog>;
}
