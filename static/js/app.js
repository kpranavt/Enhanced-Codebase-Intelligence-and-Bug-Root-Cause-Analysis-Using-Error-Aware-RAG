window.CodeLens = window.CodeLens || {};

(function (ns) {
  const { useState, useEffect } = React;
  const { Badge, StatusBadge, ToastHost } = ns.ui;
  const { DashboardView, RepositoriesView, ChatView } = ns.viewsCore;
  const { BugAnalysisView } = ns.viewsBug;
  const { CodeExplorerView, ArchitectureView } = ns.viewsExplore;
  const { EvaluationView, SettingsView } = ns.viewsEval;

  function readTheme() {
    try {
      return localStorage.getItem("codelens_theme") === "light" ? "light" : "dark";
    } catch (_) {
      return "dark";
    }
  }

  const NAV_ITEMS = [
    { id: "dashboard", group: "Workflow", icon: "◧", label: "Dashboard", desc: "Overview of your repositories and recent activity." },
    { id: "repos", group: "Workflow", icon: "▤", label: "Repositories", desc: "Add a repository, then index it so it can be searched." },
    { id: "bugs", group: "Workflow", icon: "✦", label: "Bug Analysis", highlight: true, desc: "Describe a bug or paste an error to find the likely root cause." },
    { id: "chat", group: "Workflow", icon: "❝", label: "Codebase Chat", desc: "Ask questions about the code and get answers with sources." },
    { id: "explorer", group: "Insights", icon: "⌕", label: "Code Explorer", desc: "Browse files and symbols in the indexed repository." },
    { id: "architecture", group: "Insights", icon: "⬡", label: "Architecture", desc: "See how files and functions depend on each other." },
    { id: "evaluation", group: "Insights", icon: "▦", label: "Evaluation", desc: "Compare the proposed ranker against the baseline on test cases." },
    { id: "settings", group: "System", icon: "⚙", label: "Settings", desc: "Tune retrieval and ranking, or reset demo data." },
  ];
  const NAV_GROUPS = ["Workflow", "Insights", "System"];

  function App() {
    const [page, setPage] = useState("dashboard");
    const [mobileNav, setMobileNav] = useState(false);
    const [theme, setTheme] = useState(readTheme);
    const [repoInitialTab, setRepoInitialTab] = useState("local");
    const [dashboard, setDashboard] = useState(null);
    const [repos, setRepos] = useState([]);
    const [activeRepoId, setActiveRepoId] = useState(() => localStorage.getItem("codelens_active_repo") || "");

    const refreshData = async () => {
      try {
        const dash = await ns.api.dashboard();
        setDashboard(dash);
        const repoList = dash.repositories || [];
        setRepos(repoList);
        if (!activeRepoId || !repoList.some((r) => r.id === activeRepoId)) {
          const firstReady = repoList.find((r) => r.status === "ready") || repoList[0];
          if (firstReady) {
            setActiveRepoId(firstReady.id);
            localStorage.setItem("codelens_active_repo", firstReady.id);
          } else {
            setActiveRepoId("");
          }
        }
      } catch (err) {
        console.error("Failed loading dashboard:", err);
      }
    };

    useEffect(() => {
      refreshData();
    }, []);

    useEffect(() => {
      document.documentElement.dataset.theme = theme;
      try { localStorage.setItem("codelens_theme", theme); } catch (_) {}
      const highlightTheme = document.getElementById("highlight-theme");
      if (highlightTheme) {
        highlightTheme.href = theme === "light"
          ? "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/styles/github.min.css"
          : "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/styles/github-dark.min.css";
      }
    }, [theme]);

    const handleSelectRepo = (id) => {
      setActiveRepoId(id);
      localStorage.setItem("codelens_active_repo", id);
    };

    const activeRepo = repos.find((r) => r.id === activeRepoId) || null;

    const navigate = (target, repoTab = "local") => {
      setPage(target);
      setMobileNav(false);
      if (target === "repos") setRepoInitialTab(repoTab);
      if (target === "dashboard" || target === "repos") {
        refreshData();
      }
    };

    return (
      <div className="min-h-screen flex app-shell bg-[#070b14] text-slate-100">
        {/* Sidebar */}
        <aside className={`fixed inset-y-0 left-0 z-40 w-64 bg-[#0b1120] border-r border-slate-800/90 flex flex-col transform transition-transform duration-200 lg:static lg:translate-x-0 ${mobileNav ? "translate-x-0" : "-translate-x-full"}`}>
          <div className="p-5 border-b border-slate-800/80">
            <div className="flex items-center gap-2.5">
              <div className="brand-mark" aria-label="RV College of Engineering">
                <img src="/static/images/rvce-logo.png" alt="RV College of Engineering logo" />
              </div>
              <div>
                <div className="text-sm font-bold text-slate-50 tracking-tight">CodeLens</div>
                <div className="brand-subtitle text-[10px] font-medium text-slate-400">Engineering Intelligence Platform</div>
              </div>
            </div>
          </div>

          <div className="p-4 border-b border-slate-800/80 space-y-1.5">
            <label className="text-[10px] font-mono uppercase tracking-wider text-slate-400">Active Repository</label>
            <select
              value={activeRepoId}
              onChange={(e) => handleSelectRepo(e.target.value)}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            >
              {repos.length === 0 && <option value="">No repositories added</option>}
              {repos.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name} ({r.status})
                </option>
              ))}
            </select>
          </div>

          <nav className="flex-1 p-3 overflow-y-auto space-y-4" aria-label="Main">
            {NAV_GROUPS.map((group) => (
              <div key={group} className="space-y-1">
                <div className="px-3 text-[10px] font-mono uppercase tracking-wider text-slate-500">{group}</div>
                {NAV_ITEMS.filter((i) => i.group === group).map((item) => {
                  const active = page === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => navigate(item.id)}
                      aria-current={active ? "page" : undefined}
                      className={`w-full text-left px-3 py-2 rounded-lg text-xs font-medium transition flex items-center gap-2.5 ${
                        active
                          ? "bg-indigo-600/20 text-indigo-200 border border-indigo-500/40"
                          : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent"
                      }`}
                    >
                      <span className="w-4 text-center opacity-80" aria-hidden="true">{item.icon}</span>
                      <span className="flex-1">{item.label}</span>
                      {item.highlight && <Badge tone="purple">Core</Badge>}
                    </button>
                  );
                })}
              </div>
            ))}
          </nav>

        </aside>

        {mobileNav && (
          <div onClick={() => setMobileNav(false)} className="fixed inset-0 bg-black/60 z-30 lg:hidden" />
        )}

        {/* Main Workspace */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="app-header h-14 border-b border-slate-800/90 bg-[#0b1120]/80 backdrop-blur px-4 md:px-6 flex items-center justify-between gap-3 sticky top-0 z-20">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setMobileNav(!mobileNav)}
                className="lg:hidden p-1.5 rounded bg-slate-800 text-slate-200 border border-slate-700 text-xs"
              >
                Menu
              </button>
              <span className="text-sm font-semibold text-slate-100">
                {NAV_ITEMS.find((n) => n.id === page)?.label}
              </span>
              {activeRepo && (
                <div className="hidden sm:flex items-center gap-2">
                  <span className="text-slate-600">/</span>
                  <span className="text-xs font-mono text-slate-300">{activeRepo.name}</span>
                  <StatusBadge status={activeRepo.status} />
                </div>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setTheme((current) => current === "dark" ? "light" : "dark")}
                aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
                aria-pressed={theme === "light"}
                className="theme-toggle px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
              >
                {theme === "dark" ? "☼ Light" : "☾ Dark"}
              </button>
              <button
                onClick={() => navigate("bugs")}
                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-purple-600/20 hover:bg-purple-600/30 text-purple-200 border border-purple-500/30 transition"
              >
                Analyze Bug
              </button>
              <button
                onClick={() => navigate("repos")}
                className="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
              >
                Repositories
              </button>
            </div>
          </header>

          <main className="flex-1 p-4 md:p-6 max-w-7xl w-full mx-auto">
            <p className="text-xs text-slate-400 mb-4">{NAV_ITEMS.find((n) => n.id === page)?.desc}</p>
            {page === "dashboard" && (
              <DashboardView
                dashboard={dashboard}
                activeRepo={activeRepo}
                onSelectRepo={handleSelectRepo}
                onNavigate={navigate}
              />
            )}
            {page === "repos" && (
              <RepositoriesView
                repos={repos}
                activeRepoId={activeRepoId}
                onSelectRepo={handleSelectRepo}
                onRefresh={refreshData}
                initialTab={repoInitialTab}
              />
            )}
            {page === "chat" && <ChatView activeRepo={activeRepo} onNavigate={navigate} />}
            {page === "bugs" && <BugAnalysisView activeRepo={activeRepo} onNavigate={navigate} />}
            {page === "explorer" && <CodeExplorerView activeRepo={activeRepo} onNavigate={navigate} />}
            {page === "architecture" && <ArchitectureView activeRepo={activeRepo} onNavigate={navigate} />}
            {page === "evaluation" && <EvaluationView />}
            {page === "settings" && <SettingsView />}
          </main>
        </div>
        <ToastHost />
      </div>
    );
  }

  ReactDOM.createRoot(document.getElementById("root")).render(<App />);
})(window.CodeLens);
