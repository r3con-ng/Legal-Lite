import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "Legal Lite — Read between the legal lines",
  description: "Understand an Indian rental agreement with plain-language explanations, source-linked review prompts, and private, local-first processing.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
