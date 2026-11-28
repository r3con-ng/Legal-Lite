export const workspacePath = "/workspace";
export const sampleId = "sample";
export const sampleHref = `${workspacePath}?document=${sampleId}`;
export const signInHref = `${workspacePath}?sign-in=1`;
export const privacyHref = `${workspacePath}?view=privacy`;

export const themeCookie = "legal_lite_theme";
export type Theme = "light" | "dark";

export type WorkspaceLocation = { view: "workspace"; id: string } | { view: "new" | "documents" | "guide" | "privacy" };

export function workspaceLocation(id: unknown, view: unknown): WorkspaceLocation {
  if (typeof id === "string" && (id === sampleId || /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id))) {
    return { view: "workspace", id };
  }
  if (view === "documents" || view === "guide" || view === "privacy") return { view };
  return { view: "new" };
}

export function workspaceHref(location: WorkspaceLocation) {
  if (location.view === "new") return workspacePath;
  return location.view === "workspace" ? `${workspacePath}?document=${encodeURIComponent(location.id)}` : `${workspacePath}?view=${location.view}`;
}
