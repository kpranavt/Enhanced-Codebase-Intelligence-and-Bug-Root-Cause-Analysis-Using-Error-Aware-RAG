window.CodeLens = window.CodeLens || {};

(function (ns) {
  async function request(url, options = {}) {
    const res = await fetch(url, options);
    let data = null;
    const contentType = res.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      data = await res.json();
    } else {
      const text = await res.text();
      data = { detail: text || res.statusText };
    }
    if (!res.ok) {
      const msg = (data && (data.detail || data.message)) || `Request failed (${res.status})`;
      throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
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
