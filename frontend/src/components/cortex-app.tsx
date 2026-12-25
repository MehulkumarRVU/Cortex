"use client";

import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronDown,
  Command,
  Copy,
  Download,
  FileArchive,
  FileSpreadsheet,
  FileText,
  History,
  Fingerprint,
  FolderOpen,
  Layers3,
  LoaderCircle,
  LockKeyhole,
  LogOut,
  MailPlus,
  MoreHorizontal,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  UserRound,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import {
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  askResearch,
  acceptInvitation,
  authenticate,
  changePassword,
  clearSessionTokens,
  createInvitation,
  createReport,
  downloadReport,
  downloadSource,
  deleteDocument,
  getAnalytics,
  getAuditEvents,
  getCurrentUser,
  getDocuments,
  getInvitations,
  getMembers,
  getReports,
  getResearch,
  getResearchHistory,
  getWorkspace,
  logout,
  reprocessDocument,
  removeMember,
  renameWorkspace,
  restoreSessionTokens,
  revokeInvitation,
  setSessionTokens,
  updateMemberRole,
  uploadDocument,
} from "@/lib/api";
import type {
  AuditEvent,
  Citation,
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
} from "@/lib/types";

type View = "overview" | "library" | "research" | "reports" | "admin";
type Notice = { tone: "error" | "success"; message: string };

const navItems: { id: View; label: string; icon: typeof Layers3 }[] = [
  { id: "overview", label: "Overview", icon: Layers3 },
  { id: "library", label: "Knowledge library", icon: FolderOpen },
  { id: "research", label: "AI research", icon: Sparkles },
  { id: "reports", label: "Reports & history", icon: BookOpen },
  { id: "admin", label: "Administration", icon: Settings2 },
];

const viewCopy: Record<View, { eyebrow: string; title: string; description: string }> = {
  overview: {
    eyebrow: "YOUR INTELLIGENCE HUB",
    title: "Knowledge, in orbit.",
    description:
      "A clear view of the information your team can trust and explore.",
  },
  library: {
    eyebrow: "SOURCE MATERIAL",
    title: "Knowledge library",
    description:
      "Bring your team’s documents together. Every indexed passage keeps its source.",
  },
  research: {
    eyebrow: "EVIDENCE-FIRST AI",
    title: "Research workspace",
    description:
      "Ask a question, explore the evidence, and keep every source within reach.",
  },
  reports: {
    eyebrow: "SAVED WORK",
    title: "Reports & history",
    description: "Pick up an investigation or export the evidence for your team.",
  },
  admin: {
    eyebrow: "WORKSPACE CONTROL",
    title: "Workspace settings",
    description: "Manage workspace access, invitations, and activity.",
  },
};

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(value));
}

function initials(email: string) {
  return email.slice(0, 1).toUpperCase();
}

