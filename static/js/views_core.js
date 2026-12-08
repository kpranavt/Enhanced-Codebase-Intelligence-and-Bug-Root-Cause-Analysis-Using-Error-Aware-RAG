window.CodeLens = window.CodeLens || {};

(function (ns) {
  const { useState, useEffect, useRef } = React;
  const { Badge, StatusBadge, EmptyState, CodeEvidenceCard, MarkdownBlock } = ns.ui;

  function DashboardView({ dashboard, activeRepo, onSelectRepo, onNavigate }) {
    const totals = (dashboard && dashboard.totals) || {
      repositories: 0,
      ready: 0,
      files: 0,
      functions: 0,
      classes: 0,
      chunks: 0,
    };
    const repos = (dashboard && dashboard.repositories) || [];
    const activity = (dashboard && dashboard.recent_activity) || [];

    const stats = [
      { label: "Ready repositories", value: `${totals.ready} / ${totals.repositories}`, icon: "▤", tone: "indigo" },
      { label: "Files indexed", value: totals.files, icon: "⌘", tone: "sky" },
      { label: "Functions mapped", value: totals.functions, icon: "ƒ", tone: "emerald" },
      { label: "Classes mapped", value: totals.classes, icon: "◇", tone: "purple" },
    ];
    const actions = [
      { title: "Ask about your code", description: "Explore symbols, behavior, and call paths with cited answers.", label: "Open Codebase Chat", icon: "✳", tone: "indigo", target: "chat" },
      { title: "Trace a bug", description: "Rank likely root causes from an error report and stack trace.", label: "Start bug analysis", icon: "⌁", tone: "purple", target: "bugs" },
      { title: "Upload a repository", description: "Import a ZIP archive and index its source code.", label: "Choose ZIP file", icon: "↑", tone: "sky", target: "repos", tab: "zip" },
      { title: "See the architecture", description: "Browse files, symbols, and their likely relationships.", label: "Open architecture", icon: "⬡", tone: "emerald", target: "architecture" },
    ];

    return (
      <div className="dashboard-layout space-y-7">
        <section className="dashboard-hero relative overflow-hidden rounded-2xl p-6 md:p-8">
          <div className="hero-glow hero-glow-one" />
          <div className="hero-glow hero-glow-two" />
          <div className="relative z-10 max-w-3xl">
            <div className="flex flex-wrap items-center gap-2 mb-5">
              <span className="hero-eyebrow"><span className="status-dot" /> CODELENS WORKSPACE</span>
            </div>
            <h1 className="text-2xl md:text-4xl font-bold text-slate-50 tracking-tight leading-tight">
              Understand your codebase.<br className="hidden md:block" /> Trace bugs to evidence.
            </h1>
            <p className="mt-4 text-sm md:text-base text-slate-400 leading-relaxed max-w-2xl">
              Search code by meaning and symbols, inspect how components connect, and investigate errors with ranked, citation-backed evidence.
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-3">
              <button onClick={() => onNavigate("chat")} className="hero-primary px-4 py-2.5 rounded-lg text-sm font-semibold text-white transition">
                <span aria-hidden="true">✳</span> Chat with this repository <span aria-hidden="true">→</span>
              </button>
              <button onClick={() => onNavigate("bugs")} className="hero-secondary px-4 py-2.5 rounded-lg text-sm font-semibold transition">
                Analyze a bug
              </button>
              {activeRepo && <span className="hero-repo-state"><span className="status-dot" /> {activeRepo.status === "ready" ? "Repository ready" : activeRepo.status}</span>}
            </div>
          </div>
        </section>

        <section aria-label="Repository statistics" className="grid grid-cols-2 xl:grid-cols-4 gap-3 md:gap-4">
          {stats.map((s) => (
            <div key={s.label} className="stat-card panel-card rounded-xl p-4 md:p-5">
              <div className="flex items-center justify-between gap-2">
                <div className="text-xs md:text-sm text-slate-400">{s.label}</div>
                <span className={`stat-icon stat-${s.tone}`} aria-hidden="true">{s.icon}</span>
              </div>
              <div className="text-2xl md:text-3xl font-bold text-slate-50 font-mono mt-3">{s.value}</div>
            </div>
          ))}
        </section>

        <section aria-labelledby="quick-actions-title" className="space-y-3">
          <div className="flex items-end justify-between gap-3">
            <div>
              <div className="section-kicker">GET STARTED</div>
              <h2 id="quick-actions-title" className="text-lg font-semibold text-slate-100 mt-1">What would you like to do?</h2>
            </div>
            <button onClick={() => onNavigate("repos")} className="text-xs font-semibold text-indigo-400 hover:text-indigo-300 transition">Manage repositories →</button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 md:gap-4">
            {actions.map((action) => (
              <button key={action.title} onClick={() => onNavigate(action.target, action.tab)} className={`action-card action-${action.tone} text-left rounded-xl p-4 md:p-5 transition group`}>
                <span className="action-icon" aria-hidden="true">{action.icon}</span>
                <span className="block mt-4 text-sm font-semibold text-slate-100">{action.title}</span>
                <span className="block mt-1.5 text-xs leading-relaxed text-slate-400 min-h-10">{action.description}</span>
                <span className="action-link mt-4 inline-flex items-center gap-2 text-xs font-semibold">{action.label}<span className="transition-transform group-hover:translate-x-1">→</span></span>
              </button>
            ))}
          </div>
        </section>

        {repos.length === 0 ? (
          <EmptyState
            title="No Repositories Indexed Yet"
            description="Add a local directory (such as ./examples/sample_repo), clone a public GitHub URL, or upload a repository ZIP archive to start exploring and diagnosing bugs."
            action={
              <button onClick={() => onNavigate("repos")} className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white transition">
                Add Your First Repository
              </button>
            }
          />
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 panel-card rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-100">Repositories</h2>
                <button onClick={() => onNavigate("repos")} className="text-xs text-indigo-400 hover:text-indigo-300">
                  Manage all →
                </button>
              </div>
              <div className="space-y-2.5">
                {repos.map((repo) => (
                  <div
                    key={repo.id}
                    onClick={() => onSelectRepo(repo.id)}
                    className={`p-3.5 rounded-lg border cursor-pointer transition flex flex-wrap items-center justify-between gap-3 ${
                      activeRepo && activeRepo.id === repo.id
                        ? "bg-indigo-500/10 border-indigo-500/40"
                        : "bg-slate-900/60 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-slate-100">{repo.name}</span>
                        <StatusBadge status={repo.status} />
                        {activeRepo && activeRepo.id === repo.id && <Badge tone="indigo">Active</Badge>}
                      </div>
                      <div className="text-xs font-mono text-slate-400 truncate mt-1">{repo.location}</div>
                    </div>
                    <div className="text-xs font-mono text-slate-300 flex items-center gap-3">
                      <span>{repo.file_count} files</span>
                      <span>{repo.function_count} fn</span>
                      <span>{repo.class_count} cls</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="lg:col-span-5 panel-card rounded-xl p-5 space-y-4">
              <h2 className="text-sm font-semibold text-slate-100">Recent Activity</h2>
              {activity.length === 0 ? (
                <div className="text-xs text-slate-500 py-6 text-center">No recorded operations yet.</div>
              ) : (
                <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                  {activity.map((item, idx) => (
                    <div key={idx} className="p-3 rounded-lg bg-slate-900/60 border border-slate-800 text-xs space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <Badge tone={item.kind === "bug" ? "purple" : item.kind === "index" ? "emerald" : "sky"}>
                          {item.kind}
                        </Badge>
                        <span className="text-[11px] text-slate-500 font-mono">{ns.formatDate(item.at)}</span>
                      </div>
                      <p className="text-slate-300">{item.message}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    );
  }

  function RepositoriesView({ repos, activeRepoId, onSelectRepo, onRefresh, initialTab = "local" }) {
    const [tab, setTab] = useState(initialTab);
    const [localPath, setLocalPath] = useState("./examples/sample_repo");
    const [localName, setLocalName] = useState("");
    const [gitUrl, setGitUrl] = useState("");
    const [zipFile, setZipFile] = useState(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    const [statuses, setStatuses] = useState({});

    useEffect(() => {
      const indexingRepos = repos.filter((r) => r.status === "indexing");
      if (indexingRepos.length === 0) return;

      const timer = setInterval(async () => {
        const next = {};
        let finishedAny = false;
        for (const r of indexingRepos) {
          try {
            const st = await ns.api.indexStatus(r.id);
            next[r.id] = st;
            if (st.status !== "running" && st.status !== "indexing") {
              finishedAny = true;
            }
          } catch {
            // ignore transient poll errors
          }
        }
        setStatuses((prev) => ({ ...prev, ...next }));
        if (finishedAny) {
          onRefresh();
        }
      }, 900);

      return () => clearInterval(timer);
    }, [repos]);

    const handleAdd = async (e) => {
      e.preventDefault();
      setBusy(true);
      setError(null);
      try {
        let created = null;
        if (tab === "local") {
          created = await ns.api.addLocalRepo(localPath.trim(), localName.trim());
        } else if (tab === "github") {
          const url = gitUrl.trim();
          if (!/^https:\/\/(github\.com|gitlab\.com|bitbucket\.org)\/[\w.-]+\/[\w.-]+?(\.git)?\/?$/.test(url)) {
            throw new Error("Enter a repository URL like https://github.com/owner/repo");
          }
          created = await ns.api.cloneRepo(url);
        } else {
          if (!zipFile) throw new Error("Choose a .zip file to upload.");
          if (!zipFile.name.toLowerCase().endsWith(".zip")) throw new Error("Only .zip files can be uploaded.");
          if (zipFile.size > 200 * 1024 * 1024) throw new Error("The zip file is larger than 200 MB.");
          created = await ns.api.uploadRepo(zipFile);
        }
        onSelectRepo(created.id);
        await ns.api.startIndex(created.id);
        await onRefresh();
        ns.toast.success(`Added ${created.name || "repository"}. Indexing has started.`);
      } catch (err) {
        setError(err.message);
      } finally {
        setBusy(false);
      }
    };

    const handleIndex = async (id) => {
      setError(null);
      try {
        await ns.api.startIndex(id);
        await onRefresh();
        ns.toast.info("Indexing started.");
      } catch (err) {
        setError(err.message);
      }
    };

    const handleCancel = async (id) => {
      setError(null);
      try {
        await ns.api.cancelIndex(id);
        await onRefresh();
      } catch (err) {
        setError(err.message);
      }
    };

    const handleDelete = async (id) => {
      const repo = repos.find((r) => r.id === id);
      if (!ns.ui.confirmAction(`Remove "${repo ? repo.name : "this repository"}" and its index? This cannot be undone.`)) return;
      setError(null);
      try {
        await ns.api.deleteRepo(id);
        await onRefresh();
        ns.toast.success("Repository removed.");
      } catch (err) {
        setError(err.message);
      }
    };

    return (
      <div className="space-y-6">
        <div className="panel-card rounded-xl p-6 space-y-5">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Add &amp; Index Repository</h2>
            <p className="text-xs text-slate-400 mt-1">
              Connect a local folder, clone a public GitHub repository, or upload a ZIP archive. Source files are parsed with Tree-sitter AST chunking and indexed into ChromaDB + BM25.
            </p>
          </div>

          <div className="flex gap-2 border-b border-slate-800 pb-2 text-xs font-medium">
            {[
              { id: "local", label: "Local Directory" },
              { id: "github", label: "GitHub URL" },
              { id: "zip", label: "Upload ZIP" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`px-3 py-1.5 rounded-md transition ${
                  tab === t.id ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/70"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <form onSubmit={handleAdd} className="space-y-4">
            {tab === "local" && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="md:col-span-2 space-y-1.5">
                  <label className="text-xs font-medium text-slate-300">Repository Folder Path</label>
                  <input
                    type="text"
                    value={localPath}
                    onChange={(e) => setLocalPath(e.target.value)}
                    placeholder="./examples/sample_repo"
                    className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-indigo-500"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-300">Display Name (optional)</label>
                  <input
                    type="text"
                    value={localName}
                    onChange={(e) => setLocalName(e.target.value)}
                    placeholder="sample-auth-service"
                    className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                  />
                </div>
              </div>
            )}

            {tab === "github" && (
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-300">Public HTTPS GitHub URL</label>
                <input
                  type="url"
                  value={gitUrl}
                  onChange={(e) => setGitUrl(e.target.value)}
                  placeholder="https://github.com/org/repo"
                  className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-indigo-500"
                />
              </div>
            )}

            {tab === "zip" && (
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-300">Repository ZIP Archive</label>
                <input
                  type="file"
                  accept=".zip"
                  onChange={(e) => setZipFile(e.target.files[0] || null)}
                  className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs text-slate-300"
                />
              </div>
            )}

            {error && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
                {error}
              </div>
            )}

            <div className="flex items-center gap-3">
              <button
                type="submit"
                disabled={busy}
                className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white transition"
              >
                {busy ? "Adding & Starting Index..." : "Add & Index Repository"}
              </button>
              {tab === "local" && (
                <button
                  type="button"
                  onClick={() => setLocalPath("./examples/sample_repo")}
                  className="text-xs text-indigo-400 hover:text-indigo-300"
                >
                  Use bundled sample_repo
                </button>
              )}
            </div>
          </form>
        </div>

        <div className="panel-card rounded-xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">Registered Repositories ({repos.length})</h2>
            <button onClick={onRefresh} className="text-xs text-slate-400 hover:text-slate-200">Refresh</button>
          </div>

          {repos.length === 0 ? (
            <EmptyState
              title="No repositories registered"
              description="Use the form above to register a local directory, GitHub repository, or ZIP archive."
            />
          ) : (
            <div className="space-y-3">
              {repos.map((repo) => {
                const live = statuses[repo.id];
                const isIndexing = repo.status === "indexing";
                return (
                  <div key={repo.id} className="p-4 rounded-xl bg-slate-900/70 border border-slate-800 space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-slate-100">{repo.name}</span>
                          <StatusBadge status={repo.status} />
                          <Badge tone="slate">{repo.source_type}</Badge>
                          {repo.id === activeRepoId && <Badge tone="indigo">Selected</Badge>}
                        </div>
                        <div className="text-xs font-mono text-slate-400 break-all">{repo.location}</div>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          onClick={() => onSelectRepo(repo.id)}
                          className="px-2.5 py-1.5 rounded-md text-xs bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
                        >
                          Select
                        </button>
                        {isIndexing ? (
                          <button
                            onClick={() => handleCancel(repo.id)}
                            className="px-2.5 py-1.5 rounded-md text-xs bg-amber-600/20 hover:bg-amber-600/30 text-amber-300 border border-amber-500/30"
                          >
                            Cancel
                          </button>
                        ) : (
                          <button
                            onClick={() => handleIndex(repo.id)}
                            className="px-2.5 py-1.5 rounded-md text-xs bg-indigo-600/20 hover:bg-indigo-600/30 text-indigo-300 border border-indigo-500/30"
                          >
                            {repo.status === "ready" ? "Re-index" : "Index"}
                          </button>
                        )}
                        <button
                          onClick={() => handleDelete(repo.id)}
                          className="px-2.5 py-1.5 rounded-md text-xs bg-rose-600/15 hover:bg-rose-600/25 text-rose-300 border border-rose-500/30"
                        >
                          Delete
                        </button>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-4 text-xs font-mono text-slate-300">
                      <span>Files: {isIndexing && live ? live.file_count : repo.file_count}</span>
                      <span>Chunks: {isIndexing && live ? live.chunk_count : repo.chunk_count}</span>
                      <span>Functions: {repo.function_count}</span>
                      <span>Classes: {repo.class_count}</span>
                      <span>Last indexed: {ns.formatDate(repo.last_indexed_at)}</span>
                    </div>

                    {repo.languages && repo.languages.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {repo.languages.map((lang) => (
                          <Badge key={lang} tone="sky">{lang}</Badge>
                        ))}
                      </div>
                    )}

                    {isIndexing && live && (
                      <div className="text-xs font-mono text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded px-3 py-1.5">
                        Stage: {live.stage || "running"} • {live.file_count || 0} files • {live.chunk_count || 0} chunks
                      </div>
                    )}

                    {repo.error && (
                      <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/25 rounded px-3 py-2">
                        {repo.error}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    );
  }

  function ChatView({ activeRepo, onNavigate }) {
    const [messages, setMessages] = useState([]);
    const [question, setQuestion] = useState("");
    const [topK, setTopK] = useState(6);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const transcriptRef = useRef(null);
    const bottomRef = useRef(null);

    const loadHistory = async () => {
      if (!activeRepo) {
        setMessages([]);
        return;
      }
      try {
        const res = await ns.api.chatHistory(activeRepo.id);
        setMessages((res.messages || []).slice().reverse());
      } catch {
        // ignore
      }
    };

    useEffect(() => {
      loadHistory();
    }, [activeRepo && activeRepo.id]);

    useEffect(() => {
      if (messages.length > 0 || loading) {
        bottomRef.current?.scrollIntoView({ behavior: "smooth" });
      } else if (transcriptRef.current) {
        transcriptRef.current.scrollTop = 0;
      }
    }, [messages, loading]);

    if (!activeRepo || activeRepo.status !== "ready") {
      return (
        <EmptyState
          title="Select an Indexed Repository to Chat"
          description="Codebase Chat answers questions strictly from retrieved repository chunks. Index or select a ready repository first."
          action={
            <button onClick={() => onNavigate("repos")} className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white">
              Go to Repositories
            </button>
          }
        />
      );
    }

    const handleSend = async (e) => {
      if (e) e.preventDefault();
      if (!question.trim() || loading) return;
      const text = question.trim();
      setQuestion("");
      setError(null);
      setLoading(true);
      try {
        const saved = await ns.api.chat({
          repo_id: activeRepo.id,
          question: text,
          top_k: topK,
        });
        setMessages((prev) => [...prev, saved]);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    const handleClear = async () => {
      if (messages.length === 0) return;
      if (!ns.ui.confirmAction("Clear the chat history for this repository?")) return;
      try {
        await ns.api.clearChatHistory(activeRepo.id);
        setMessages([]);
        ns.toast.success("Chat history cleared.");
      } catch (err) {
        ns.toast.error(err.message);
      }
    };

    const samples = [
      { icon: "⌘", title: "Understand the architecture", prompt: "Explain the architecture of this project.", group: "Codebase overview" },
      { icon: "◎", title: "Find an implementation", prompt: "Where is authentication and authorization handled?", group: "Locate code" },
      { icon: "↗", title: "Trace a call path", prompt: "Trace the callers and callees of an important function.", group: "Dependencies" },
      { icon: "▤", title: "Explain a file", prompt: "Summarize the responsibilities of a key source file.", group: "File summary" },
    ];

    return (
      <div className="panel-card rounded-xl flex flex-col h-[calc(100vh-10.5rem)] min-h-[540px] overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3 bg-slate-900/70">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-100">Codebase Chat</h2>
            <Badge tone="indigo">{activeRepo.name}</Badge>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <div className="flex items-center gap-1.5 text-slate-400 font-mono">
              <span title="How many code passages to use as evidence">Sources:</span>
              <select value={topK} onChange={(e) => setTopK(Number(e.target.value))} className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-slate-200">
                {[4, 6, 8, 10, 12].map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </div>
            <button onClick={handleClear} disabled={messages.length === 0} className="disabled:opacity-40 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700">
              Clear
            </button>
          </div>
        </div>

        <div ref={transcriptRef} className={`flex-1 overflow-y-auto p-5 ${messages.length ? "space-y-5" : ""}`}>
          {messages.length === 0 ? (
            <div className="chat-empty-state w-full max-w-4xl mx-auto py-5 md:py-8">
              <div className="chat-welcome-header">
                <div className="chat-empty-kicker"><span className="status-dot" /> REPOSITORY ASSISTANT</div>
                <h3 className="text-xl md:text-2xl font-semibold text-slate-100 tracking-tight mt-3">What would you like to understand?</h3>
                <p className="text-sm text-slate-400 mt-2 max-w-2xl leading-relaxed">
                  Ask a question about <span className="font-semibold text-slate-200">{activeRepo.name}</span>. Answers are grounded in retrieved source code and include file citations.
                </p>
                <div className="chat-capabilities mt-4">
                  <span>Structure-aware search</span><span>Source citations</span><span>Repository scoped</span>
                </div>
              </div>
              <div className="chat-prompt-heading mt-7 mb-3">
                <span className="text-xs font-semibold text-slate-200">Start with a question</span>
                <span className="text-[11px] text-slate-500">Select a prompt to add it to the composer</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {samples.map((s) => (
                  <button
                    key={s.title}
                    onClick={() => setQuestion(s.prompt)}
                    className="chat-prompt-card group text-left"
                  >
                    <span className="chat-prompt-icon" aria-hidden="true">{s.icon}</span>
                    <span className="chat-prompt-copy">
                      <span className="chat-prompt-group">{s.group}</span>
                      <span className="chat-prompt-title">{s.title}</span>
                      <span className="chat-prompt-question">{s.prompt}</span>
                    </span>
                    <span className="chat-prompt-arrow" aria-hidden="true">↗</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div key={m.id} className="space-y-3">
                <div className="flex justify-end">
                  <div className="bg-indigo-600/90 text-white text-xs md:text-sm px-4 py-2.5 rounded-xl rounded-br-sm max-w-2xl">
                    {m.question}
                  </div>
                </div>
                <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="purple">{(m.retrieval_strategy || "hybrid").toUpperCase()}</Badge>
                      <Badge tone={(m.ai_explanation ?? m.llm_used) ? "emerald" : "slate"}>{(m.ai_explanation ?? m.llm_used) ? "Explained with Evidence" : "Retrieved Evidence"}</Badge>
                    </div>
                    <span className="text-[11px] font-mono text-slate-400">{(m.chunks || []).length} citations</span>
                  </div>
                  {m.note && <div className="text-[11px] font-mono text-slate-400">{m.note}</div>}
                  <MarkdownBlock content={(m.answer || "").trim()} />
                  {m.chunks && m.chunks.length > 0 && (
                    <div className="pt-3 border-t border-slate-800 space-y-2">
                      <div className="text-xs font-semibold text-slate-300">Retrieved Code Evidence</div>
                      {m.chunks.map((c, idx) => (
                        <CodeEvidenceCard key={c.id || idx} item={c} defaultExpanded={idx === 0} />
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          {loading && (
            <div className="p-4 rounded-xl bg-slate-900/70 border border-indigo-500/30 text-xs font-mono text-indigo-300 animate-pulse">
              Searching the code and writing an answer… this can take a few seconds.
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {error && (
          <div className="mx-5 mb-2 p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
            {error}
          </div>
        )}

        <form onSubmit={handleSend} className="chat-composer p-4 border-t border-slate-800 bg-slate-900/70 flex gap-3 items-end">
          <div className="flex-1 space-y-1">
          <textarea
            rows="2"
            maxLength={4000}
            aria-label="Your question"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Ask about a function, a file, or how parts connect. Enter sends, Shift+Enter adds a line."
            className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3.5 py-2.5 text-xs md:text-sm text-slate-100 focus:outline-none focus:border-indigo-500 resize-none"
          />
          <div className="text-[10px] font-mono text-slate-500 text-right">{question.length}/4000</div>
          </div>
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="px-5 py-2.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white transition h-10"
          >
            {loading ? "Sending…" : "Send"}
          </button>
        </form>
      </div>
    );
  }

  ns.viewsCore = { DashboardView, RepositoriesView, ChatView };
})(window.CodeLens);
