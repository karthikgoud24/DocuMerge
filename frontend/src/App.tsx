import { useCallback, useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import './auth.css';
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Clock3,
  Download,
  FilePlus2,
  FileText,
  Files,
  Link2,
  LogOut,
  Palette,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
} from 'lucide-react';

type Job = {
  job_id: string;
  status: string;
  page_count: number;
  size: number;
  output_name: string;
  files: string[];
  created_at: string;
};

type AuthConfig = { google_login_enabled: boolean; google_client_id: string; nonce: string };
type User = { email: string; name: string };

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (options: {
            client_id: string;
            nonce: string;
            callback: (response: { credential: string }) => void;
          }) => void;
          renderButton: (element: HTMLElement, options: Record<string, string>) => void;
        };
      };
    };
  }
}

const API = import.meta.env.VITE_API_URL || '';
const THEME_STORAGE_KEY = 'documerge-theme';
const THEME_OPTIONS = [
  { value: 'system', label: 'System' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
  { value: 'midnight', label: 'Midnight' },
  { value: 'ocean', label: 'Ocean' },
  { value: 'forest', label: 'Forest' },
  { value: 'sunset', label: 'Sunset' },
  { value: 'lavender', label: 'Lavender' },
] as const;
type ThemePreference = (typeof THEME_OPTIONS)[number]['value'];

function isThemePreference(value: string | null): value is ThemePreference {
  return THEME_OPTIONS.some((option) => option.value === value);
}

function GoogleSignIn({
  clientId,
  nonce,
  onCredential,
  onError,
}: {
  clientId: string;
  nonce: string;
  onCredential: (credential: string) => void;
  onError: (message: string) => void;
}) {
  const button = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    const render = () => {
      if (!active || !button.current || !window.google) return;
      window.google.accounts.id.initialize({
        client_id: clientId,
        nonce,
        callback: (response) => onCredential(response.credential),
      });
      window.google.accounts.id.renderButton(button.current, {
        theme: 'outline',
        size: 'large',
        shape: 'pill',
        text: 'signin_with',
        width: '240',
      });
    };

    let script = document.querySelector<HTMLScriptElement>('script[data-google-identity]');
    if (window.google) {
      render();
    } else if (script) {
      script.addEventListener('load', render, { once: true });
    } else {
      script = document.createElement('script');
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      script.defer = true;
      script.dataset.googleIdentity = 'true';
      script.onload = render;
      script.onerror = () => onError('Google sign-in could not be loaded. Check your connection.');
      document.head.appendChild(script);
    }

    return () => {
      active = false;
      script?.removeEventListener('load', render);
    };
  }, [clientId, nonce, onCredential, onError]);

  return <div ref={button} className="google-button" />;
}