export default function CortexApp() {
  const [view, setView] = useState<View>("overview");
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [researchHistory, setResearchHistory] = useState<ResearchHistoryItem[]>([]);
  const [inviteToken, setInviteToken] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [query, setQuery] = useState("");
  const [researchResult, setResearchResult] = useState<ResearchResult | null>(null);
  const [isResearching, setIsResearching] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [documentFilter, setDocumentFilter] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  const loadWorkspace = useCallback(async (accessToken: string) => {
    const [currentUser, currentWorkspace, currentDocuments, history] = await Promise.all([
      getCurrentUser(accessToken),
      getWorkspace(accessToken),
      getDocuments(accessToken),
      getResearchHistory(accessToken),
    ]);
    setUser(currentUser);
    setWorkspace(currentWorkspace);
    setDocuments(currentDocuments);
    setResearchHistory(history);
  }, []);

  useEffect(() => {
    let active = true;
    const timeout = window.setTimeout(() => {
      const { accessToken: savedToken } = restoreSessionTokens();
      const tokenFromInvite = new URLSearchParams(window.location.search).get("invite");
      if (tokenFromInvite) {
        setInviteToken(tokenFromInvite);
        window.history.replaceState({}, "", window.location.pathname);
      }
      if (!savedToken) {
        setBooting(false);
        return;
      }
      void loadWorkspace(savedToken)
        .then(() => {
          if (active) setToken(savedToken);
        })
        .catch(() => {
          clearSessionTokens();
        })
        .finally(() => {
          if (active) setBooting(false);
        });
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timeout);
    };
  }, [loadWorkspace]);

  useEffect(() => {
    if (!notice) return;
    const timeout = window.setTimeout(() => setNotice(null), 4200);
    return () => window.clearTimeout(timeout);
  }, [notice]);

  const processingDocuments = documents.some(
    (document) => document.status === "queued" || document.status === "processing",
  );
  useEffect(() => {
    if (!token || !processingDocuments) return;
    let active = true;
    const interval = window.setInterval(() => {
      void getDocuments(token)
        .then((currentDocuments) => {
          if (active) setDocuments(currentDocuments);
        })
        .catch((error: unknown) => {
          if (active) {
            setNotice({
              tone: "error",
              message: error instanceof Error ? error.message : "Document status could not be refreshed.",
            });
          }
        });
    }, 2500);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [token, processingDocuments]);

  const totalChunks = useMemo(
    () => documents.reduce((sum, document) => sum + document.chunk_count, 0),
    [documents],
  );
  const filteredDocuments = useMemo(() => {
    const search = documentFilter.trim().toLowerCase();
    return search
      ? documents.filter((document) => document.filename.toLowerCase().includes(search))
      : documents;
  }, [documentFilter, documents]);

  async function handleAuthenticate(
    mode: "login" | "register",
    values: { email: string; password: string; workspaceName: string },
  ) {
    const result = await authenticate(mode, values);
    setSessionTokens(result.access_token, result.refresh_token);
    await loadWorkspace(result.access_token);
    setToken(result.access_token);
    setNotice({ tone: "success", message: "Your workspace is ready." });
  }

  async function handleAcceptInvitation(password: string) {
    if (!inviteToken) throw new Error("The invitation link is missing or invalid.");
    const result = await acceptInvitation(inviteToken, password);
    setSessionTokens(result.access_token, result.refresh_token);
    await loadWorkspace(result.access_token);
    setToken(result.access_token);
    setInviteToken(null);
    setNotice({ tone: "success", message: "You’ve joined the workspace." });
  }

  function signOut() {
    const refreshToken = window.localStorage.getItem("cortex-refresh-token");
    if (token && refreshToken) {
      void logout(token, refreshToken).catch(() => undefined);
    }
    clearSessionTokens();
    setToken(null);
    setUser(null);
    setWorkspace(null);
    setDocuments([]);
    setResearchHistory([]);
    setResearchResult(null);
    setView("overview");
  }

  async function addFile(file: File) {
    if (!token) return;
    setIsUploading(true);
    try {
      await uploadDocument(token, file);
      setDocuments(await getDocuments(token));
      setNotice({ tone: "success", message: `${file.name} added to your library.` });
    } catch (error) {
      setNotice({
        tone: "error",
        message: error instanceof Error ? error.message : "The file could not be uploaded.",
      });
    } finally {
      setIsUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  function onFileSelected(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (file) void addFile(file);
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    const file = event.dataTransfer.files[0];
    if (file) void addFile(file);
  }

  async function removeDocument(document: DocumentRecord) {
    if (!token) return;
    try {
      await deleteDocument(token, document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      setResearchResult(null);
      setNotice({ tone: "success", message: `${document.filename} removed.` });
    } catch (error) {
      setNotice({
        tone: "error",
        message: error instanceof Error ? error.message : "The document could not be removed.",
      });
    }
  }

  async function retryDocument(document: DocumentRecord) {
    if (!token) return;
    try {
      const updated = await reprocessDocument(token, document.id);
      setDocuments((current) => current.map((item) => item.id === updated.id ? updated : item));
      setNotice({ tone: "success", message: `${document.filename} is queued for indexing.` });
    } catch (error) {
      setNotice({
        tone: "error",
        message: error instanceof Error ? error.message : "The document could not be reprocessed.",
      });
    }
  }

  async function submitResearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || query.trim().length < 3) return;
    setIsResearching(true);
    setResearchResult(null);
    try {
      const result = await askResearch(token, query.trim());
      setResearchResult(result);
      setResearchHistory(await getResearchHistory(token));
    } catch (error) {
      setNotice({
        tone: "error",
        message: error instanceof Error ? error.message : "Research could not be completed.",
      });
    } finally {
      setIsResearching(false);
    }
  }

  async function openSavedResearch(item: ResearchHistoryItem) {
    if (!token) return;
    try {
      const result = await getResearch(token, item.id);
      setQuery(item.question);
      setResearchResult(result);
      setView("research");
    } catch (error) {
      setNotice({
        tone: "error",
        message: error instanceof Error ? error.message : "The saved research could not be opened.",
      });
    }
  }

  async function saveReport(result: ResearchResult) {
    if (!token || !result.id) return;
    try {
      await createReport(token, result.id);
      setNotice({ tone: "success", message: "Your evidence report is saved and ready to export." });
      setView("reports");
    } catch (error) {
      setNotice({
        tone: "error",
        message: error instanceof Error ? error.message : "The report could not be saved.",
      });
    }
  }

  async function updatePassword(currentPassword: string, newPassword: string) {
    if (!token) return;
    const result = await changePassword(token, currentPassword, newPassword);
    setSessionTokens(result.access_token, result.refresh_token);
    setToken(result.access_token);
    setNotice({ tone: "success", message: "Your password was updated." });
  }

  function startResearch(prompt = "") {
    setQuery(prompt);
    setView("research");
  }

  if (booting) {
    return (
      <div className="boot-screen">
        <div className="brand-mark brand-mark-large"><span /></div>
        <span className="boot-label">WAKING THE KNOWLEDGE GRAPH</span>
      </div>
    );
  }

  if (!token || !user) {
    return (
      <>
        <AuthScreen
          key={inviteToken ?? "default-auth"}
          invitationToken={inviteToken}
          onAuthenticate={handleAuthenticate}
          onAcceptInvitation={handleAcceptInvitation}
        />
        <NoticeToast notice={notice} onDismiss={() => setNotice(null)} />
      </>
    );
  }

  const currentCopy = viewCopy[view];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand-lockup" href="#" onClick={(event) => event.preventDefault()}>
          <div className="brand-mark"><span /></div>
          <div className="brand-name">cortex<span>.</span></div>
        </a>

        <div className="workspace-switcher">
          <div className="workspace-glyph">C</div>
          <div className="workspace-meta">
            <span className="micro-label">WORKSPACE</span>
            <strong>{workspace?.name ?? "Your workspace"}</strong>
          </div>
          <ChevronDown size={15} strokeWidth={1.7} />
        </div>

        <div className="nav-section-label">WORKSPACE</div>
        <nav className="main-nav" aria-label="Main navigation">
          {navItems.filter(({ id }) => id !== "admin" || user.role === "owner" || user.role === "admin").map(({ id, label, icon: Icon }) => (
            <button
              className={`nav-link ${view === id ? "active" : ""}`}
              key={id}
              onClick={() => setView(id)}
            >
              <Icon size={17} strokeWidth={1.8} />
              <span>{label}</span>
              {id === "library" && documents.length > 0 && (
                <span className="nav-count">{documents.length}</span>
              )}
              {id === "research" && <span className="nav-live-dot" />}
            </button>
          ))}
        </nav>

        <div className="sidebar-spacer" />
        <div className="sidebar-security">
          <div className="security-icon"><ShieldCheck size={17} /></div>
          <div>
            <strong>Your sources stay yours</strong>
            <span>Workspace-scoped access</span>
          </div>
          <ArrowUpRight size={14} className="security-arrow" />
        </div>
        <button className="account-row" onClick={signOut}>
          <div className="avatar">{initials(user.email)}</div>
          <div className="account-copy">
            <strong>{user.email.split("@")[0]}</strong>
            <span>{user.role} · Sign out</span>
          </div>
          <LogOut size={15} />
        </button>
        <div className="sidebar-footer">
          <span> CORTEX INTELLIGENCE</span>
          <span className="version-pill">LOCAL MVP</span>
        </div>
      </aside>

      <main className="main-stage">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span><span className="crumb-slash">/</span>
            <strong>{currentCopy.eyebrow.toLowerCase()}</strong>
          </div>
          <div className="topbar-actions">
            <div className="connection-pill"><span /> LOCAL INDEX</div>
            <button
              className="icon-button"
              aria-label="Sign out"
              title="Sign out"
              onClick={signOut}
            >
              <LogOut size={16} />
            </button>
            <div className="avatar avatar-small">{initials(user.email)}</div>
          </div>
        </header>

        <AnimatePresence mode="wait">
          <motion.div
            key={view}
            className="page-content"
            initial={{ opacity: 0, y: 12, filter: "blur(5px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            exit={{ opacity: 0, y: -8, filter: "blur(3px)" }}
            transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
          >
            <div className="page-heading">
              <div>
                <div className="eyebrow"><span className="eyebrow-line" />{currentCopy.eyebrow}</div>
                <h1>{currentCopy.title}</h1>
                <p>{currentCopy.description}</p>
              </div>
              {view !== "research" && user.role !== "viewer" && (
                <button className="button button-dark" onClick={() => fileInput.current?.click()}>
                  <Plus size={16} /> Add documents
                </button>
              )}
            </div>

            {view === "overview" && (
              <Overview
                documents={documents}
                totalChunks={totalChunks}
                onResearch={startResearch}
                onOpenLibrary={() => setView("library")}
                onDrop={onDrop}
                onDragOver={(event) => event.preventDefault()}
                onUpload={() => fileInput.current?.click()}
                isUploading={isUploading}
                canManage={user.role !== "viewer"}
              />
            )}
            {view === "library" && (
              <Library
                documents={filteredDocuments}
                totalDocuments={documents.length}
                totalChunks={totalChunks}
                filter={documentFilter}
                setFilter={setDocumentFilter}
                onDrop={onDrop}
                onDragOver={(event) => event.preventDefault()}
                onUpload={() => fileInput.current?.click()}
                onDelete={removeDocument}
                onRetry={retryDocument}
                isUploading={isUploading}
                canManage={user.role !== "viewer"}
              />
            )}
            {view === "research" && (
              <Research
                query={query}
                setQuery={setQuery}
                onSubmit={submitResearch}
                result={researchResult}
                loading={isResearching}
                documentCount={documents.length}
                onSuggestion={setQuery}
                history={researchHistory}
                onOpenSaved={openSavedResearch}
                onSaveReport={saveReport}
                onDownloadSource={async (id, filename) => {
                  try {
                    await downloadSource(token, id, filename);
                  } catch (error) {
                    setNotice({ tone: "error", message: error instanceof Error ? error.message : "Source download failed." });
                  }
                }}
              />
            )}
            {view === "reports" && (
              <ReportsView
                token={token}
                history={researchHistory}
                onOpenResearch={openSavedResearch}
                onNotice={setNotice}
              />
            )}
            {view === "admin" && (
              <AdminView
                token={token}
                user={user}
                workspace={workspace}
                onWorkspaceChange={setWorkspace}
                onPasswordChange={updatePassword}
                onNotice={setNotice}
              />
            )}
          </motion.div>
        </AnimatePresence>

        <input
          ref={fileInput}
          className="visually-hidden"
          type="file"
          accept=".pdf,.docx,.xlsx,.csv,.txt,.md"
          onChange={onFileSelected}
        />
        <NoticeToast notice={notice} onDismiss={() => setNotice(null)} />
      </main>
    </div>
  );
}

function AuthScreen({
  invitationToken,
  onAuthenticate,
  onAcceptInvitation,
}: {
  invitationToken: string | null;
  onAuthenticate: (
    mode: "login" | "register",
    values: { email: string; password: string; workspaceName: string },
  ) => Promise<void>;
  onAcceptInvitation: (password: string) => Promise<void>;
}) {
  const [mode, setMode] = useState<"register" | "login" | "invitation">(
    invitationToken ? "invitation" : "register",
  );
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "invitation") {
        await onAcceptInvitation(password);
      } else {
        await onAuthenticate(mode, { email, password, workspaceName });
      }
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "We couldn’t connect to Cortex. Check that the API is running.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-noise" />
      <div className="auth-brand"><div className="brand-mark brand-mark-light"><span /></div>cortex<span>.</span></div>
      <div className="auth-grid">
        <section className="auth-story">
          <div className="auth-kicker"><span className="pulse-dot" /> PRIVATE KNOWLEDGE, MADE VISIBLE</div>
          <h1>Find the signal<br />in <span>everything.</span></h1>
          <p>
            Bring your organization’s knowledge into focus. Ask better questions,
            follow the evidence, and keep every source in view.
          </p>
          <div className="auth-orbit-wrap">
            <KnowledgeOrb />
            <div className="orbit-note orbit-note-one"><span className="orbit-note-dot" /> Evidence connected</div>
            <div className="orbit-note orbit-note-two"><Fingerprint size={13} /> Private by design</div>
          </div>
          <div className="auth-footnote"><LockKeyhole size={13} /> Your documents remain inside your workspace.</div>
        </section>

        <section className="auth-card-wrap">
          <motion.div
            className="auth-card"
            initial={{ opacity: 0, y: 18, rotateX: 3 }}
            animate={{ opacity: 1, y: 0, rotateX: 0 }}
            transition={{ duration: 0.65, ease: [0.22, 1, 0.36, 1] }}
          >
            <div className="auth-card-top">
              <div>
                <span className="micro-label">WELCOME TO CORTEX</span>
                <h2>{mode === "register" ? "Create your workspace" : mode === "invitation" ? "Join your workspace" : "Welcome back"}</h2>
                <p>{mode === "register" ? "Start with a private space for your team's knowledge." : mode === "invitation" ? "Set a password to accept your invitation." : "Sign in to continue your research."}</p>
              </div>
              <div className="auth-card-symbol"><Command size={17} /></div>
            </div>
            {mode !== "invitation" && <div className="auth-tabs">
              <button type="button" className={mode === "register" ? "selected" : ""} onClick={() => setMode("register")}>Create account</button>
              <button type="button" className={mode === "login" ? "selected" : ""} onClick={() => setMode("login")}>Sign in</button>
            </div>}
            <form className="auth-form" onSubmit={submit}>
              {mode === "register" && <label>
                  <span>Workspace name</span>
                  <input
                    value={workspaceName}
                    onChange={(event) => setWorkspaceName(event.target.value)}
                    placeholder="e.g. Northstar Research"
                    minLength={2}
                    maxLength={120}
                    required
                  />
              </label>}
              {mode !== "invitation" && <label>
                <span>Work email</span>
                <input
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@company.com"
                  required
                />
              </label>}
              <label>
                <span>Password</span>
                <input
                  type="password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder={mode === "register" ? "At least 10 characters" : "Your password"}
                  minLength={mode === "login" ? undefined : 10}
                  required
                />
              </label>
              {error && <div className="inline-error"><X size={14} />{error}</div>}
              <button className="button button-primary auth-submit" disabled={busy}>
                {busy ? <LoaderCircle className="spin" size={16} /> : null}
                {busy ? "Opening your workspace" : mode === "register" ? "Create workspace" : mode === "invitation" ? "Accept invitation" : "Sign in"}
                {!busy && <ArrowRight size={16} />}
              </button>
            </form>
            <div className="auth-card-foot"><ShieldCheck size={14} /> Secure, workspace-scoped access <span>•</span> Local MVP</div>
          </motion.div>
          <div className="auth-below">
            {invitationToken ? <button onClick={() => setMode(mode === "invitation" ? "login" : "invitation")}>{mode === "invitation" ? "Already a member? Sign in" : "Accept an invitation"}</button> :
              <>Already have an account? <button onClick={() => setMode(mode === "register" ? "login" : "register")}>{mode === "register" ? "Sign in" : "Create one"}</button></>}
          </div>
        </section>
      </div>
      <div className="auth-bottom"><span>© 2026 CORTEX</span><span>KNOWLEDGE WITH CONTEXT</span></div>
    </div>
  );
}

function KnowledgeOrb() {
  return (
    <div className="knowledge-orb-stage" aria-hidden="true">
      <div className="orb-shadow" />
      <div className="orb-ring orb-ring-outer" />
      <div className="orb-ring orb-ring-inner" />
      <div className="knowledge-orb">
        <div className="orb-highlight" />
        <div className="orb-continent continent-one" />
        <div className="orb-continent continent-two" />
        <div className="orb-continent continent-three" />
        <div className="orb-glow" />
      </div>
      <div className="orb-node orb-node-a" />
      <div className="orb-node orb-node-b" />
      <div className="orb-node orb-node-c" />
      <div className="orb-star orb-star-a">✳</div>
      <div className="orb-star orb-star-b">✳</div>
    </div>
  );
}

function Overview({
  documents,
  totalChunks,
  onResearch,
  onOpenLibrary,
  onDrop,
  onDragOver,
  onUpload,
  isUploading,
  canManage,
}: {
  documents: DocumentRecord[];
  totalChunks: number;
  onResearch: (prompt?: string) => void;
  onOpenLibrary: () => void;
  onDrop: (event: DragEvent<HTMLDivElement>) => void;
  onDragOver: (event: DragEvent<HTMLDivElement>) => void;
  onUpload: () => void;
  isUploading: boolean;
  canManage: boolean;
}) {
  return (
    <>
      <section className="dashboard-hero">
        <div className="hero-copy">
          <div className="hero-orbit-kicker"><Sparkles size={13} /> KNOWLEDGE THAT MOVES WITH YOU</div>
          <h2>One question.<br /><span>Your whole library.</span></h2>
          <p>Explore your team’s documents with answers anchored to the original evidence.</p>
          <form
            className="hero-query"
            onSubmit={(event) => {
              event.preventDefault();
              const form = event.currentTarget;
              const input = form.elements.namedItem("hero-question") as HTMLInputElement;
              onResearch(input.value);
            }}
          >
            <Search size={17} />
            <input name="hero-question" placeholder="Ask your knowledge base…" aria-label="Ask your knowledge base" />
            <button aria-label="Start research"><ArrowRight size={16} /></button>
          </form>
          <div className="hero-suggestions">
            <span>TRY</span>
            <button onClick={() => onResearch("What are the key themes in our reports?")}>Key themes</button>
            <button onClick={() => onResearch("Find the most important figures across these documents.")}>Important figures</button>
          </div>
        </div>
        <div className="hero-art">
          <div className="hero-art-grid" />
          <div className="hero-glow" />
          <KnowledgeOrb />
          <motion.div
            className="orbit-card orbit-card-top"
            animate={{ y: [0, -7, 0], rotate: [0, -1.5, 0] }}
            transition={{ duration: 5.2, repeat: Infinity, ease: "easeInOut" }}
          >
            <div className="mini-doc-icon"><FileText size={14} /></div>
            <div><strong>Evidence linked</strong><span>Every answer has a source</span></div>
            <Check size={14} className="mini-check" />
          </motion.div>
          <motion.div
            className="orbit-card orbit-card-bottom"
            animate={{ y: [0, 6, 0], rotate: [0, 1, 0] }}
            transition={{ duration: 4.7, repeat: Infinity, ease: "easeInOut", delay: 0.4 }}
          >
            <div className="mini-spark"><Sparkles size={14} /></div>
            <div><strong>{documents.length.toString().padStart(2, "0")} sources in orbit</strong><span>Across your workspace</span></div>
          </motion.div>
          <div className="hero-art-caption"><span className="pulse-dot" /> PRIVATE KNOWLEDGE GRAPH</div>
        </div>
      </section>

      <section className="stats-row" aria-label="Workspace statistics">
        <StatCard label="Indexed documents" value={documents.length.toString().padStart(2, "0")} icon={<FileText size={16} />} tone="blue" trend="IN YOUR LIBRARY" />
        <StatCard label="Evidence passages" value={totalChunks.toLocaleString().padStart(2, "0")} icon={<Layers3 size={16} />} tone="violet" trend="READY TO EXPLORE" />
        <StatCard label="Workspace status" value="Private" icon={<ShieldCheck size={16} />} tone="green" trend="ACCESS IS SCOPED" />
      </section>

      <section className="lower-grid">
        <div className="panel recent-panel">
          <div className="panel-heading">
            <div><span className="micro-label">YOUR SOURCES</span><h3>Recently added</h3></div>
            <button className="text-button" onClick={onOpenLibrary}>Open library <ArrowRight size={14} /></button>
          </div>
          {documents.length === 0 ? (
            <EmptyLibrary
              onDrop={canManage ? onDrop : undefined}
              onDragOver={canManage ? onDragOver : undefined}
              onUpload={onUpload}
              compact
              canUpload={canManage}
            />
          ) : (
            <div className="recent-list">
              {documents.slice(0, 4).map((document, index) => (
                <DocumentRow key={document.id} document={document} index={index} />
              ))}
            </div>
          )}
        </div>
        {canManage && <div
          className={`panel upload-panel ${isUploading ? "uploading" : ""}`}
          onDrop={onDrop}
          onDragOver={onDragOver}
        >
          <div className="upload-deco upload-deco-one" /><div className="upload-deco upload-deco-two" />
          <div className="upload-icon"><Upload size={19} /></div>
          <span className="micro-label">GROW YOUR KNOWLEDGE GRAPH</span>
          <h3>{isUploading ? "Indexing your source…" : "Bring your files in."}</h3>
          <p>PDF, Word, Excel, CSV, text & Markdown. Up to 25 MB per file.</p>
          {isUploading ? (
            <div className="upload-progress"><span /></div>
          ) : (
            <button className="button button-outline" onClick={onUpload}><Plus size={15} /> Select a document</button>
          )}
          <span className="drop-copy">or drag and drop anywhere in this panel</span>
        </div>}
      </section>
    </>
  );
}

function StatCard({
  label,
  value,
  icon,
  tone,
  trend,
}: {
  label: string;
  value: string;
  icon: ReactNode;
  tone: string;
  trend: string;
}) {
  return (
    <motion.div className="stat-card" whileHover={{ y: -3, rotateX: 1 }}>
      <div className="stat-top"><span className={`stat-icon ${tone}`}>{icon}</span><MoreHorizontal size={17} /></div>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      <div className="stat-trend"><span className={`trend-dot ${tone}`} />{trend}</div>
    </motion.div>
  );
}

function EmptyLibrary({
  onDrop,
  onDragOver,
  onUpload,
  compact = false,
  canUpload = true,
}: {
  onDrop?: (event: DragEvent<HTMLDivElement>) => void;
  onDragOver?: (event: DragEvent<HTMLDivElement>) => void;
  onUpload: () => void;
  compact?: boolean;
  canUpload?: boolean;
}) {
  return (
    <div
      className={`empty-library ${compact ? "compact" : ""}`}
      onDrop={onDrop}
      onDragOver={onDragOver}
    >
      <div className="empty-stack">
        <div className="empty-page empty-page-back"><FileSpreadsheet size={16} /></div>
        <div className="empty-page empty-page-front"><FileText size={19} /></div>
      </div>
      <h3>Start with a source.</h3>
      <p>Your library is ready. Add a document to make it searchable.</p>
      {canUpload && <button className="button button-outline" onClick={onUpload}><Upload size={15} /> Upload a document</button>}
      {!canUpload && <span className="viewer-hint">Ask a workspace administrator to add sources.</span>}
    </div>
  );
}

function Library({
  documents,
  totalDocuments,
  totalChunks,
  filter,
  setFilter,
  onDrop,
  onDragOver,
  onUpload,
  onDelete,
  onRetry,
  isUploading,
  canManage,
}: {
  documents: DocumentRecord[];
  totalDocuments: number;
  totalChunks: number;
  filter: string;
  setFilter: (value: string) => void;
  onDrop: (event: DragEvent<HTMLDivElement>) => void;
  onDragOver: (event: DragEvent<HTMLDivElement>) => void;
  onUpload: () => void;
  onDelete: (document: DocumentRecord) => void;
  onRetry: (document: DocumentRecord) => void;
  isUploading: boolean;
  canManage: boolean;
}) {
  return (
    <div className="library-view">
      {canManage && <section
        className={`library-drop ${isUploading ? "uploading" : ""}`}
        onDrop={onDrop}
        onDragOver={onDragOver}
      >
        <div className="library-drop-icon"><Upload size={18} /></div>
        <div className="library-drop-copy">
          <strong>{isUploading ? "Reading and indexing your document…" : "Drop a file to add it to your library"}</strong>
          <span>PDF, DOCX, XLSX, CSV, TXT or Markdown · 25 MB max</span>
          {isUploading && <div className="upload-progress"><span /></div>}
        </div>
        <button className="button button-dark" onClick={onUpload}><Plus size={15} /> Browse files</button>
      </section>}
      <div className="library-toolbar">
        <div className="library-total"><strong>{totalDocuments.toString().padStart(2, "0")}</strong> sources <span>·</span> {totalChunks.toLocaleString()} passages</div>
        <label className="library-search"><Search size={15} /><input placeholder="Find a source…" value={filter} onChange={(event) => setFilter(event.target.value)} /><kbd>⌘ K</kbd></label>
      </div>
      <div className="document-table">
        <div className="table-head"><span>DOCUMENT</span><span>STATUS</span><span>PASSAGES</span><span>ADDED</span><span /></div>
        {documents.length ? documents.map((document, index) => (
          <DocumentRow
            key={document.id}
            document={document}
            index={index}
            onDelete={onDelete}
            onRetry={onRetry}
            canManage={canManage}
          />
        )) : (
          filter ? <div className="no-results"><Search size={17} /><span>No sources match “{filter}”.</span></div>
            : <EmptyLibrary
                onDrop={canManage ? onDrop : undefined}
                onDragOver={canManage ? onDragOver : undefined}
                onUpload={onUpload}
                canUpload={canManage}
              />
        )}
      </div>
      <div className="library-footnote"><ShieldCheck size={14} /> Documents are private to this workspace. Deleting a source also removes its indexed passages.</div>
    </div>
  );
}

function DocumentRow({
  document,
  index,
  onDelete,
  onRetry,
  canManage = true,
}: {
  document: DocumentRecord;
  index: number;
  onDelete?: (document: DocumentRecord) => void;
  onRetry?: (document: DocumentRecord) => void;
  canManage?: boolean;
}) {
  const extension = document.filename.split(".").pop()?.toLowerCase();
  return (
    <motion.div
      className="document-row"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(index * 0.045, 0.22), duration: 0.3 }}
    >
      <div className="document-name-cell">
        <div className="file-icon">
          {extension === "xlsx" || extension === "csv" ? <FileSpreadsheet size={16} /> :
            extension === "pdf" ? <FileArchive size={16} /> : <FileText size={16} />}
        </div>
        <div className="file-name-copy"><strong title={document.filename}>{document.filename}</strong><span>Added {formatDate(document.created_at)}</span></div>
      </div>
      <div className={`document-status ${document.status}`}>
        <span className="status-dot" />
        {document.status === "indexed" ? "Indexed" : document.status === "failed" ? "Failed" : document.status === "queued" ? "Queued" : "Indexing"}
      </div>
      <div className="document-chunks">{document.chunk_count.toLocaleString()} <span>passages</span></div>
      <div className="document-date">{formatDate(document.created_at)}</div>
      <div className="document-row-actions">
        {canManage && document.status === "failed" && onRetry && (
          <button className="icon-button small retry" aria-label={`Retry ${document.filename}`} title={document.error_message ?? "Retry indexing"} onClick={() => onRetry(document)}><RefreshCw size={14} /></button>
        )}
        {canManage && <button className="icon-button small" aria-label={`Delete ${document.filename}`} title="Delete source" onClick={() => onDelete?.(document)} disabled={!onDelete}><Trash2 size={15} /></button>}
      </div>
    </motion.div>
  );
}

