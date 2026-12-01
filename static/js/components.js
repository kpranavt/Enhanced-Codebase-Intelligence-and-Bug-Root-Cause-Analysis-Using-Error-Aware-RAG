window.CodeLens = window.CodeLens || {};

(function (ns) {
  const { useState, useEffect, useRef } = React;

  function Badge({ children, tone = "slate", className = "" }) {
    const tones = {
      slate: "bg-slate-800/90 text-slate-300 border-slate-700",
      indigo: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
      purple: "bg-purple-500/15 text-purple-300 border-purple-500/30",
      emerald: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
      amber: "bg-amber-500/15 text-amber-300 border-amber-500/30",
      rose: "bg-rose-500/15 text-rose-300 border-rose-500/30",
      sky: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    };
    return (
      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-[11px] font-medium ${tones[tone] || tones.slate} ${className}`}>
        {children}
      </span>
    );
  }

  function StatusBadge({ status }) {
    const map = {
      ready: { tone: "emerald", label: "Ready" },
      completed: { tone: "emerald", label: "Completed" },
      indexing: { tone: "amber", label: "Indexing..." },
      running: { tone: "amber", label: "Running..." },
      idle: { tone: "slate", label: "Not Indexed" },
      cancelled: { tone: "amber", label: "Cancelled" },
      failed: { tone: "rose", label: "Failed" },
    };
    const cfg = map[(status || "").toLowerCase()] || { tone: "slate", label: status || "Unknown" };
    return <Badge tone={cfg.tone}>{cfg.label}</Badge>;
  }

  function EmptyState({ title, description, action }) {
    return (
      <div className="panel-card rounded-xl p-10 text-center flex flex-col items-center justify-center gap-3 border-dashed border-slate-700/80">
        <div className="w-12 h-12 rounded-xl bg-indigo-500/10 border border-indigo-500/30 flex items-center justify-center text-indigo-400">
          <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.6">
            <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 9.776c.112-.017.227-.026.344-.026h15.812c.117 0 .232.009.344.026m-16.5 0a2.25 2.25 0 0 0-1.883 2.542l.857 6a2.25 2.25 0 0 0 2.227 1.932H19.05a2.25 2.25 0 0 0 2.227-1.932l.857-6a2.25 2.25 0 0 0-1.883-2.542m-16.5 0V6A2.25 2.25 0 0 1 6 3.75h3.879a1.5 1.5 0 0 1 1.06.44l2.122 2.12a1.5 1.5 0 0 0 1.06.44H18A2.25 2.25 0 0 1 20.25 9v.776" />
          </svg>
        </div>
        <h3 className="text-base font-semibold text-slate-100">{title}</h3>
        <p className="text-sm text-slate-400 max-w-md">{description}</p>
        {action && <div className="mt-2">{action}</div>}
      </div>
    );
  }

  function CodeEvidenceCard({ item, defaultExpanded = false, badgeText = null }) {
    const [expanded, setExpanded] = useState(defaultExpanded);
    const [copied, setCopied] = useState(false);
    const codeRef = useRef(null);

    const meta = item.metadata || item;
    const filePath = meta.file_path || item.file_path || "unknown";
    const startLine = meta.start_line ?? item.start_line ?? 1;
    const endLine = meta.end_line ?? item.end_line ?? startLine;
    const symbolPath = meta.symbol_path || item.symbol_path || meta.symbol_name || item.symbol_name || "";
    const language = meta.language || "python";
    const code = item.code ?? item.snippet ?? "";
    const score = item.score;
    const reasons = item.reasons || [];

    useEffect(() => {
      if (expanded && codeRef.current && window.hljs) {
        codeRef.current.removeAttribute("data-highlighted");
        window.hljs.highlightElement(codeRef.current);
      }
    }, [expanded, code]);

    const handleCopy = (e) => {
      e.stopPropagation();
      navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    };

    return (
      <div className="rounded-lg border border-slate-800 bg-[#090e1a] overflow-hidden">
        <div
          onClick={() => setExpanded(!expanded)}
          className="px-3.5 py-2.5 bg-slate-900/90 hover:bg-slate-800/80 cursor-pointer flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 transition"
        >
          <div className="flex items-center gap-2 min-w-0 font-mono text-xs">
            <span className="text-indigo-400 select-none">{expanded ? "▾" : "▸"}</span>
            <span className="text-slate-100 font-semibold truncate">{filePath}:{startLine}-{endLine}</span>
            {symbolPath && <Badge tone="indigo">{symbolPath}</Badge>}
            {badgeText && <Badge tone="purple">{badgeText}</Badge>}
          </div>
          <div className="flex items-center gap-2">
            {typeof score === "number" && (
              <span className="text-[11px] font-mono text-slate-400">score {score.toFixed(3)}</span>
            )}
            <button
              type="button"
              onClick={handleCopy}
              className="px-2 py-0.5 rounded text-[11px] font-mono bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition"
            >
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
        </div>
        {reasons.length > 0 && (
          <div className="px-3.5 py-1.5 bg-slate-900/40 border-b border-slate-800/60 flex flex-wrap gap-1.5">
            {reasons.map((r, i) => (
              <span key={i} className="text-[11px] text-slate-400">• {r}</span>
            ))}
          </div>
        )}
        {expanded && (
          <div className="p-3 overflow-x-auto text-xs font-mono">
            <pre className="m-0"><code ref={codeRef} className={`language-${language}`}>{code}</code></pre>
          </div>
        )}
      </div>
    );
  }

  function MarkdownBlock({ content }) {
    const containerRef = useRef(null);
    const html = window.marked ? window.marked.parse(content || "") : (content || "");

    useEffect(() => {
      if (!containerRef.current) return;
      if (window.hljs) {
        containerRef.current.querySelectorAll("pre code").forEach((block) => {
          block.removeAttribute("data-highlighted");
          window.hljs.highlightElement(block);
        });
      }
      containerRef.current.querySelectorAll("pre").forEach((pre) => {
        if (pre.querySelector(".copy-code-btn")) return;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "copy-code-btn absolute top-2 right-2 px-2 py-0.5 rounded text-[10px] font-mono bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700";
        btn.textContent = "Copy";
        btn.onclick = () => {
          const code = pre.querySelector("code");
          navigator.clipboard.writeText(code ? code.textContent : pre.textContent);
          btn.textContent = "Copied";
          setTimeout(() => { btn.textContent = "Copy"; }, 1600);
        };
        pre.appendChild(btn);
      });
    }, [html]);

    return (
      <div
        ref={containerRef}
        className="prose-dark text-sm"
        dangerouslySetInnerHTML={{ __html: html }}
      />
    );
  }

  ns.ui = { Badge, StatusBadge, EmptyState, CodeEvidenceCard, MarkdownBlock };
})(window.CodeLens);
