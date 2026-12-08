window.CodeLens = window.CodeLens || {};

(function (ns) {
  const { useState, useEffect } = React;
  const { Badge, EmptyState, CodeEvidenceCard } = ns.ui;

  const SIGNAL_LABELS = {
    stack_trace: "Stack trace",
    symbol_match: "Symbol match",
    semantic: "Semantic",
    keyword: "Keyword",
    file_relevance: "File relevance",
    structural: "AST structure",
    dependency: "Call graph",
  };

  // Horizontal bars: how much each signal contributed to the final score.
  function SignalContributionChart({ location }) {
    const contributions = location.contributions || {};
    const signals = location.signals || {};
    const rows = Object.keys(SIGNAL_LABELS)
      .map((key) => ({ key, contribution: Number(contributions[key] || 0), raw: Number(signals[key] || 0) }))
      .sort((a, b) => b.contribution - a.contribution);
    const max = Math.max(0.0001, ...rows.map((r) => r.contribution));
    return (
      <div className="space-y-1.5" role="list" aria-label="Signal contributions to the ranking score">
        {rows.map((row) => (
          <div key={row.key} role="listitem" className="grid grid-cols-[7.5rem_1fr_3.5rem] items-center gap-2 text-[11px]">
            <span className="text-slate-300 truncate">{SIGNAL_LABELS[row.key]}</span>
            <div className="h-2.5 rounded-full bg-slate-800 overflow-hidden">
              <div
                className="h-full rounded-full bg-indigo-400"
                style={{ width: `${(row.contribution / max) * 100}%`, opacity: row.contribution > 0 ? 1 : 0 }}
                title={`signal ${row.raw.toFixed(2)} × weight = ${row.contribution.toFixed(3)}`}
              />
            </div>
            <span className="font-mono text-right text-slate-400">+{row.contribution.toFixed(3)}</span>
          </div>
        ))}
      </div>
    );
  }

  function LocationHero({ report, confTone }) {
    const top = (report.locations || [])[0];
    if (!report.most_likely_file || !top) {
      return (
        <div className="panel-card rounded-xl p-5 text-sm text-slate-300">
          No repository location could be matched to this report. Add a stack trace, error message, or function name.
        </div>
      );
    }
    const pct = typeof report.confidence === "number" ? Math.round(report.confidence * 100) : null;
    return (
      <div className="panel-card rounded-xl p-5 space-y-4 border border-indigo-500/40">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[11px] font-mono uppercase tracking-wide text-indigo-300">Most likely bug location</div>
            <div className="text-xl font-semibold text-slate-50 font-mono break-all mt-1">
              {report.most_likely_symbol_path || report.most_likely_symbol}
            </div>
            <div className="text-xs font-mono text-slate-400 mt-1 break-all">
              {report.most_likely_file}:{report.start_line}–{report.end_line}
            </div>
          </div>
          <div className="flex flex-col items-end gap-1.5">
            {report.confidence_label && (
              <Badge tone={confTone(report.confidence_label)}>
                Confidence: {report.confidence_label}{pct !== null ? ` (${pct}%)` : ""}
              </Badge>
            )}
            <Badge tone={(report.ai_explanation ?? report.llm_used) ? "emerald" : "slate"}>
              {(report.ai_explanation ?? report.llm_used) ? "Explained with Evidence" : "Evidence Ranking Only"}
            </Badge>
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div className="space-y-2">
            <div className="text-xs font-semibold text-slate-300">
              Why it ranked #1 <span className="font-mono font-normal text-slate-500">score {top.score?.toFixed(3)}</span>
            </div>
            <SignalContributionChart location={top} />
          </div>
          <div className="space-y-2">
            <div className="text-xs font-semibold text-slate-300">Evidence behind the ranking</div>
            <ul className="list-disc ml-4 text-xs text-slate-300 space-y-1">
              {(top.reasons || []).slice(0, 5).map((reason, i) => <li key={i}>{reason}</li>)}
            </ul>
            {report.root_cause && (
              <p className="text-xs text-slate-200 leading-relaxed pt-2 border-t border-slate-800">{report.root_cause}</p>
            )}
          </div>
        </div>
      </div>
    );
  }

  function BugAnalysisView({ activeRepo, onNavigate }) {
    const [form, setForm] = useState({
      title: "",
      description: "",
      error_message: "",
      exception_type: "",
      stack_trace: "",
      expected_behavior: "",
      actual_behavior: "",
      additional_context: "",
    });
    const [analyzing, setAnalyzing] = useState(false);
    const [parsing, setParsing] = useState(false);
    const [parsedPreview, setParsedPreview] = useState(null);
    const [report, setReport] = useState(null);
    const [history, setHistory] = useState([]);
    const [error, setError] = useState(null);
    const [samples, setSamples] = useState([]);

    const loadHistory = async () => {
      if (!activeRepo) {
        setHistory([]);
        return;
      }
      try {
        const res = await ns.api.bugHistory(activeRepo.id);
        setHistory(res.reports || []);
      } catch {
        // ignore
      }
    };

    useEffect(() => {
      loadHistory();
      setSamples([]);
      if (activeRepo && activeRepo.status === "ready") {
        ns.api.bugSamples(activeRepo.id).then((res) => setSamples(res.samples || [])).catch(() => {});
      }
    }, [activeRepo && activeRepo.id]);

    if (!activeRepo || activeRepo.status !== "ready") {
      return (
        <EmptyState
          title="Select an Indexed Repository for Bug Diagnosis"
          description="The Error-Aware Bug Root-Cause Analysis pipeline analyzes stack traces, exception types, and descriptions against a repository's AST index and call graph."
          action={
            <button onClick={() => onNavigate("repos")} className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white">
              Go to Repositories
            </button>
          }
        />
      );
    }

    const updateField = (k, v) => setForm((prev) => ({ ...prev, [k]: v }));

    const handleParsePreview = async () => {
      setParsing(true);
      setError(null);
      try {
        const parsed = await ns.api.parseError({ ...form, repo_id: activeRepo.id });
        setParsedPreview(parsed);
      } catch (err) {
        setError(err.message);
      } finally {
        setParsing(false);
      }
    };

    const handleAnalyze = async (e) => {
      e.preventDefault();
      if (analyzing) return;
      if (![form.title, form.description, form.error_message, form.stack_trace].some((v) => (v || "").trim())) {
        setError("Add at least a title, a description, an error message, or a stack trace.");
        return;
      }
      setAnalyzing(true);
      setError(null);
      try {
        const result = await ns.api.analyzeBug({ ...form, repo_id: activeRepo.id });
        setReport(result);
        ns.toast.success("Analysis complete. The most likely location is shown first.");
        setParsedPreview(result.parsed || null);
        await loadHistory();
      } catch (err) {
        setError(err.message);
      } finally {
        setAnalyzing(false);
      }
    };

    const handleSelectHistory = async (id) => {
      setError(null);
      try {
        const full = await ns.api.getBug(id);
        setReport(full);
      } catch (err) {
        setError(err.message);
      }
    };

    const fillSampleInput = (id) => {
      const sample = samples.find((item) => item.id === id);
      if (!sample) return;
      setForm({
        title: sample.title,
        description: sample.description,
        error_message: sample.error_message,
        exception_type: sample.exception_type,
        stack_trace: sample.stack_trace,
        expected_behavior: sample.expected_behavior,
        actual_behavior: sample.actual_behavior,
        additional_context: sample.additional_context,
      });
      setParsedPreview(null);
    };

    const confTone = (label) => {
      if (label === "high") return "emerald";
      if (label === "medium") return "amber";
      return "rose";
    };

    return (
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div className="xl:col-span-5 space-y-5">
          <form onSubmit={handleAnalyze} className="panel-card rounded-xl p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-100">Bug Report Analyzer</h2>
                <p className="text-xs text-slate-400">Active repo: <span className="font-mono text-indigo-300">{activeRepo.name}</span></p>
              </div>
              {samples.length > 0 && (
                <select
                  value=""
                  onChange={(e) => fillSampleInput(e.target.value)}
                  aria-label="Load a sample bug report"
                  className="text-[11px] font-mono w-40 shrink-0 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700"
                >
                  <option value="">Load sample bug…</option>
                  {samples.map((sample) => (
                    <option key={sample.id} value={sample.id}>{sample.title}</option>
                  ))}
                </select>
              )}
            </div>

            <div className="space-y-3">
              <div>
                <label className="text-xs font-medium text-slate-300">Bug Title</label>
                <input
                  type="text"
                  value={form.title}
                  maxLength={200}
                  onChange={(e) => updateField("title", e.target.value)}
                  placeholder="Short summary of the failure"
                  className="mt-1 w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div>
                <label className="text-xs font-medium text-slate-300">Bug Description</label>
                <textarea
                  rows="3"
                  value={form.description}
                  maxLength={20000}
                  onChange={(e) => updateField("description", e.target.value)}
                  placeholder="Describe what failed, affected workflow, or symptoms..."
                  className="mt-1 w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-medium text-slate-300">Exception Type</label>
                  <input
                    type="text"
                    value={form.exception_type}
                  maxLength={200}
                    onChange={(e) => updateField("exception_type", e.target.value)}
                    placeholder="e.g. AttributeError, TypeError"
                    className="mt-1 w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-indigo-500"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-300">Error Message</label>
                  <input
                    type="text"
                    value={form.error_message}
                  maxLength={8000}
                    onChange={(e) => updateField("error_message", e.target.value)}
                    placeholder="e.g. 'NoneType' object has no attribute 'get'"
                    className="mt-1 w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-indigo-500"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs font-medium text-slate-300">Stack Trace</label>
                <textarea
                  rows="5"
                  value={form.stack_trace}
                  maxLength={100000}
                  onChange={(e) => updateField("stack_trace", e.target.value)}
                  placeholder="Paste Python, JavaScript/TypeScript, Java, or Go stack trace..."
                  className="mt-1 w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-medium text-slate-300">Expected Behavior</label>
                  <textarea
                    rows="2"
                    value={form.expected_behavior}
                  maxLength={8000}
                    onChange={(e) => updateField("expected_behavior", e.target.value)}
                    placeholder="What should happen?"
                    className="mt-1 w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-300">Actual Behavior</label>
                  <textarea
                    rows="2"
                    value={form.actual_behavior}
                  maxLength={8000}
                    onChange={(e) => updateField("actual_behavior", e.target.value)}
                    placeholder="What actually happened?"
                    className="mt-1 w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                  />
                </div>
              </div>
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
                {error}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="submit"
                disabled={analyzing}
                className="flex-1 py-2.5 px-4 rounded-lg text-xs font-bold tracking-wide uppercase bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 disabled:opacity-50 text-white transition"
              >
                {analyzing ? "Analyzing Root Cause..." : "ANALYZE BUG"}
              </button>
              <button
                type="button"
                disabled={parsing}
                onClick={handleParsePreview}
                className="py-2.5 px-3.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
              >
                {parsing ? "Parsing..." : "Parse Error"}
              </button>
            </div>

            {analyzing && (
              <div className="p-3 rounded-lg bg-indigo-500/10 border border-indigo-500/30 text-xs font-mono text-indigo-300 space-y-1 animate-pulse">
                <div>Running Error-Aware Root-Cause Pipeline:</div>
                <div className="text-[11px] text-slate-400">
                  1. Parse error &amp; stack frames → 2. Enrich query → 3. Hybrid retrieval → 4. Explainable ranking → 5. Dependency expansion → 6. Grounded report
                </div>
              </div>
            )}
          </form>

          {parsedPreview && (
            <div className="panel-card rounded-xl p-4 space-y-2.5">
              <div className="text-xs font-semibold text-slate-200">Extracted Error Signals</div>
              <div className="flex flex-wrap gap-1.5 text-xs">
                {parsedPreview.exception_type && <Badge tone="rose">{parsedPreview.exception_type}</Badge>}
                {(parsedPreview.files || []).map((f) => <Badge key={f} tone="sky">{f}</Badge>)}
                {(parsedPreview.functions || []).map((fn) => <Badge key={fn} tone="indigo">{fn}()</Badge>)}
                {(parsedPreview.classes || []).map((c) => <Badge key={c} tone="purple">{c}</Badge>)}
              </div>
            </div>
          )}

          {history.length > 0 && (
            <div className="panel-card rounded-xl p-4 space-y-2.5">
              <div className="text-xs font-semibold text-slate-200">Previous Bug Reports</div>
              <div className="space-y-2 max-h-56 overflow-y-auto">
                {history.map((h) => (
                  <button
                    key={h.id}
                    type="button"
                    onClick={() => handleSelectHistory(h.id)}
                    className="w-full text-left p-2.5 rounded-lg bg-slate-900/70 hover:bg-slate-800 border border-slate-800 transition flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-medium text-slate-200 truncate">{h.title || h.bug_summary}</div>
                      <div className="text-[11px] font-mono text-slate-400 truncate">{h.most_likely_file || "No location"}</div>
                    </div>
                    {h.confidence_label && <Badge tone={confTone(h.confidence_label)}>{h.confidence_label}</Badge>}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="xl:col-span-7 space-y-5">
          {!report ? (
            <EmptyState
              title="Submit a Bug Report to Begin Diagnosis"
              description="Provide any combination of bug description, error message, exception type, or stack trace. Results are strictly grounded in retrieved repository code."
            />
          ) : (
            <div className="space-y-4">
              <LocationHero report={report} confTone={confTone} />

              {/* Pipeline Stages */}
              {report.stages && (
                <div className="panel-card rounded-xl p-4 flex flex-wrap items-center gap-2">
                  <span className="text-[11px] font-mono text-slate-400 uppercase mr-1">Pipeline:</span>
                  {report.stages.map((st, i) => (
                    <Badge key={i} tone="slate">{i + 1}. {st}</Badge>
                  ))}
                </div>
              )}

              {/* A & B: Bug Overview & Error Interpretation */}
              <div className="panel-card rounded-xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                  <h3 className="text-sm font-semibold text-slate-100">A. Bug Overview &amp; B. Error Interpretation</h3>
                </div>
                <div className="space-y-2 text-xs md:text-sm">
                  <div><span className="font-semibold text-slate-300">Summary: </span><span className="text-slate-200">{report.bug_summary}</span></div>
                  <div><span className="font-semibold text-slate-300">Error Interpretation: </span><span className="text-slate-300">{report.error_interpretation}</span></div>
                  {report.enriched_query && (
                    <details className="p-3 rounded-lg bg-[#090e1a] border border-slate-800">
                      <summary className="text-[11px] font-mono text-slate-400 cursor-pointer">Enriched retrieval query</summary>
                      <pre className="mt-2 text-[11px] font-mono text-indigo-300 whitespace-pre-wrap">{report.enriched_query}</pre>
                    </details>
                  )}
                </div>
              </div>

              {/* C. Probable Bug Location */}
              <div className="panel-card rounded-xl p-5 space-y-4">
                <h3 className="text-sm font-semibold text-slate-100">C. Candidate Locations Compared</h3>
                {report.locations && report.locations.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-medium text-slate-400">Raw signal values (0–1) for the top candidates</div>
                    <div className="space-y-2">
                      {report.locations.slice(0, 4).map((loc, idx) => (
                        <div key={idx} className="p-3 rounded-lg bg-slate-900/70 border border-slate-800 space-y-2 text-xs">
                          <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
                            <span className="text-slate-200 font-semibold">
                              #{idx + 1} {loc.file_path}:{loc.start_line}-{loc.end_line} ({loc.symbol_path})
                            </span>
                            <Badge tone={idx === 0 ? "indigo" : "slate"}>score {loc.score?.toFixed(3)}</Badge>
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {Object.entries(loc.signals || {}).map(([k, val]) => (
                              <span key={k} className="px-2 py-0.5 rounded bg-slate-950 border border-slate-800 font-mono text-[10px] text-slate-300">
                                {k}: {Number(val).toFixed(2)}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* D. Root Cause */}
              <div className="panel-card rounded-xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-100">D. Probable Root Cause</h3>
                  <Badge tone={report.root_cause_kind === "insufficient_evidence" ? "rose" : "amber"}>
                    {report.root_cause_kind || "inference"}
                  </Badge>
                </div>
                <p className="text-sm text-slate-200 leading-relaxed">{report.root_cause}</p>
                {report.reasoning && report.reasoning.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-xs font-semibold text-slate-400">Code-Supported Reasoning</div>
                    <ul className="list-disc ml-5 text-xs text-slate-300 space-y-1">
                      {report.reasoning.map((r, i) => <li key={i}>{r}</li>)}
                    </ul>
                  </div>
                )}
              </div>

              {/* E. Direct & Related Evidence */}
              <div className="panel-card rounded-xl p-5 space-y-4">
                <h3 className="text-sm font-semibold text-slate-100">E. Retrieved Code Evidence &amp; Citations</h3>
                <div className="space-y-2.5">
                  {(report.direct_evidence || []).map((ev, i) => (
                    <CodeEvidenceCard key={i} item={ev} defaultExpanded={i === 0} badgeText="Direct Evidence" />
                  ))}
                  {(report.related_evidence || []).map((ev, i) => (
                    <CodeEvidenceCard key={`rel-${i}`} item={ev} defaultExpanded={false} badgeText={`${ev.relation || "related"} (d=${ev.depth || 1})`} />
                  ))}
                </div>
              </div>

              {/* F & G: Suggested Fix & Tests */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="panel-card rounded-xl p-5 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-100">F. Suggested Fix</h3>
                    <Badge tone={report.suggested_fix_kind === "suggestion" ? "emerald" : "slate"}>
                      {report.suggested_fix_kind || "unavailable"}
                    </Badge>
                  </div>
                  <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-wrap">{report.suggested_fix}</p>
                </div>
                <div className="panel-card rounded-xl p-5 space-y-2.5">
                  <h3 className="text-sm font-semibold text-slate-100">G. Suggested Tests</h3>
                  <ul className="list-disc ml-5 text-xs text-slate-300 space-y-1.5">
                    {(report.suggested_tests || []).map((t, i) => <li key={i}>{t}</li>)}
                  </ul>
                </div>
              </div>

              {/* H & I: Related Functions & Related Files */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="panel-card rounded-xl p-5 space-y-2.5">
                  <h3 className="text-sm font-semibold text-slate-100">H. Related Functions</h3>
                  <div className="flex flex-wrap gap-1.5">
                    {(report.related_functions || []).length === 0 ? (
                      <span className="text-xs text-slate-500">None discovered within depth limit.</span>
                    ) : (
                      report.related_functions.map((fn) => <Badge key={fn} tone="indigo">{fn}</Badge>)
                    )}
                  </div>
                </div>
                <div className="panel-card rounded-xl p-5 space-y-2.5">
                  <h3 className="text-sm font-semibold text-slate-100">I. Related Files</h3>
                  <div className="flex flex-wrap gap-1.5">
                    {(report.related_files || []).length === 0 ? (
                      <span className="text-xs text-slate-500">No additional related files.</span>
                    ) : (
                      report.related_files.map((f) => <Badge key={f} tone="sky">{f}</Badge>)
                    )}
                  </div>
                </div>
              </div>

              {/* J & K: Alternative Hypotheses & Uncertainty */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="panel-card rounded-xl p-5 space-y-2.5">
                  <h3 className="text-sm font-semibold text-slate-100">J. Alternative Hypotheses</h3>
                  {(report.alternative_causes || []).length === 0 ? (
                    <div className="text-xs text-slate-500">No alternative locations ranked.</div>
                  ) : (
                    <div className="space-y-2">
                      {report.alternative_causes.map((alt, i) => (
                        <div key={i} className="p-2.5 rounded-lg bg-slate-900/70 border border-slate-800 text-xs space-y-1">
                          <div className="font-mono text-indigo-300">{alt.file_path || "—"} • {alt.symbol_path || "—"}</div>
                          <div className="text-slate-300">{alt.summary}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                <div className="panel-card rounded-xl p-5 space-y-2.5">
                  <h3 className="text-sm font-semibold text-slate-100">K. Uncertainty &amp; Assumptions</h3>
                  <p className="text-xs text-amber-300/90 leading-relaxed">{report.uncertainty}</p>
                  {report.inferences && report.inferences.length > 0 && (
                    <div className="pt-1">
                      <div className="text-[11px] font-semibold text-slate-400">AI / Ranking Inferences:</div>
                      <ul className="list-disc ml-4 text-[11px] text-slate-400 space-y-1 mt-1">
                        {report.inferences.map((inf, i) => <li key={i}>{inf}</li>)}
                      </ul>
                    </div>
                  )}
                  {report.assumptions && report.assumptions.length > 0 && (
                    <div className="pt-1">
                      <div className="text-[11px] font-semibold text-slate-400">Assumptions:</div>
                      <ul className="list-disc ml-4 text-[11px] text-slate-400 space-y-1 mt-1">
                        {report.assumptions.map((a, i) => <li key={i}>{a}</li>)}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    );
  }

  ns.viewsBug = { BugAnalysisView };
})(window.CodeLens);