function Research({
  query,
  setQuery,
  onSubmit,
  result,
  loading,
  documentCount,
  onSuggestion,
  history,
  onOpenSaved,
  onSaveReport,
  onDownloadSource,
}: {
  query: string;
  setQuery: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  result: ResearchResult | null;
  loading: boolean;
  documentCount: number;
  onSuggestion: (value: string) => void;
  history: ResearchHistoryItem[];
  onOpenSaved: (item: ResearchHistoryItem) => void;
  onSaveReport: (result: ResearchResult) => void;
  onDownloadSource: (id: number, filename: string) => Promise<void>;
}) {
  const suggestions = [
    "What are the main themes in these documents?",
    "Find important figures and explain their context.",
    "What evidence supports the key recommendations?",
  ];
  return (
    <div className="research-view">
      <div className="research-column">
        <div className="research-context">
          <div className="context-orb"><KnowledgeOrb /></div>
          <div><span className="micro-label">RESEARCH CONTEXT</span><strong>{documentCount} workspace sources</strong><span>Only authorized documents are searched.</span></div>
          <div className="context-secure"><ShieldCheck size={15} /> Private</div>
        </div>
        {!result && !loading && (
          <div className="research-welcome">
            <div className="research-spark"><Sparkles size={18} /></div>
            <span className="micro-label">ASK WITH INTENTION</span>
            <h2>What would you like<br />to understand?</h2>
            <p>Start broad, or ask about a detail across your sources.</p>
            {documentCount === 0 && <div className="research-no-sources"><FileText size={15} /> Add a document first to research your knowledge base.</div>}
          </div>
        )}
        <AnimatePresence>
          {(result || loading) && (
            <motion.div
              className="answer-card"
              initial={{ opacity: 0, y: 12, scale: 0.985 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 6 }}
              transition={{ duration: 0.35 }}
            >
              <div className="answer-header">
                <div className="answer-ai-icon"><Sparkles size={15} /></div>
                <div><span className="micro-label">CORTEX RESEARCH</span><strong>{loading ? "Looking across your sources…" : "Evidence found"}</strong></div>
                {result && <span className="answer-mode">{result.mode.includes("grounded") ? "QUOTES VERIFIED" : result.mode.includes("hybrid") ? "HYBRID RETRIEVAL" : "KEYWORD RETRIEVAL"}</span>}
                {result?.id && <button className="button button-outline answer-save" onClick={() => onSaveReport(result)}><ArrowDownToLine size={13} /> Save report</button>}
              </div>
              {loading ? (
                <div className="answer-loading"><span /><span /><span /></div>
              ) : result && (
                <>
                  <p className="answer-text">{result.answer}</p>
                  {result.citations.length ? (
                    <div className="citations-list">
                      <div className="citations-heading"><span>SUPPORTING EVIDENCE</span><span>{result.citations.length} SOURCES</span></div>
                      {result.citations.map((citation) => (
                        <CitationCard
                          key={`${citation.document_id}-${citation.index}`}
                          citation={citation}
                          onDownload={onDownloadSource}
                        />
                      ))}
                    </div>
                  ) : (
                    <div className="no-evidence"><Search size={16} /><span>No matching passages were found. Add sources or try a more specific question.</span></div>
                  )}
                  <div className="answer-footnote"><ShieldCheck size={13} /> Answers stay within the passages shown above. Always verify key decisions against the original source.</div>
                </>
              )}
            </motion.div>
          )}
        </AnimatePresence>
        {!result && !loading && (
          <div className="suggestion-list">
            <span className="micro-label">A FEW PLACES TO BEGIN</span>
            {suggestions.map((suggestion, index) => (
              <button key={suggestion} className="suggestion-row" onClick={() => onSuggestion(suggestion)}>
                <span className="suggestion-number">0{index + 1}</span><span>{suggestion}</span><ArrowUpRight size={15} />
              </button>
            ))}
          </div>
        )}
        {history.length > 0 && (
          <div className="research-history">
            <div className="research-history-heading"><span className="micro-label">RECENT INVESTIGATIONS</span><History size={14} /></div>
            {history.slice(0, 4).map((item) => (
              <button className="history-item" key={item.id} onClick={() => onOpenSaved(item)}>
                <span>{item.question}</span><small>{formatDate(item.created_at)}</small><ArrowRight size={13} />
              </button>
            ))}
          </div>
        )}
        <form className="research-composer" onSubmit={onSubmit}>
          <div className="composer-accent" />
          <textarea
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Ask a question about your sources…"
            rows={2}
            maxLength={2000}
            aria-label="Ask a question about your sources"
          />
          <div className="composer-bottom">
            <span><LockKeyhole size={12} /> GROUNDED IN YOUR WORKSPACE</span>
            <button className="send-button" disabled={loading || query.trim().length < 3} aria-label="Send research question">
              {loading ? <LoaderCircle size={16} className="spin" /> : <Send size={16} />}
            </button>
          </div>
        </form>
      </div>
      <aside className="research-side">
        <div className="research-side-card">
          <span className="micro-label">HOW CORTEX SEARCHES</span>
          <h3>Evidence before answers.</h3>
          <p>This MVP ranks source passages and shows the original location. It does not invent a synthesized conclusion.</p>
          <div className="research-steps">
            <div><span className="step-number">01</span><div><strong>Understand</strong><span>Your question becomes a focused search.</span></div></div>
            <div><span className="step-number">02</span><div><strong>Retrieve</strong><span>Matching passages stay in your workspace.</span></div></div>
            <div><span className="step-number">03</span><div><strong>Verify</strong><span>Open each citation to check the source.</span></div></div>
          </div>
          <div className="research-side-footer"><ShieldCheck size={14} /> PERMISSIONS APPLY BEFORE RETRIEVAL</div>
        </div>
        <div className="research-side-note"><Activity size={15} /><span><strong>Search mode</strong>Embeddings are enabled when a provider key is configured; otherwise Cortex uses keyword relevance.</span></div>
      </aside>
    </div>
  );
}

