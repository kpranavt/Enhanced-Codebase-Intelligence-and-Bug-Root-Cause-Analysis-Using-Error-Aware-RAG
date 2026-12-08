window.CodeLens = window.CodeLens || {};

(function (ns) {
  const { useState, useEffect, useMemo } = React;
  const { Badge, EmptyState } = ns.ui;

  function CodeExplorerView({ activeRepo, onNavigate }) {
    const [fileQuery, setFileQuery] = useState("");
    const [symbolQuery, setSymbolQuery] = useState("");
    const [files, setFiles] = useState([]);
    const [symbols, setSymbols] = useState([]);
    const [selectedPath, setSelectedPath] = useState(null);
    const [fileData, setFileData] = useState(null);
    const [highlightRange, setHighlightRange] = useState(null);
    const [activeSymbol, setActiveSymbol] = useState(null);
    const [deps, setDeps] = useState(null);
    const viewerRef = React.useRef(null);
    const [error, setError] = useState(null);

    useEffect(() => {
      if (!activeRepo || activeRepo.status !== "ready") return;
      ns.api.listFiles(activeRepo.id, fileQuery).then((res) => {
        const list = res.files || [];
        setFiles(list);
        if (!selectedPath && list.length > 0) {
          setSelectedPath(list[0].path);
        }
      }).catch((e) => setError(e.message));
    }, [activeRepo && activeRepo.id, activeRepo && activeRepo.status, fileQuery]);

    useEffect(() => {
      if (!activeRepo || activeRepo.status !== "ready") return;
      ns.api.listSymbols(activeRepo.id, symbolQuery).then((res) => {
        setSymbols(res.symbols || []);
      }).catch(() => {});
    }, [activeRepo && activeRepo.id, activeRepo && activeRepo.status, symbolQuery]);

    useEffect(() => {
      if (!activeRepo || activeRepo.status !== "ready" || !selectedPath) return;
      setError(null);
      ns.api.readFile(activeRepo.id, selectedPath).then((res) => {
        setFileData(res);
      }).catch((e) => setError(e.message));
    }, [activeRepo && activeRepo.id, selectedPath]);

    // Bring the selected symbol into view once its file is loaded.
    useEffect(() => {
      if (!highlightRange || !fileData || fileData.path !== selectedPath || !viewerRef.current) return;
      const row = viewerRef.current.querySelector(`[data-line="${highlightRange[0]}"]`);
      if (row) {
        const box = viewerRef.current;
        box.scrollTo({ top: Math.max(0, row.offsetTop - 48), behavior: "smooth" });
      }
    }, [highlightRange, fileData, selectedPath]);

    if (!activeRepo || activeRepo.status !== "ready") {
      return (
        <EmptyState
          title="Select an Indexed Repository to Explore Code"
          description="Browse indexed files, AST symbols, source lines, and call-graph dependencies from a ready repository."
          action={
            <button onClick={() => onNavigate("repos")} className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white">
              Go to Repositories
            </button>
          }
        />
      );
    }

    const inspectSymbol = async (sym) => {
      setSelectedPath(sym.file_path || selectedPath);
      setHighlightRange([sym.start_line, sym.end_line]);
      setActiveSymbol(sym.symbol_path || sym.symbol_name);
      try {
        const d = await ns.api.dependencies(activeRepo.id, sym.symbol_name);
        setDeps(d.matches || []);
      } catch {
        setDeps([]);
      }
    };

    const lines = fileData ? (fileData.content || "").split("\n") : [];

    return (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Files & Symbols Browser */}
        <div className="lg:col-span-4 space-y-4">
          <div className="panel-card rounded-xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-100">Files ({files.length})</h2>
              <Badge tone="indigo">{activeRepo.name}</Badge>
            </div>
            <input
              type="text"
              value={fileQuery}
              onChange={(e) => setFileQuery(e.target.value)}
              placeholder="Search files..."
              className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-1.5 text-xs font-mono text-slate-100 focus:outline-none focus:border-indigo-500"
            />
            <div className="space-y-1 max-h-60 overflow-y-auto pr-1">
              {files.map((f) => (
                <button
                  key={f.path}
                  onClick={() => {
                    setSelectedPath(f.path);
                    setHighlightRange(null);
                    setActiveSymbol(null);
                    setDeps(null);
                  }}
                  className={`w-full text-left px-2.5 py-2 rounded-lg text-xs font-mono transition flex items-center justify-between gap-2 ${
                    selectedPath === f.path
                      ? "bg-indigo-600/20 text-indigo-200 border border-indigo-500/40"
                      : "text-slate-300 hover:bg-slate-800/70 border border-transparent"
                  }`}
                >
                  <span className="truncate">{f.path}</span>
                  <span className="text-[10px] text-slate-400 shrink-0">{f.functions}f/{f.classes}c</span>
                </button>
              ))}
            </div>
          </div>

          <div className="panel-card rounded-xl p-4 space-y-3">
            <h2 className="text-sm font-semibold text-slate-100">Symbols ({symbols.length})</h2>
            <input
              type="text"
              value={symbolQuery}
              onChange={(e) => setSymbolQuery(e.target.value)}
              placeholder="Search functions or classes..."
              className="w-full rounded-lg bg-[#090e1a] border border-slate-700 px-3 py-1.5 text-xs font-mono text-slate-100 focus:outline-none focus:border-indigo-500"
            />
            <div className="space-y-1 max-h-64 overflow-y-auto pr-1">
              {symbols.slice(0, 80).map((s, idx) => (
                <button
                  key={`${s.symbol_path}-${idx}`}
                  onClick={() => inspectSymbol(s)}
                  aria-pressed={activeSymbol === s.symbol_path}
                  className={`w-full text-left px-2.5 py-2 rounded-lg text-xs transition border ${
                    activeSymbol === s.symbol_path
                      ? "bg-indigo-600/20 border-indigo-500/40"
                      : "border-transparent hover:bg-slate-800/80 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-indigo-300 truncate">{s.symbol_path}</span>
                    <Badge tone={s.kind === "class" ? "purple" : "sky"}>{s.kind}</Badge>
                  </div>
                  <div className="text-[11px] font-mono text-slate-500 truncate mt-0.5">
                    {s.file_path}:{s.start_line}-{s.end_line}
                  </div>
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Source Viewer & Call Graph Inspector */}
        <div className="lg:col-span-8 space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
              {error}
            </div>
          )}

          {fileData ? (
            <div className="panel-card rounded-xl overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-800 bg-slate-900/70 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-mono text-xs">
                  <span className="text-slate-100 font-semibold">{fileData.path}</span>
                  <span className="text-slate-400">({fileData.line_count} lines)</span>
                  {fileData.stale && <Badge tone="amber">Modified since last index</Badge>}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(fileData.symbols || []).map((sym, i) => {
                    const isActive = highlightRange && highlightRange[0] === sym.start_line && highlightRange[1] === sym.end_line;
                    return (
                    <button
                      key={i}
                      onClick={() => inspectSymbol({ ...sym, file_path: sym.file_path || fileData.path })}
                      aria-pressed={!!isActive}
                      title={`Jump to lines ${sym.start_line}–${sym.end_line}`}
                      className={`symbol-chip px-2 py-0.5 rounded border text-[11px] font-mono transition ${
                        isActive
                          ? "symbol-chip-active bg-indigo-600 border-indigo-500 text-white"
                          : "bg-slate-800 hover:bg-slate-700 border-slate-700 text-indigo-300"
                      }`}
                    >
                      {sym.symbol_name} ({sym.start_line})
                    </button>
                    );
                  })}
                </div>
              </div>

              {highlightRange && (
                <div className="px-4 py-2 border-b border-slate-800 bg-indigo-500/10 flex items-center justify-between gap-2 text-xs">
                  <span className="text-indigo-200">
                    Showing <span className="font-mono font-semibold">{activeSymbol}</span> · lines {highlightRange[0]}–{highlightRange[1]}
                    {deps && deps.length > 0 && <span className="text-slate-400"> · call graph below</span>}
                  </span>
                  <button
                    onClick={() => { setHighlightRange(null); setActiveSymbol(null); setDeps(null); }}
                    className="px-2 py-0.5 rounded border border-slate-700 text-slate-300 hover:bg-slate-800"
                  >
                    Clear
                  </button>
                </div>
              )}
              <div ref={viewerRef} className="relative bg-[#070b14] max-h-[520px] overflow-auto font-mono text-xs">
                {lines.map((line, i) => {
                  const lineNum = i + 1;
                  const highlighted = highlightRange && lineNum >= highlightRange[0] && lineNum <= highlightRange[1];
                  return (
                    <div
                      key={lineNum}
                      data-line={lineNum}
                      className={`flex code-viewer-line px-3 py-0.5 ${highlighted ? "code-line-highlight" : "border-l-2 border-transparent"}`}
                    >
                      <span className="w-12 shrink-0 select-none text-slate-600 text-right pr-4">{lineNum}</span>
                      <pre className="m-0 whitespace-pre text-slate-200">{line || " "}</pre>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <EmptyState title="Select a File" description="Pick a file from the left panel to view its source code and AST symbols." />
          )}

          {deps && deps.length > 0 && (
            <div className="panel-card rounded-xl p-4 space-y-3">
              <h3 className="text-xs font-semibold text-slate-200 uppercase tracking-wider">Call Graph Relationships</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {deps.slice(0, 4).map((d, i) => (
                  <div key={i} className="p-3 rounded-lg bg-slate-900/70 border border-slate-800 text-xs space-y-2">
                    <div className="font-mono font-semibold text-indigo-300">{d.symbol_path}</div>
                    <div>
                      <span className="text-slate-400">Calls: </span>
                      <span className="font-mono text-slate-200">{(d.calls || []).join(", ") || "none"}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">Called by: </span>
                      <span className="font-mono text-slate-200">{(d.called_by || []).join(", ") || "none"}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    );
  }

  function ArchitectureView({ activeRepo, onNavigate }) {
    const [graph, setGraph] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [selectedId, setSelectedId] = useState(null);
    const [showContains, setShowContains] = useState(true);
    const [showCalls, setShowCalls] = useState(true);
    const [showDepends, setShowDepends] = useState(true);
    const [zoom, setZoom] = useState(1);
    const [pan, setPan] = useState({ x: 30, y: 30 });
    const [dragging, setDragging] = useState(false);
    const [dragStart, setDragStart] = useState({ x: 0, y: 0 });
    const [expanded, setExpanded] = useState(() => new Set());

    useEffect(() => {
      if (!activeRepo || activeRepo.status !== "ready") return;
      setExpanded(new Set());
      setLoading(true);
      setError(null);
      ns.api.architecture(activeRepo.id)
        .then((res) => {
          setGraph(res);
          setSelectedId(null);
        })
        .catch((e) => setError(e.message))
        .finally(() => setLoading(false));
    }, [activeRepo && activeRepo.id, activeRepo && activeRepo.status]);

    // Files are always shown; a file's classes and functions appear only when it is expanded.
    const view = useMemo(() => {
      const empty = { nodes: [], edges: [], positions: {}, childCount: {} };
      if (!graph || !graph.nodes || graph.nodes.length === 0) return empty;
      const fileNodes = graph.nodes.filter((n) => n.kind === "file");
      const fileIdByPath = {};
      fileNodes.forEach((f) => { fileIdByPath[f.file_path] = f.id; });
      const byFile = {};
      graph.nodes.forEach((n) => {
        if (n.kind === "file") return;
        (byFile[n.file_path] = byFile[n.file_path] || []).push(n);
      });
      const childCount = {};
      fileNodes.forEach((f) => { childCount[f.id] = (byFile[f.file_path] || []).length; });

      const visible = new Set(fileNodes.map((f) => f.id));
      fileNodes.forEach((f) => {
        if (expanded.has(f.id)) (byFile[f.file_path] || []).forEach((c) => visible.add(c.id));
      });
      const nodeById = {};
      graph.nodes.forEach((n) => { nodeById[n.id] = n; });
      const lift = (id) => {
        if (visible.has(id)) return id;
        const node = nodeById[id];
        return node ? fileIdByPath[node.file_path] : undefined;
      };
      const seen = new Set();
      const edges = [];
      (graph.edges || []).forEach((e) => {
        const from = lift(e.from);
        const to = lift(e.to);
        if (!from || !to || from === to) return;
        const lifted = from !== e.from || to !== e.to;
        if (lifted && e.kind === "contains") return;
        const kind = lifted && e.kind === "calls" ? "depends_on" : e.kind;
        const key = `${from}|${to}|${kind}`;
        if (seen.has(key)) return;
        seen.add(key);
        edges.push({ ...e, from, to, kind });
      });

      const positions = {};
      const cols = Math.max(1, Math.min(4, fileNodes.length));
      const colWidth = 290;
      let y = 40;
      for (let start = 0; start < fileNodes.length; start += cols) {
        const row = fileNodes.slice(start, start + cols);
        let rowHeight = 90;
        row.forEach((f, col) => {
          const baseX = 40 + col * colWidth;
          positions[f.id] = { x: baseX, y };
          if (expanded.has(f.id)) {
            const children = byFile[f.file_path] || [];
            children.forEach((child, i) => {
              positions[child.id] = { x: baseX + 12 + (i % 2) * 124, y: y + 56 + Math.floor(i / 2) * 44 };
            });
            rowHeight = Math.max(rowHeight, 90 + Math.ceil(children.length / 2) * 44);
          }
        });
        y += rowHeight;
      }
      const nodes = graph.nodes.filter((n) => visible.has(n.id));
      return { nodes, edges, positions, childCount };
    }, [graph, expanded]);

    const toggleFile = (id) => {
      setExpanded((prev) => {
        const next = new Set(prev);
        if (next.has(id)) next.delete(id); else next.add(id);
        return next;
      });
    };

    if (!activeRepo || activeRepo.status !== "ready") {
      return (
        <EmptyState
          title="Select an Indexed Repository to View Architecture"
          description="Visualize files, classes, functions, containment, and static call-graph relationships from a ready repository."
          action={
            <button onClick={() => onNavigate("repos")} className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white">
              Go to Repositories
            </button>
          }
        />
      );
    }

    if (loading) {
      return <div className="panel-card rounded-xl p-10 text-center text-xs font-mono text-indigo-300 animate-pulse">Building repository architecture graph...</div>;
    }
    if (error) {
      return <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">{error}</div>;
    }
    if (!graph || !graph.nodes || graph.nodes.length === 0) {
      return <EmptyState title="No Architecture Symbols Found" description="This repository index has no parsed AST symbols to render." />;
    }

    const layout = view;
    const visibleEdges = view.edges.filter((e) => {
      if (e.kind === "contains") return showContains;
      if (e.kind === "calls") return showCalls;
      if (e.kind === "depends_on") return showDepends;
      return true;
    });

    const connectedIds = new Set();
    if (selectedId) {
      connectedIds.add(selectedId);
      visibleEdges.forEach((e) => {
        if (e.from === selectedId) connectedIds.add(e.to);
        if (e.to === selectedId) connectedIds.add(e.from);
      });
    }

    const selectedNode = graph.nodes.find((n) => n.id === selectedId);
    const relatedEdges = selectedId ? visibleEdges.filter((e) => e.from === selectedId || e.to === selectedId) : [];

    const nodeColor = (kind) => {
      if (kind === "file") return "#38bdf8";
      if (kind === "class") return "#a855f7";
      return "#6366f1";
    };

    const edgeColor = (kind) => {
      if (kind === "calls") return "#f59e0b";
      if (kind === "depends_on") return "#10b981";
      return "#334155";
    };

    return (
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-9 panel-card rounded-xl overflow-hidden flex flex-col">
          <div className="px-4 py-3 border-b border-slate-800 bg-slate-900/80 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-slate-100">Architecture &amp; Call Graph</span>
              <Badge tone="slate">{graph.file_count || 0} files</Badge>
              <Badge tone="indigo">{graph.shown_symbols} symbols</Badge>
              {graph.truncated && <Badge tone="amber">Showing top {graph.shown_symbols} of {graph.symbol_count}</Badge>}
              <span className="text-slate-500">Click a file to show its classes and functions</span>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-1 text-slate-300 cursor-pointer">
                <input type="checkbox" checked={showContains} onChange={(e) => setShowContains(e.target.checked)} />
                Contains
              </label>
              <label className="flex items-center gap-1 text-amber-300 cursor-pointer">
                <input type="checkbox" checked={showCalls} onChange={(e) => setShowCalls(e.target.checked)} />
                Calls
              </label>
              <label className="flex items-center gap-1 text-emerald-300 cursor-pointer">
                <input type="checkbox" checked={showDepends} onChange={(e) => setShowDepends(e.target.checked)} />
                File Deps
              </label>
              <div className="flex items-center gap-1 font-mono">
                <button onClick={() => setZoom((z) => Math.max(0.4, z - 0.15))} className="px-2 py-0.5 bg-slate-800 rounded border border-slate-700">-</button>
                <span className="px-1.5 text-slate-300">{Math.round(zoom * 100)}%</span>
                <button onClick={() => setZoom((z) => Math.min(2.2, z + 0.15))} className="px-2 py-0.5 bg-slate-800 rounded border border-slate-700">+</button>
                <button onClick={() => { setZoom(1); setPan({ x: 30, y: 30 }); }} className="px-2 py-0.5 bg-slate-800 rounded border border-slate-700">Reset</button>
                <button onClick={() => setExpanded(new Set(graph.nodes.filter((n) => n.kind === "file").map((n) => n.id)))} className="px-2 py-0.5 bg-slate-800 rounded border border-slate-700">Expand all</button>
                <button onClick={() => setExpanded(new Set())} className="px-2 py-0.5 bg-slate-800 rounded border border-slate-700">Collapse</button>
              </div>
            </div>
          </div>

          <div
            className="relative bg-[#070b14] h-[560px] overflow-hidden cursor-grab active:cursor-grabbing select-none"
            onWheel={(e) => {
              e.preventDefault();
              setZoom((z) => Math.max(0.4, Math.min(2.2, z - e.deltaY * 0.001)));
            }}
            onMouseDown={(e) => {
              setDragging(true);
              setDragStart({ x: e.clientX - pan.x, y: e.clientY - pan.y });
            }}
            onMouseMove={(e) => {
              if (!dragging) return;
              setPan({ x: e.clientX - dragStart.x, y: e.clientY - dragStart.y });
            }}
            onMouseUp={() => setDragging(false)}
            onMouseLeave={() => setDragging(false)}
          >
            <svg width="100%" height="100%">
              <defs>
                <marker id="arrow-calls" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#f59e0b" />
                </marker>
                <marker id="arrow-deps" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#10b981" />
                </marker>
              </defs>
              <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
                {visibleEdges.map((edge, idx) => {
                  const p1 = layout.positions[edge.from];
                  const p2 = layout.positions[edge.to];
                  if (!p1 || !p2) return null;
                  const active = !selectedId || (edge.from === selectedId || edge.to === selectedId);
                  return (
                    <line
                      key={idx}
                      x1={p1.x + 58}
                      y1={p1.y + 16}
                      x2={p2.x + 58}
                      y2={p2.y + 16}
                      stroke={edgeColor(edge.kind)}
                      strokeWidth={edge.kind === "contains" ? 1 : 1.75}
                      strokeDasharray={edge.kind === "depends_on" ? "5,4" : undefined}
                      opacity={active ? 0.85 : 0.16}
                      markerEnd={edge.kind === "calls" ? "url(#arrow-calls)" : edge.kind === "depends_on" ? "url(#arrow-deps)" : undefined}
                    />
                  );
                })}
                {view.nodes.map((node) => {
                  const pos = layout.positions[node.id];
                  if (!pos) return null;
                  const isSelected = node.id === selectedId;
                  const isConnected = connectedIds.has(node.id);
                  const faded = selectedId && !isConnected;
                  const isFile = node.kind === "file";
                  const maxChars = isFile ? 26 : 15;
                  const base = node.label.length > maxChars ? node.label.slice(0, maxChars - 1) + "…" : node.label;
                  const count = layout.childCount[node.id] || 0;
                  const label = isFile && count ? `${expanded.has(node.id) ? "▾" : "▸"} ${base}` : base;
                  return (
                    <g
                      key={node.id}
                      transform={`translate(${pos.x}, ${pos.y})`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedId(node.id);
                        if (node.kind === "file") toggleFile(node.id);
                      }}
                      className="cursor-pointer"
                      opacity={faded ? 0.25 : 1}
                    >
                      <rect
                        width={isFile ? 240 : 116}
                        height={32}
                        rx="7"
                        fill={isSelected ? "#1e293b" : "#0f172a"}
                        stroke={isSelected ? "#f8fafc" : nodeColor(node.kind)}
                        strokeWidth={isSelected ? 2 : 1.25}
                      />
                      <text
                        x={10}
                        y={20}
                        fill="#f1f5f9"
                        fontSize="11"
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {label}
                      </text>
                      {isFile && count > 0 && (
                        <text x={230} y={20} fill="#94a3b8" fontSize="10" textAnchor="end" fontFamily="JetBrains Mono, monospace">{count}</text>
                      )}
                    </g>
                  );
                })}
              </g>
            </svg>
          </div>
        </div>

        <div className="xl:col-span-3 panel-card rounded-xl p-4 space-y-4">
          <h3 className="text-sm font-semibold text-slate-100">Node Inspector</h3>
          {selectedNode ? (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap gap-2">
                <Badge tone={selectedNode.kind === "file" ? "sky" : selectedNode.kind === "class" ? "purple" : "indigo"}>
                  {selectedNode.kind}
                </Badge>
              </div>
              <div>
                <div className="text-slate-400">Label</div>
                <div className="font-mono font-semibold text-slate-100 break-all">{selectedNode.label}</div>
              </div>
              <div>
                <div className="text-slate-400">File</div>
                <div className="font-mono text-slate-300 break-all">{selectedNode.file_path}</div>
              </div>
              {selectedNode.symbol_path && (
                <div>
                  <div className="text-slate-400">Symbol Path</div>
                  <div className="font-mono text-indigo-300 break-all">{selectedNode.symbol_path}</div>
                </div>
              )}
              {selectedNode.start_line && (
                <div>
                  <div className="text-slate-400">Lines</div>
                  <div className="font-mono text-slate-300">{selectedNode.start_line}–{selectedNode.end_line}</div>
                </div>
              )}
              <div className="pt-2 border-t border-slate-800 space-y-1.5">
                <div className="text-slate-400 font-semibold">Connected Edges ({relatedEdges.length})</div>
                <div className="space-y-1 max-h-60 overflow-y-auto">
                  {relatedEdges.map((e, i) => (
                    <div key={i} className="p-2 rounded bg-slate-900/70 border border-slate-800 font-mono text-[10px] text-slate-300">
                      <span className="text-amber-300">{e.kind}</span>: {e.from.replace(/^(file:|sym:)/, "")} → {e.to.replace(/^(file:|sym:)/, "")}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="text-xs text-slate-400">Click any node in the graph to inspect its relationships.</div>
          )}
        </div>
      </div>
    );
  }

  ns.viewsExplore = { CodeExplorerView, ArchitectureView };
})(window.CodeLens);
