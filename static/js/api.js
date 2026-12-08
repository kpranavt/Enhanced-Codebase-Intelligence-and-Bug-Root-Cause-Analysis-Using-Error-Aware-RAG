window.CodeLens = window.CodeLens || {};

(function (ns) {
  const FRIENDLY = {
    413: "That is too large to send. Use a smaller file or shorter text.",
    429: "Too many requests in a short time. Wait a moment and try again.",
    502: "The server could not be reached. Check that it is running.",
    503: "The service is busy right now. Try again in a few seconds.",
  };

  function detailText(detail) {
    if (Array.isArray(detail)) {
      // FastAPI validation errors: turn them into one readable line.
      return detail
        .map((d) => {
          const field = (d.loc || []).filter((x) => x !== "body" && x !== "query").join(".");
          return field ? `${field}: ${d.msg}` : d.msg;
        })
        .join("; ");
    }
    return typeof detail === "string" ? detail : JSON.stringify(detail);
  }

  async function request(url, options = {}) {
    let res;
    try {
      res = await fetch(url, options);
    } catch {
      throw new Error("Cannot reach the server. Check that it is running and try again.");
    }
    let data = null;
    const contentType = res.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      data = await res.json();
    } else {
      const text = await res.text();
      data = { detail: text || res.statusText };
    }
    if (!res.ok) {
      if (FRIENDLY[res.status]) throw new Error(FRIENDLY[res.status]);
      const msg = data && (data.detail || data.message);
      throw new Error(msg ? detailText(msg) : `Something went wrong (error ${res.status}).`);
    }
    return data;
  }

  ns.api = {
    health: () => request("/api/health"),
    dashboard: () => request("/api/dashboard"),
    listRepos: () => request("/api/repositories"),
    addLocalRepo: (path, name) =>
      request("/api/repositories", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path, name: name || null }),
      }),
    cloneRepo: (url) =>
      request("/api/repositories/clone", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      }),
    uploadRepo: (file) => {
      const form = new FormData();
      form.append("file", file);
      return request("/api/repositories/upload", { method: "POST", body: form });
    },
    deleteRepo: (id) => request(`/api/repositories/${id}`, { method: "DELETE" }),
    startIndex: (id) => request(`/api/repositories/${id}/index`, { method: "POST" }),
    cancelIndex: (id) => request(`/api/repositories/${id}/index/cancel`, { method: "POST" }),
    indexStatus: (id) => request(`/api/repositories/${id}/index-status`),

    listFiles: (id, q = "") => request(`/api/repositories/${id}/files?q=${encodeURIComponent(q)}`),
    readFile: (id, path) => request(`/api/repositories/${id}/file?path=${encodeURIComponent(path)}`),
    listSymbols: (id, q = "") => request(`/api/repositories/${id}/symbols?q=${encodeURIComponent(q)}`),
    dependencies: (id, symbol = "") =>
      request(`/api/repositories/${id}/dependencies?symbol=${encodeURIComponent(symbol)}`),
    architecture: (id) => request(`/api/repositories/${id}/architecture`),

    chat: (payload) =>
      request("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    chatHistory: (repoId) =>
      request(`/api/chat/history${repoId ? `?repo_id=${encodeURIComponent(repoId)}` : ""}`),
    clearChatHistory: (repoId) =>
      request(`/api/chat/history${repoId ? `?repo_id=${encodeURIComponent(repoId)}` : ""}`, {
        method: "DELETE",
      }),

    parseError: (payload) =>
      request("/api/bugs/parse-error", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    analyzeBug: (payload) =>
      request("/api/bugs/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    bugHistory: (repoId) =>
      request(`/api/bugs/history${repoId ? `?repo_id=${encodeURIComponent(repoId)}` : ""}`),
    getBug: (id) => request(`/api/bugs/${id}`),
    resetDemo: () => request(`/api/demo/reset`, { method: "POST" }),
    bugSamples: (repoId) => request(`/api/bugs/samples?repo_id=${encodeURIComponent(repoId)}`),

    evalResults: () => request("/api/evaluation/results"),
    runEvaluation: (includeSemantic = false) =>
      request(`/api/evaluation/run?include_semantic=${includeSemantic ? "true" : "false"}`, {
        method: "POST",
      }),

    getSettings: () => request("/api/settings"),
    saveSettings: (patch) =>
      request("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      }),
  };

  ns.formatDate = function (iso) {
    if (!iso) return "Never";
    try {
      return new Date(iso).toLocaleString();
    } catch {
      return iso;
    }
  };
})(window.CodeLens);