function CitationCard({
  citation,
  onDownload,
}: {
  citation: Citation;
  onDownload: (id: number, filename: string) => Promise<void>;
}) {
  return (
    <div className="citation-card">
      <div className="citation-top"><span className="citation-index">[{citation.index.toString().padStart(2, "0")}]</span><span className="citation-file"><FileText size={13} />{citation.filename}</span><span className="citation-locator">{citation.locator}</span><button className="citation-open" title={`Download ${citation.filename}`} aria-label={`Download ${citation.filename}`} onClick={() => void onDownload(citation.document_id, citation.filename)}><Download size={14} /></button></div>
      <p>“{citation.excerpt}”</p>
    </div>
  );
}

function ReportsView({
  token,
  history,
  onOpenResearch,
  onNotice,
}: {
  token: string;
  history: ResearchHistoryItem[];
  onOpenResearch: (item: ResearchHistoryItem) => void;
  onNotice: (notice: Notice) => void;
}) {
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const timeout = window.setTimeout(() => {
      void getReports(token)
        .then((items) => {
          if (active) setReports(items);
        })
        .catch((error: unknown) => {
          if (active) onNotice({ tone: "error", message: error instanceof Error ? error.message : "Reports could not be loaded." });
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timeout);
    };
  }, [token, onNotice]);

  async function download(report: ReportItem, format: "pdf" | "md") {
    try {
      await downloadReport(token, report.id, format);
    } catch (error) {
      onNotice({ tone: "error", message: error instanceof Error ? error.message : "The report could not be downloaded." });
    }
  }

  return (
    <div className="reports-view">
      <section className="report-section">
        <div className="section-title"><div><span className="micro-label">READY TO SHARE</span><h2>Saved reports</h2></div><span className="section-count">{reports.length.toString().padStart(2, "0")}</span></div>
        {loading ? <div className="panel-loading"><LoaderCircle size={16} className="spin" /> Loading reports…</div> :
          reports.length ? <div className="report-grid">{reports.map((report, index) => (
            <motion.article className="report-card" key={report.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index * .04, .2) }}>
              <div className="report-card-icon"><FileText size={17} /></div>
              <div className="report-card-main"><strong>{report.title}</strong><span>Saved {formatDate(report.created_at)}</span></div>
              <div className="report-downloads">
                <button className="icon-button" aria-label={`Download ${report.title} as PDF`} title="Download PDF" onClick={() => void download(report, "pdf")}><Download size={15} /></button>
                <button className="icon-button" aria-label={`Download ${report.title} as Markdown`} title="Download Markdown" onClick={() => void download(report, "md")}><ArrowDownToLine size={15} /></button>
              </div>
            </motion.article>
          ))}</div> :
            <div className="reports-empty"><div className="empty-stack"><div className="empty-page empty-page-back"><FileSpreadsheet size={16} /></div><div className="empty-page empty-page-front"><BookOpen size={18} /></div></div><h3>No saved reports yet</h3><p>Run a research question, then save its cited evidence as a shareable report.</p></div>}
      </section>
      <section className="report-section">
        <div className="section-title"><div><span className="micro-label">PICK UP WHERE YOU LEFT OFF</span><h2>Research history</h2></div><span className="section-count">{history.length.toString().padStart(2, "0")}</span></div>
        {history.length ? <div className="history-table">{history.map((item) => (
          <button className="history-record" key={item.id} onClick={() => onOpenResearch(item)}>
            <div className="history-record-icon"><History size={15} /></div>
            <div><strong>{item.question}</strong><span>{formatDate(item.created_at)} <i /> {item.mode.replaceAll("-", " ")}</span></div>
            <ArrowRight size={15} />
          </button>
        ))}</div> : <div className="empty-history">Your questions and source references will appear here after your first research session.</div>}
      </section>
    </div>
  );
}

