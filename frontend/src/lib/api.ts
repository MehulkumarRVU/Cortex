import type {
  AuditEvent,
  AuthResult,
  CreatedInvitation,
  DocumentRecord,
  Invitation,
  Member,
  ReportItem,
  ResearchHistoryItem,
  ResearchResult,
  User,
  Workspace,
  WorkspaceAnalytics,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api";
const ACCESS_TOKEN_KEY = "cortex-access-token";
const REFRESH_TOKEN_KEY = "cortex-refresh-token";

let activeAccessToken: string | null = null;
let activeRefreshToken: string | null = null;
let refreshInFlight: Promise<string | null> | null = null;

export function setSessionTokens(accessToken: string, refreshToken: string) {
  activeAccessToken = accessToken;
  activeRefreshToken = refreshToken;
  window.localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  window.localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
}

export function restoreSessionTokens() {
  activeAccessToken = window.localStorage.getItem(ACCESS_TOKEN_KEY);
  activeRefreshToken = window.localStorage.getItem(REFRESH_TOKEN_KEY);
  return { accessToken: activeAccessToken, refreshToken: activeRefreshToken };
}

export function clearSessionTokens() {
  activeAccessToken = null;
  activeRefreshToken = null;
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
}

async function rotateAccessToken(): Promise<string | null> {
  if (!activeRefreshToken) return null;
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: activeRefreshToken }),
  })
    .then(async (response) => {
      if (!response.ok) {
        clearSessionTokens();
        return null;
      }
      const session = (await response.json()) as {
        access_token: string;
        refresh_token: string;
      };
      setSessionTokens(session.access_token, session.refresh_token);
      return session.access_token;
    })
    .catch(() => {
      clearSessionTokens();
      return null;
    })
    .finally(() => {
      refreshInFlight = null;
    });
  return refreshInFlight;
}

async function authorizedFetch(
  path: string,
  token?: string,
  init: RequestInit = {},
): Promise<Response> {
  const headers = new Headers(init.headers);
  const authToken = activeAccessToken ?? token;
  if (authToken) headers.set("Authorization", `Bearer ${authToken}`);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (
    response.status !== 401 ||
    !authToken ||
    ["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout", "/auth/accept-invitation"].includes(path)
  ) {
    return response;
  }
  const renewedToken = await rotateAccessToken();
  if (!renewedToken) return response;
  headers.set("Authorization", `Bearer ${renewedToken}`);
  return fetch(`${API_BASE}${path}`, { ...init, headers });
}

