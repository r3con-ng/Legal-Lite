import type { Metadata } from "next";
import { cookies } from "next/headers";
import { WorkspaceApp } from "../../components/workspace-app";
import { themeCookie, workspaceLocation } from "../../lib/routes";
import "./workspace.css";

export const metadata: Metadata = {
  title: "Workspace · Legal Lite",
  robots: { index: false, follow: false },
};

export default async function WorkspacePage({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [query, preferences] = await Promise.all([searchParams, cookies()]);
  return <WorkspaceApp
    initialLocation={workspaceLocation(query.document, query.view)}
    initialTheme={preferences.get(themeCookie)?.value === "dark" ? "dark" : "light"}
    startSignIn={query["sign-in"] === "1"}
  />;
}
