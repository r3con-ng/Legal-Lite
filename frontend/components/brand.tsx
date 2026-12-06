import Link from "next/link";

export function Brand({ href = "/" }: { href?: string }) {
  return <Link href={href} className="brand">
    <svg width="31" height="31" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <path d="M11 27H5V10h6M21 5h6v17h-6M11 24V6h10v18H11Z" stroke="currentColor" strokeWidth="1.65" />
      <path d="M14 12h4m-4 4h4m-4 4h3" stroke="currentColor" strokeWidth="1.45" />
    </svg>
    <span>Legal Lite</span>
  </Link>;
}