async function request<T>(
  path: string,
  token?: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await authorizedFetch(path, token, init);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as
      | { detail?: unknown }
      | null;
    const detail = body?.detail;
    let message: string;
    if (typeof detail === "string") {
      message = detail;
    } else if (Array.isArray(detail)) {
      message = detail
        .map((entry) => {
          if (typeof entry === "string") return entry;
          if (!entry || typeof entry !== "object") return "";
          const issue = entry as Record<string, unknown>;
          const description = typeof issue.msg === "string" ? issue.msg : "";
          const location = Array.isArray(issue.loc)
            ? issue.loc.filter((part) => typeof part === "string" || typeof part === "number").join(".")
            : "";
          return location && description ? `${location}: ${description}` : description;
        })
        .filter(Boolean)
        .join("; ");
    } else {
      message = detail && typeof detail === "object"
        ? JSON.stringify(detail)
        : "";
    }
    throw new Error(message || `Request failed (${response.status}).`);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function authenticate(
  mode: "login" | "register",
  values: { email: string; password: string; workspaceName: string },
) {
  const path = mode === "login" ? "/auth/login" : "/auth/register";
  const body =
    mode === "login"
      ? { email: values.email, password: values.password }
      : {
          email: values.email,
          password: values.password,
          workspace_name: values.workspaceName,
        };
  return request<AuthResult>(path, undefined, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export const acceptInvitation = (invitationToken: string, password: string) =>
  request<AuthResult>("/auth/accept-invitation", undefined, {
    method: "POST",
    body: JSON.stringify({ token: invitationToken, password }),
  });

export const changePassword = (
  accessToken: string,
  currentPassword: string,
  newPassword: string,
) =>
  request<AuthResult>("/auth/change-password", accessToken, {
    method: "POST",
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  });

export const logout = (accessToken: string, refreshToken: string) =>
  request<void>("/auth/logout", accessToken, {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });

export const getCurrentUser = (token: string) =>
  request<User>("/auth/me", token);
export const getWorkspace = (token: string) =>
  request<Workspace>("/workspaces/current", token);
export const renameWorkspace = (token: string, name: string) =>
  request<Workspace>("/workspaces/current", token, {
    method: "PATCH",
    body: JSON.stringify({ name }),
  });
export const getMembers = (token: string) =>
  request<Member[]>("/workspaces/current/members", token);
export const getInvitations = (token: string) =>
  request<Invitation[]>("/workspaces/current/invitations", token);
export const createInvitation = (token: string, email: string, role: string) =>
  request<CreatedInvitation>("/workspaces/current/invitations", token, {
    method: "POST",
    body: JSON.stringify({ email, role }),
  });
export const revokeInvitation = (token: string, id: number) =>
  request<void>(`/workspaces/current/invitations/${id}`, token, { method: "DELETE" });
export const updateMemberRole = (token: string, id: number, role: string) =>
  request<Member>(`/workspaces/current/members/${id}`, token, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
export const removeMember = (token: string, id: number) =>
  request<void>(`/workspaces/current/members/${id}`, token, { method: "DELETE" });
export const getAnalytics = (token: string) =>
  request<WorkspaceAnalytics>("/admin/analytics", token);
export const getAuditEvents = (token: string) =>
  request<AuditEvent[]>("/admin/audit-logs?limit=100", token);

export const getDocuments = (token: string) =>
  request<DocumentRecord[]>("/documents", token);

export function uploadDocument(token: string, file: File) {
  const body = new FormData();
  body.append("file", file);
  return request<DocumentRecord>("/documents/upload", token, {
    method: "POST",
    body,
  });
}

export const deleteDocument = (token: string, id: number) =>
  request<void>(`/documents/${id}`, token, { method: "DELETE" });
export const reprocessDocument = (token: string, id: number) =>
  request<DocumentRecord>(`/documents/${id}/reprocess`, token, { method: "POST" });

export const askResearch = (token: string, question: string) =>
  request<ResearchResult>("/research", token, {
    method: "POST",
    body: JSON.stringify({ question }),
  });
export const getResearchHistory = (token: string) =>
  request<ResearchHistoryItem[]>("/research/history", token);
export const getResearch = (token: string, id: number) =>
  request<ResearchResult>(`/research/history/${id}`, token);
export const createReport = (token: string, researchId: number, title?: string) =>
  request<ReportItem>("/reports", token, {
    method: "POST",
    body: JSON.stringify({ research_id: researchId, title }),
  });
export const getReports = (token: string) =>
  request<ReportItem[]>("/reports", token);

export async function downloadFile(
  token: string,
  path: string,
  fallbackName: string,
): Promise<void> {
  const response = await authorizedFetch(path, token);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as
      | { detail?: string }
      | null;
    throw new Error(body?.detail ?? `Download failed (${response.status}).`);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filenameMatch = disposition.match(/filename="([^"]+)"/);
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filenameMatch?.[1] ?? fallbackName;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const downloadReport = (token: string, id: number, format: "pdf" | "md") =>
  downloadFile(
    token,
    `/reports/${id}/download?file_format=${format}`,
    `cortex-report.${format}`,
  );
export const downloadSource = (token: string, id: number, filename: string) =>
  downloadFile(token, `/documents/${id}/download`, filename);