function AdminView({
  token,
  user,
  workspace,
  onWorkspaceChange,
  onPasswordChange,
  onNotice,
}: {
  token: string;
  user: User;
  workspace: Workspace | null;
  onWorkspaceChange: (workspace: Workspace) => void;
  onPasswordChange: (currentPassword: string, newPassword: string) => Promise<void>;
  onNotice: (notice: Notice) => void;
}) {
  const [members, setMembers] = useState<Member[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [analytics, setAnalytics] = useState<WorkspaceAnalytics | null>(null);
  const [workspaceName, setWorkspaceName] = useState(workspace?.name ?? "");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [createdInvite, setCreatedInvite] = useState<CreatedInvitation | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const refreshAdmin = useCallback(async () => {
    const [currentMembers, currentInvitations, currentEvents, currentAnalytics] = await Promise.all([
      getMembers(token),
      getInvitations(token),
      getAuditEvents(token),
      getAnalytics(token),
    ]);
    setMembers(currentMembers);
    setInvitations(currentInvitations);
    setEvents(currentEvents);
    setAnalytics(currentAnalytics);
  }, [token]);

  useEffect(() => {
    let active = true;
    const timeout = window.setTimeout(() => {
      void refreshAdmin()
        .catch((error: unknown) => {
          if (active) onNotice({ tone: "error", message: error instanceof Error ? error.message : "Workspace settings could not be loaded." });
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timeout);
    };
  }, [refreshAdmin, onNotice]);

  async function saveName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const updated = await renameWorkspace(token, workspaceName);
      onWorkspaceChange(updated);
      onNotice({ tone: "success", message: "Workspace name updated." });
    } catch (error) {
      onNotice({ tone: "error", message: error instanceof Error ? error.message : "Workspace name could not be updated." });
    } finally {
      setBusy(false);
    }
  }

  async function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const created = await createInvitation(token, inviteEmail, inviteRole);
      setCreatedInvite(created);
      setInviteEmail("");
      await refreshAdmin();
      onNotice({ tone: "success", message: "Invitation created. Copy the private invite link to share it." });
    } catch (error) {
      onNotice({ tone: "error", message: error instanceof Error ? error.message : "The invitation could not be created." });
    } finally {
      setBusy(false);
    }
  }

  async function copyInvitation() {
    if (!createdInvite) return;
    const inviteUrl = `${window.location.origin}/?invite=${encodeURIComponent(createdInvite.token)}`;
    try {
      await navigator.clipboard.writeText(inviteUrl);
      onNotice({ tone: "success", message: "Private invite link copied." });
    } catch {
      onNotice({ tone: "error", message: "Clipboard access was unavailable. Copy the invitation token manually." });
    }
  }

  async function changeRole(member: Member, role: string) {
    try {
      const updated = await updateMemberRole(token, member.id, role);
      setMembers((current) => current.map((item) => item.id === updated.id ? updated : item));
      onNotice({ tone: "success", message: `${member.email} is now a ${role}.` });
    } catch (error) {
      onNotice({ tone: "error", message: error instanceof Error ? error.message : "Member role could not be changed." });
    }
  }

  async function kickMember(member: Member) {
    if (!window.confirm(`Remove ${member.email} from this workspace?`)) return;
    try {
      await removeMember(token, member.id);
      setMembers((current) => current.filter((item) => item.id !== member.id));
      onNotice({ tone: "success", message: `${member.email} was removed from the workspace.` });
    } catch (error) {
      onNotice({ tone: "error", message: error instanceof Error ? error.message : "The member could not be removed." });
    }
  }

  async function revokeInvite(invitation: Invitation) {
    try {
      await revokeInvitation(token, invitation.id);
      setInvitations((current) => current.filter((item) => item.id !== invitation.id));
      onNotice({ tone: "success", message: `Invitation for ${invitation.email} revoked.` });
    } catch (error) {
      onNotice({ tone: "error", message: error instanceof Error ? error.message : "The invitation could not be revoked." });
    }
  }

  async function updatePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await onPasswordChange(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
    } catch (error) {
      onNotice({ tone: "error", message: error instanceof Error ? error.message : "The password could not be changed." });
    }
  }

  return (
    <div className="admin-view">
      {loading ? <div className="panel-loading"><LoaderCircle size={16} className="spin" /> Loading workspace settings…</div> : (
        <>
          <div className="admin-stats">
            <StatCard label="Workspace members" value={(analytics?.members ?? members.length).toString().padStart(2, "0")} icon={<UserRound size={16} />} tone="blue" trend="ACCESS IS SCOPED" />
            <StatCard label="Research sessions" value={(analytics?.research_sessions ?? 0).toString().padStart(2, "0")} icon={<History size={16} />} tone="violet" trend="SAVED WITH CITATIONS" />
            <StatCard label="Indexing failures" value={(analytics?.failed_documents ?? 0).toString().padStart(2, "0")} icon={<Activity size={16} />} tone="green" trend="VISIBLE FOR RETRY" />
          </div>
          <div className="admin-grid">
            <section className="admin-panel">
              <div className="admin-panel-heading"><span className="admin-panel-icon"><Settings2 size={16} /></span><div><h2>Workspace profile</h2><p>Choose how this private space appears to your team.</p></div></div>
              <form className="admin-form" onSubmit={(event) => void saveName(event)}>
                <label>Workspace name<input value={workspaceName} onChange={(event) => setWorkspaceName(event.target.value)} minLength={2} maxLength={120} required /></label>
                <button className="button button-dark" disabled={busy}><Check size={14} /> Save changes</button>
              </form>
            </section>
            <section className="admin-panel">
              <div className="admin-panel-heading"><span className="admin-panel-icon violet"><LockKeyhole size={16} /></span><div><h2>Account security</h2><p>Changing your password revokes current refresh sessions.</p></div></div>
              <form className="admin-form" onSubmit={(event) => void updatePassword(event)}>
                <label>Current password<input type="password" autoComplete="current-password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required /></label>
                <label>New password<input type="password" autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} minLength={10} maxLength={128} required /></label>
                <button className="button button-dark"><RefreshCw size={14} /> Update password</button>
              </form>
            </section>
          </div>
          <section className="admin-panel team-panel">
            <div className="admin-panel-heading"><span className="admin-panel-icon"><UserRound size={16} /></span><div><h2>People & access</h2><p>Invite collaborators and keep workspace roles up to date.</p></div><span className="section-count">{members.length.toString().padStart(2, "0")}</span></div>
            <form className="invite-form" onSubmit={(event) => void invite(event)}>
              <label className="invite-email"><span>Work email</span><input type="email" placeholder="colleague@company.com" value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} required /></label>
              <label className="invite-role"><span>Role</span><select value={inviteRole} onChange={(event) => setInviteRole(event.target.value)}><option value="member">Member</option><option value="viewer">Viewer</option>{user.role === "owner" && <option value="admin">Admin</option>}</select></label>
              <button className="button button-dark" disabled={busy}><MailPlus size={14} /> Invite</button>
            </form>
            {createdInvite && <div className="invite-created"><div><strong>Invitation link created</strong><span>Share privately. It expires {formatDate(createdInvite.expires_at)} and can only be used once.</span></div><button className="button button-outline" onClick={() => void copyInvitation()}><Copy size={14} /> Copy link</button></div>}
            <div className="member-list">{members.map((member) => (
              <div className="member-record" key={member.id}>
                <div className="avatar avatar-member">{initials(member.email)}</div><div className="member-main"><strong>{member.email}</strong><span>{member.role === "owner" ? "Workspace owner" : `Joined ${formatDate(member.created_at)}`}</span></div>
                {member.role === "owner" ? <span className="role-pill owner">OWNER</span> :
                  <select className="role-select" aria-label={`Role for ${member.email}`} value={member.role} disabled={user.role === "admin" && member.role === "admin"} onChange={(event) => void changeRole(member, event.target.value)}>
                    <option value="member">Member</option><option value="viewer">Viewer</option>{user.role === "owner" && <option value="admin">Admin</option>}
                  </select>}
                {member.role !== "owner" && member.id !== user.id && <button className="icon-button" aria-label={`Remove ${member.email}`} title="Remove member" onClick={() => void kickMember(member)}><Trash2 size={15} /></button>}
              </div>
            ))}</div>
            {!!invitations.length && <div className="pending-invites"><span className="micro-label">PENDING INVITATIONS</span>{invitations.map((invitation) => <div className="pending-invite" key={invitation.id}><div><strong>{invitation.email}</strong><span>{invitation.role} · expires {formatDate(invitation.expires_at)}</span></div><button className="icon-button" aria-label={`Revoke invitation for ${invitation.email}`} onClick={() => void revokeInvite(invitation)}><X size={14} /></button></div>)}</div>}
          </section>
          <section className="admin-panel audit-panel">
            <div className="admin-panel-heading"><span className="admin-panel-icon violet"><Activity size={16} /></span><div><h2>Recent activity</h2><p>Security and workspace events from the audit trail.</p></div></div>
            {events.length ? <div className="audit-list">{events.slice(0, 12).map((event) => <div className="audit-record" key={event.id}><span className="audit-dot" /><div><strong>{event.action.replaceAll(".", " ")}</strong><span>{event.resource_type}{event.resource_id ? ` #${event.resource_id}` : ""}</span></div><time>{formatDate(event.created_at)}</time></div>)}</div> : <div className="empty-history">Workspace activity will appear here.</div>}
          </section>
        </>
      )}
    </div>
  );
}

function NoticeToast({
  notice,
  onDismiss,
}: {
  notice: Notice | null;
  onDismiss: () => void;
}) {
  return (
    <AnimatePresence>
      {notice && (
        <motion.div
          className={`notice-toast ${notice.tone}`}
          role={notice.tone === "error" ? "alert" : "status"}
          initial={{ opacity: 0, y: 12, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 8 }}
        >
          {notice.tone === "success" ? <Check size={16} /> : <X size={16} />}
          <span>{notice.message}</span>
          <button onClick={onDismiss} aria-label="Dismiss notification"><X size={14} /></button>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
