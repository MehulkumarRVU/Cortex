export type User = {
  id: number;
  email: string;
  role: string;
  workspace_id: number;
};

export type Workspace = {
  id: number;
  name: string;
};

export type DocumentRecord = {
  id: number;
  filename: string;
  status: string;
  error_message: string | null;
  chunk_count: number;
  created_at: string;
};

export type Citation = {
  index: number;
  document_id: number;
  filename: string;
  locator: string;
  excerpt: string;
  score: number;
};

export type ResearchResult = {
  id: number | null;
  answer: string;
  mode: string;
  citations: Citation[];
  plan: string[];
};

export type AuthResult = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: User;
};

export type Invitation = {
  id: number;
  email: string;
  role: string;
  expires_at: string;
  created_at: string;
};

export type Member = {
  id: number;
  email: string;
  role: string;
  created_at: string;
};

export type CreatedInvitation = Omit<Invitation, "created_at"> & {
  token: string;
};

export type AuditEvent = {
  id: number;
  user_id: number | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
};

export type WorkspaceAnalytics = {
  documents: number;
  passages: number;
  members: number;
  research_sessions: number;
  failed_documents: number;
};

export type ResearchHistoryItem = {
  id: number;
  question: string;
  answer: string;
  mode: string;
  created_at: string;
};

export type ReportItem = {
  id: number;
  title: string;
  created_at: string;
};