export default function App() {
  const [theme, setTheme] = useState<ThemePreference>(() => {
    const storedTheme = window.localStorage.getItem(THEME_STORAGE_KEY);
    return isThemePreference(storedTheme) ? storedTheme : 'system';
  });
  const [files, setFiles] = useState<File[]>([]);
  const [driveLinks, setDriveLinks] = useState('');
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState('');
  const [authConfig, setAuthConfig] = useState<AuthConfig>({
    google_login_enabled: false,
    google_client_id: '',
    nonce: '',
  });
  const [user, setUser] = useState<User | null>(null);
  const [driveEnabled, setDriveEnabled] = useState(false);
  const [history, setHistory] = useState<Job[]>([]);
  const [historySearch, setHistorySearch] = useState('');
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const [deletingJobId, setDeletingJobId] = useState<string | null>(null);
  const historyRequest = useRef<AbortController | null>(null);

  const refreshHistory = useCallback(async () => {
    if (!user) {
      historyRequest.current?.abort();
      historyRequest.current = null;
      setHistory([]);
      setHistorySearch('');
      setHistoryError('');
      setHistoryLoading(false);
      return;
    }

    historyRequest.current?.abort();
    const controller = new AbortController();
    historyRequest.current = controller;
    setHistoryLoading(true);
    setHistoryError('');
    try {
      const response = await fetch(`${API}/api/jobs`, {
        credentials: 'include',
        signal: controller.signal,
      });
      const records: Job[] = await response.json();
      if (!response.ok) {
        throw new Error('Could not load your documents.');
      }
      setHistory(records);
    } catch (reason) {
      if (controller.signal.aborted) return;
      setHistoryError(reason instanceof Error ? reason.message : 'Could not load your documents.');
    } finally {
      if (historyRequest.current === controller) {
        historyRequest.current = null;
        setHistoryLoading(false);
      }
    }
  }, [user]);

  const deleteHistoryJob = async (item: Job) => {
    if (!window.confirm(`Delete "${item.output_name}" and its generated PDF?`)) return;

    setDeletingJobId(item.job_id);
    setHistoryError('');
    try {
      const response = await fetch(`${API}/api/jobs/${item.job_id}`, {
        method: 'DELETE',
        credentials: 'include',
      });
      if (!response.ok) {
        throw new Error('Could not delete this document. Please try again.');
      }
      setHistory((items) => items.filter((jobItem) => jobItem.job_id !== item.job_id));
      setJob((current) => current?.job_id === item.job_id ? null : current);
    } catch (reason) {
      setHistoryError(reason instanceof Error ? reason.message : 'Could not delete this document.');
    } finally {
      setDeletingJobId(null);
    }
  };

  useEffect(() => {
    const colorScheme = window.matchMedia('(prefers-color-scheme: dark)');
    const applyTheme = () => {
      document.documentElement.dataset.theme =
        theme === 'system' ? (colorScheme.matches ? 'dark' : 'light') : theme;
    };

    applyTheme();
    if (theme !== 'system') return;
    colorScheme.addEventListener('change', applyTheme);
    return () => colorScheme.removeEventListener('change', applyTheme);
  }, [theme]);

  useEffect(() => {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  }, [theme]);

  useEffect(() => {
    void refreshHistory();
  }, [refreshHistory]);

  useEffect(() => {
    const loadAuth = async () => {
      try {
        const [configResponse, sessionResponse] = await Promise.all([
          fetch(`${API}/api/auth/config`, { credentials: 'include' }),
          fetch(`${API}/api/auth/me`, { credentials: 'include' }),
        ]);
        if (!configResponse.ok || !sessionResponse.ok) {
          throw new Error('Could not load sign-in status.');
        }
        const config: AuthConfig = await configResponse.json();
        const session = await sessionResponse.json();
        setAuthConfig(config);
        setUser(session.authenticated ? session.user : null);
      } catch {
        setError('Could not connect to DocuMerge. Check that the API is running.');
      }
    };
    void loadAuth();

    fetch(`${API}/api/drive/config`)
      .then(async (response) => {
        if (response.ok) setDriveEnabled((await response.json()).link_import_enabled);
      })
      .catch(() => setDriveEnabled(false));
  }, []);

  const add = (incoming: FileList | null) => {
    if (!incoming) return;
    setFiles((old) => [...old, ...Array.from(incoming)]);
    setError('');
  };

  const remove = (index: number) => setFiles((old) => old.filter((_, n) => n !== index));

  const signIn = useCallback(async (credential: string) => {
    setError('');
    try {
      const response = await fetch(`${API}/api/auth/google`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ credential }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.message || 'Google sign-in failed.');
      setUser(data.user);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Google sign-in failed.');
    }
  }, []);

  const signOut = async () => {
    try {
      const response = await fetch(`${API}/api/auth/logout`, {
        method: 'POST',
        credentials: 'include',
      });
      if (!response.ok) throw new Error('Could not sign out. Please try again.');
      setUser(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not sign out.');
    }
  };

  const generate = async () => {
    setBusy(true);
    setError('');
    setJob(null);
    try {
      const body = new FormData();
      files.forEach((file) => body.append('files', file));
      driveLinks
        .split(/\r?\n/)
        .map((link) => link.trim())
        .filter(Boolean)
        .forEach((link) => body.append('drive_links', link));
      const response = await fetch(`${API}/api/jobs`, {
        method: 'POST',
        credentials: 'include',
        body,
      });
      const data = await response.json();
      if (!response.ok) {
        const detail = data.detail;
        const message =
          detail?.files?.map((item: { file: string; message: string }) => `${item.file}: ${item.message}`).join('\n') ||
          detail?.message ||
          'Could not create PDF.';
        throw new Error(message);
      }
      setJob(data);
      if (user) void refreshHistory();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unexpected error.');
    } finally {
      setBusy(false);
    }
  };

  const fmt = (size: number) =>
    size < 1024
      ? `${size} B`
      : size < 1048576
        ? `${(size / 1024).toFixed(1)} KB`
        : `${(size / 1048576).toFixed(2)} MB`;
  const links = driveLinks.split(/\r?\n/).map((link) => link.trim()).filter(Boolean);
  const canGenerate = files.length > 0 || links.length > 0;
  const searchTerm = historySearch.trim().toLocaleLowerCase();
  const visibleHistory = [...history]
    .sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at))
    .filter((item) =>
      [item.output_name, ...item.files].some((name) => name.toLocaleLowerCase().includes(searchTerm)),
    );
  const totalPages = history.reduce((total, item) => total + item.page_count, 0);
  const totalFiles = history.reduce((total, item) => total + item.files.length, 0);
  const firstName = user?.name.trim().split(/\s+/)[0] || user?.email.split('@')[0] || 'there';

  return (
    <div className="app">
      <header>
        <a className="brand" href="#">
          <span className="brand-icon"><Files size={20} /></span>docu<span>merge</span>
        </a>
        <nav>
          {user ? (
            <>
              <a href="#workspace">Create merge</a>
              <a href="#history">My documents</a>
            </>
          ) : (
            <>
              <a href="#features">Features</a>
              <a href="#privacy">Privacy</a>
            </>
          )}
          <label className="theme-picker">
            <Palette size={16} aria-hidden="true" />
            <select
              aria-label="Color theme"
              value={theme}
              onChange={(event) => {
                if (isThemePreference(event.target.value)) setTheme(event.target.value);
              }}
            >
              {THEME_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
            <ChevronDown size={14} aria-hidden="true" />
          </label>
          {user ? (
            <div className="account">
              <span title={user.email}>{user.name || user.email}</span>
              <button onClick={signOut} aria-label="Sign out"><LogOut size={15} /> Sign out</button>
            </div>
          ) : authConfig.google_login_enabled ? (
            <a className="nav-cta" href="#account">Sign in <ArrowRight size={15} /></a>
          ) : (
            <span className="local-mode">Local mode</span>
          )}
        </nav>
      </header>
      <main className={user ? 'dashboard-main' : undefined}>
        {user ? (
          <section className="dashboard-welcome">
            <div>
              <div className="eyebrow"><span /> YOUR DOCUMENT WORKSPACE</div>
              <h1>Welcome back, {firstName}</h1>
              <p>Pick up where you left off or create a new combined PDF.</p>
            </div>
            <a className="primary" href="#workspace"><FilePlus2 size={17} /> New merge</a>
          </section>
        ) : (
          <section className="hero">
          <div className="eyebrow"><span /> SIMPLE DOCUMENT WORKFLOW</div>
          <h1>Every document.<br /><em>One beautiful PDF.</em></h1>
          <p className="lead">Collect files, bring them into order, and combine everything into one polished PDF. No desktop software required.</p>
          <a className="primary" href="#workspace">Start combining documents <ArrowRight size={17} /></a>
          <div className="trust"><ShieldCheck size={16} /> Files are processed in your DocuMerge workspace</div>
          </section>
        )}

        <div className={user ? 'dashboard-grid' : undefined}>
        <section className={user ? 'workspace workspace-dashboard' : 'workspace'} id="workspace">
          <div className="section-head">
            <div><div className="eyebrow">{user ? 'NEW MERGE' : 'YOUR WORKSPACE'}</div><h2>{user ? 'Combine documents.' : 'Bring it all together.'}</h2></div>
            <span className="secure"><ShieldCheck size={15} /> Private by default</span>
          </div>

          {authConfig.google_login_enabled && !user && (
            <div className="auth-card" id="account">
              <div><strong>Sign in to DocuMerge</strong><p>Use your Google account to create and manage private jobs.</p></div>
              <GoogleSignIn
                clientId={authConfig.google_client_id}
                nonce={authConfig.nonce}
                onCredential={signIn}
                onError={setError}
              />
            </div>
          )}

          <label className="drop">
            <input type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.docx" onChange={(event) => add(event.target.files)} />
            <span className="upload-icon"><FilePlus2 size={25} /></span>
            <strong>Drop your documents here</strong>
            <span>or click to browse · PDF, JPG, PNG, DOCX</span>
            <small>Up to 20 files · 25 MB each</small>
          </label>

          <div className="drive-import">
            <div className="drive-heading"><Link2 size={17} /><strong>Import from Google Drive</strong></div>
            <label htmlFor="drive-links">Paste public share links (one per line)</label>
            <textarea
              id="drive-links"
              value={driveLinks}
              onChange={(event) => setDriveLinks(event.target.value)}
              placeholder={'https://drive.google.com/file/d/.../view'}
              rows={2}
              disabled={!driveEnabled}
            />
            <small>
              {driveEnabled
                ? "Files must be shared as 'Anyone with the link'. Google Docs, Sheets, and Slides are exported as PDF."
                : 'Drive link importing is not configured on the server.'}
            </small>
          </div>

          {files.length > 0 && (
            <div className="file-list">
              <div className="list-title">{files.length} local document{files.length !== 1 ? 's' : ''} selected <span>Order = PDF order</span></div>
              {files.map((file, index) => (
                <div className="file" key={`${file.name}-${index}`}>
                  <div className="filetype">{file.name.split('.').pop()?.toUpperCase()}</div>
                  <div className="file-info"><b>{file.name}</b><small>{fmt(file.size)}</small></div>
                  <button className="remove" onClick={() => remove(index)} aria-label={`Remove ${file.name}`}><Trash2 size={17} /></button>
                </div>
              ))}
            </div>
          )}
          {links.length > 0 && <p className="drive-count">{links.length} Google Drive link{links.length !== 1 ? 's' : ''} will be imported after the local files.</p>}

          {error && <div className="error" role="alert">{error}</div>}
          {authConfig.google_login_enabled && !user && (
            <p className="helper">Sign in with Google before creating or importing a document.</p>
          )}
          <button
            className="generate"
            disabled={!canGenerate || busy || (authConfig.google_login_enabled && !user)}
            onClick={generate}
          >
            {busy ? 'Creating your PDF…' : 'Generate combined PDF'} <ArrowRight size={17} />
          </button>
          {job && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="result">
              <CheckCircle2 size={22} />
              <div><b>Your PDF is ready</b><p>{job.page_count} pages · {fmt(job.size)}</p></div>
              <a href={`${API}/api/jobs/${job.job_id}/download`}><Download size={17} /> Download</a>
            </motion.div>
          )}
          <p className="helper">Your files are processed in the order shown. DOCX conversion requires LibreOffice on the server.</p>
        </section>

        {user && (
          <section className="history-panel" id="history">
            <div className="history-heading">
              <div>
                <div className="eyebrow">YOUR LIBRARY</div>
                <h2>My documents</h2>
                <p>Find, download, or remove your recent merges.</p>
              </div>
              <button
                className="history-refresh"
                onClick={() => void refreshHistory()}
                disabled={historyLoading}
                aria-label="Refresh document history"
                title="Refresh"
              >
                <RefreshCw size={17} className={historyLoading ? 'is-spinning' : undefined} />
              </button>
            </div>

            <div className="history-stats">
              <div><Clock3 size={16} /><strong>{history.length}</strong><span>Merges</span></div>
              <div><FileText size={16} /><strong>{totalPages}</strong><span>Pages</span></div>
              <div><Files size={16} /><strong>{totalFiles}</strong><span>Source files</span></div>
            </div>

            {history.length > 0 && (
              <label className="history-search">
                <Search size={16} aria-hidden="true" />
                <input
                  type="search"
                  aria-label="Search your documents"
                  placeholder="Search output or source filename"
                  value={historySearch}
                  onChange={(event) => setHistorySearch(event.target.value)}
                />
              </label>
            )}

            {historyError && <div className="error" role="alert">{historyError}</div>}
            {historyLoading && history.length === 0 ? (
              <p className="history-state">Loading your documents…</p>
            ) : history.length === 0 ? (
              <div className="history-empty">
                <span><Files size={22} /></span>
                <strong>Your library is ready</strong>
                <p>Your completed merges will appear here.</p>
                <a href="#workspace">Create your first merge</a>
              </div>
            ) : visibleHistory.length === 0 ? (
              <p className="history-state">No documents match “{historySearch}”.</p>
            ) : (
              <div className="history-list">
                {visibleHistory.map((item) => (
                  <article className="history-item" key={item.job_id}>
                    <span className="history-file-icon"><FileText size={19} /></span>
                    <div className="history-item-info">
                      <strong title={item.output_name}>{item.output_name}</strong>
                      <span>{item.files.length} file{item.files.length === 1 ? '' : 's'} · {item.page_count} page{item.page_count === 1 ? '' : 's'} · {fmt(item.size)}</span>
                      <small>{new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.created_at))}</small>
                    </div>
                    <div className="history-actions">
                      <a
                        href={`${API}/api/jobs/${item.job_id}/download`}
                        aria-label={`Download ${item.output_name}`}
                        title="Download PDF"
                      >
                        <Download size={17} />
                      </a>
                      <button
                        onClick={() => void deleteHistoryJob(item)}
                        disabled={deletingJobId !== null}
                        aria-label={`Delete ${item.output_name}`}
                        title="Delete"
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}
        </div>

        {!user && <section className="features" id="features">
          <div className="eyebrow">MADE TO FEEL EFFORTLESS</div>
          <h2>A simpler way to work with documents.</h2>
          <div className="feature-grid">
            <article><Files /><h3>One clean workflow</h3><p>Bring PDFs, images, and Word documents into a single place.</p></article>
            <article><ArrowRight /><h3>Your order matters</h3><p>Choose the order before generating your combined document.</p></article>
            <article id="privacy"><ShieldCheck /><h3>Privacy by design</h3><p>Local mode stores files on the server workspace with configurable retention.</p></article>
          </div>
        </section>}
      </main>
      <footer>
        <a className="brand" href="#"><span className="brand-icon"><Files size={18} /></span>docu<span>merge</span></a>
        <span>Collect. Convert. Combine. Simplify.</span>
        <small>© 2026 DocuMerge · Review the deployment guide before public launch.</small>
      </footer>
    </div>
  );
}
