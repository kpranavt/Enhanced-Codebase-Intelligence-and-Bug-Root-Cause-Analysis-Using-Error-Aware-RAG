window.CodeLens = window.CodeLens || {};

(function (ns) {
  const { useState, useEffect } = React;
  const { Badge } = ns.ui;

  function EvaluationView() {
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [running, setRunning] = useState(false);
    const [includeSemantic, setIncludeSemantic] = useState(false);
    const [error, setError] = useState(null);

    const load = async () => {
      setLoading(true);
      try {
        const res = await ns.api.evalResults();
        setData(res);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    useEffect(() => {
      load();
    }, []);

    const handleRun = async () => {
      setRunning(true);
      setError(null);
      try {
        const res = await ns.api.runEvaluation(includeSemantic);
        setData(res);
      } catch (err) {
        setError(err.message);
      } finally {
        setRunning(false);
      }
    };

    const metricLabels = [
      { key: "top1_accuracy", label: "Top-1 Accuracy" },
      { key: "recall_at_1", label: "Recall@1" },
      { key: "recall_at_5", label: "Recall@5" },
      { key: "recall_at_10", label: "Recall@10" },
      { key: "mrr", label: "MRR" },
      { key: "precision_at_1", label: "Precision@1" },
      { key: "precision_at_5", label: "Precision@5" },
      { key: "citation_correct", label: "Citation Correctness" },
      { key: "root_cause_symbol_correct", label: "Root-Cause Symbol" },
      { key: "context_relevance", label: "Context Relevance" },
    ];

    return (
      <div className="space-y-6">
        <div className="panel-card rounded-xl p-6 flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1 max-w-2xl">
            <h2 className="text-lg font-semibold text-slate-100">Experimental Evaluation Dashboard</h2>
            <p className="text-xs text-slate-400">
              Compares the Baseline System (BM25 over title/description/error) against the Proposed Enhanced System (error parser, query enrichment, stack/symbol/structural ranking, and call-graph expansion) using <span className="font-mono text-slate-300">evaluation/cases.json</span> on <span className="font-mono text-slate-300">examples/sample_repo</span>.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input type="checkbox" checked={includeSemantic} onChange={(e) => setIncludeSemantic(e.target.checked)} />
              Include semantic embeddings
            </label>
            <button
              onClick={handleRun}
              disabled={running}
              className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white transition"
            >
              {running ? "Running Benchmark..." : "Run Evaluation"}
            </button>
          </div>
        </div>

        {error && (
          <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{error}</div>
        )}

        {loading ? (
          <div className="panel-card rounded-xl p-10 text-center text-xs font-mono text-slate-400">Loading evaluation state...</div>
        ) : !data || data.status === "not_run" ? (
          <div className="panel-card rounded-xl p-12 text-center space-y-2 border-dashed border-slate-700">
            <div className="text-base font-semibold text-slate-100">Evaluation has not been run yet.</div>
            <p className="text-xs text-slate-400">
              Click "Run Evaluation" above to compute real metrics from the bundled labeled benchmark.
            </p>
          </div>
        ) : (
          <div className="space-y-6">
            <div className="panel-card rounded-xl p-5 space-y-2 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="emerald">Completed</Badge>
                <Badge tone="indigo">{data.case_count} benchmark cases</Badge>
                <Badge tone={data.semantic_search_used ? "purple" : "slate"}>
                  {data.semantic_search_used ? "Semantic + Structural" : "Symbolic + Structural"}
                </Badge>
                <span className="font-mono text-slate-400">Run at: {ns.formatDate(data.created_at)}</span>
              </div>
              <p className="text-slate-300 leading-relaxed">{data.methodology}</p>
              {data.semantic_note && <p className="text-slate-400 font-mono text-[11px]">{data.semantic_note}</p>}
            </div>

            {/* Chart */}
            <div className="panel-card rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-100">Baseline vs Proposed System Comparison</h3>
                <div className="flex items-center gap-4 text-xs">
                  <span className="flex items-center gap-1.5 text-slate-300"><span className="w-3 h-3 rounded bg-slate-500 inline-block"></span> Baseline</span>
                  <span className="flex items-center gap-1.5 text-indigo-300"><span className="w-3 h-3 rounded bg-indigo-500 inline-block"></span> Proposed</span>
                </div>
              </div>
              <div className="space-y-3">
                {metricLabels.map((m) => {
                  const baseVal = Number((data.baseline && data.baseline[m.key]) || 0);
                  const propVal = Number((data.proposed && data.proposed[m.key]) || 0);
                  return (
                    <div key={m.key} className="grid grid-cols-12 items-center gap-3 text-xs">
                      <div className="col-span-4 md:col-span-3 text-slate-300 font-medium">{m.label}</div>
                      <div className="col-span-6 md:col-span-7 space-y-1">
                        <div className="h-2.5 rounded bg-slate-900 overflow-hidden">
                          <div className="h-full bg-slate-500 rounded" style={{ width: `${Math.min(100, baseVal * 100)}%` }}></div>
                        </div>
                        <div className="h-2.5 rounded bg-slate-900 overflow-hidden">
                          <div className="h-full bg-indigo-500 rounded" style={{ width: `${Math.min(100, propVal * 100)}%` }}></div>
                        </div>
                      </div>
                      <div className="col-span-2 text-right font-mono text-[11px] text-slate-300">
                        <div>{baseVal.toFixed(2)}</div>
                        <div className="text-indigo-300 font-semibold">{propVal.toFixed(2)}</div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Per-case table */}
            <div className="panel-card rounded-xl p-5 space-y-3 overflow-x-auto">
              <h3 className="text-sm font-semibold text-slate-100">Per-Case Localization Results</h3>
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 font-mono">
                    <th className="py-2 pr-3">Case</th>
                    <th className="py-2 pr-3">Gold Target</th>
                    <th className="py-2 pr-3">Baseline Top-1</th>
                    <th className="py-2 pr-3">Proposed Top-1</th>
                    <th className="py-2 pr-3">Baseline MRR</th>
                    <th className="py-2">Proposed MRR</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(data.cases || []).map((c) => (
                    <tr key={c.id} className="text-slate-300">
                      <td className="py-2.5 pr-3 font-medium">{c.title}</td>
                      <td className="py-2.5 pr-3 font-mono text-slate-400">{(c.gold_functions || []).join(", ")}</td>
                      <td className="py-2.5 pr-3 font-mono">{c.baseline?.top_function || "—"}</td>
                      <td className="py-2.5 pr-3 font-mono text-indigo-300">{c.proposed?.top_function || "—"}</td>
                      <td className="py-2.5 pr-3 font-mono">{Number(c.baseline?.mrr || 0).toFixed(2)}</td>
                      <td className="py-2.5 font-mono text-emerald-300">{Number(c.proposed?.mrr || 0).toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    );
  }

  function SettingsView() {
    const [settings, setSettings] = useState(null);
    const [saving, setSaving] = useState(false);
    const [statusMsg, setStatusMsg] = useState(null);
    const [error, setError] = useState(null);

    useEffect(() => {
      ns.api.getSettings().then(setSettings).catch((e) => setError(e.message));
    }, []);

    if (!settings) {
      return <div className="panel-card rounded-xl p-10 text-center text-xs font-mono text-slate-400">Loading configuration...</div>;
    }

    const update = (k, v) => setSettings((prev) => ({ ...prev, [k]: v }));
    const updateWeight = (k, v) =>
      setSettings((prev) => ({
        ...prev,
        ranking_weights: { ...prev.ranking_weights, [k]: Number(v) },
      }));

    const handleSave = async (e) => {
      e.preventDefault();
      setSaving(true);
      setStatusMsg(null);
      setError(null);
      try {
        const updated = await ns.api.saveSettings({
          top_k: Number(settings.top_k),
          expansion_depth: Number(settings.expansion_depth),
          max_related_functions: Number(settings.max_related_functions),
          max_context_chunks: Number(settings.max_context_chunks),
          max_context_tokens: Number(settings.max_context_tokens),
          embedding_backend: settings.embedding_backend,
          local_embedding_model: settings.local_embedding_model,
          ranking_weights: settings.ranking_weights,
        });
        setSettings(updated);
        setStatusMsg(null);
        ns.toast.success("Settings saved.");
      } catch (err) {
        setError(err.message);
      } finally {
        setSaving(false);
      }
    };

    const weightTotal = Object.values(settings.ranking_weights || {}).reduce((acc, v) => acc + Number(v || 0), 0) || 1;

    return (
      <form onSubmit={handleSave} className="space-y-6 max-w-4xl">
        <div className="panel-card rounded-xl p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-semibold text-slate-100">System &amp; RAG Settings</h2>
              <p className="text-xs text-slate-400 mt-0.5">Retrieval, ranking, and context settings for chat and bug analysis.</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div className="space-y-1.5">
              <label className="font-medium text-slate-300">Embedding Provider</label>
              <select
                value={settings.embedding_backend || ""}
                onChange={(e) => update("embedding_backend", e.target.value)}
                className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-slate-100"
              >
                <option value="local">Local (sentence-transformers)</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <label className="font-medium text-slate-300">Local Embedding Model</label>
              <input
                type="text"
                maxLength={120}
                pattern="[A-Za-z0-9][A-Za-z0-9._\-]*(/[A-Za-z0-9][A-Za-z0-9._\-]*)?"
                title="A model name like all-MiniLM-L6-v2 or org/model"
                value={settings.local_embedding_model}
                placeholder={settings.effective_local_embedding_model}
                onChange={(e) => update("local_embedding_model", e.target.value)}
                className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 font-mono text-slate-100"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-5 gap-4 text-xs">
            {[
              { key: "top_k", label: "Search results", min: 1, max: 20, help: "Code passages retrieved per question." },
              { key: "expansion_depth", label: "Call depth", min: 0, max: 3, help: "How many hops of callers/callees to follow." },
              { key: "max_related_functions", label: "Related functions", min: 0, max: 20, help: "Extra functions added from the call graph." },
              { key: "max_context_chunks", label: "Context passages", min: 1, max: 30, help: "Passages sent for the explanation." },
              { key: "max_context_tokens", label: "Context size (tokens)", min: 500, max: 20000, help: "Upper limit on explanation input." },
            ].map((field) => (
              <div key={field.key} className="space-y-1.5">
                <label htmlFor={`set-${field.key}`} className="font-medium text-slate-300">{field.label}</label>
                <input
                  id={`set-${field.key}`}
                  min={field.min}
                  max={field.max}
                  required
                  type="number"
                  value={settings[field.key]}
                  onChange={(e) => update(field.key, e.target.value)}
                  className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 font-mono text-slate-100 invalid:border-rose-500"
                />
                <p className="text-[10px] text-slate-500 leading-snug">{field.help} ({field.min}–{field.max})</p>
              </div>
            ))}
          </div>
        </div>

        <div className="panel-card rounded-xl p-6 space-y-4">
          <h3 className="text-sm font-semibold text-slate-100">Bug Location Ranking Weights (Auto-Normalized)</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            {Object.entries(settings.ranking_weights || {}).map(([key, val]) => {
              const pct = ((Number(val || 0) / weightTotal) * 100).toFixed(1);
              return (
                <div key={key} className="flex items-center justify-between gap-3 p-3 rounded-lg bg-slate-900/70 border border-slate-800">
                  <div>
                    <div className="font-mono text-slate-200">{key}</div>
                    <div className="text-[11px] text-slate-400">Normalized weight: {pct}%</div>
                  </div>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    max="10"
                    aria-label={`Weight for ${key}`}
                    value={val}
                    onChange={(e) => updateWeight(key, e.target.value)}
                    className="w-24 rounded-lg bg-[#090e1a] border border-slate-700 px-2.5 py-1.5 font-mono text-slate-100 text-right"
                  />
                </div>
              );
            })}
          </div>

          {error && <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{error}</div>}
          {statusMsg && <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300">{statusMsg}</div>}

          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white transition"
          >
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </div>

        <div className="panel-card rounded-xl p-6 space-y-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">Reset Demo Data</h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Clears chat history, bug analysis history, and the recent activity log. Indexed repositories and settings are kept.
            </p>
          </div>
          <button
            type="button"
            onClick={async () => {
              if (!window.confirm("Clear all chat history, bug reports, and recent activity?")) return;
              setError(null);
              try {
                const res = await ns.api.resetDemo();
                ns.toast.success(`Cleared ${res.chat_messages} chat messages, ${res.bug_reports} bug reports, and ${res.activity_entries} activity entries.`);
              } catch (err) {
                setError(err.message);
              }
            }}
            className="px-4 py-2 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-rose-300 border border-rose-500/40"
          >
            Reset Demo Data
          </button>
        </div>
      </form>
    );
  }

  ns.viewsEval = { EvaluationView, SettingsView };
})(window.CodeLens);
