# CodeLens RAG: End-to-End Workflow

This document maps the application's main runtime flows: startup, repository
ingestion and indexing, code Q&A, bug diagnosis, exploration, evaluation, and
configuration.

## System overview

```mermaid
flowchart TD
    Browser["Browser UI<br/>static/index.html + static/js"]
    API["FastAPI application<br/>src/api.py"]
    Routes["Feature API routers<br/>src/server/routes.py"]
    Registry["Repository registry<br/>job and repository state"]
    History["Chat and bug history"]
    Activity["Recent activity"]
    Settings["Runtime settings"]

    Browser -->|"HTTP / JSON"| API
    API -->|"serves UI"| Browser
    API --> Routes
    API -->|"startup: recover interrupted jobs"| Registry
    Routes --> Registry
    Routes --> History
    Routes --> Activity
    Routes --> Settings

    Routes --> Indexing["Indexing service"]
    Indexing --> Pipeline["Index pipeline"]
    Pipeline --> Ingest["Source-file discovery"]
    Ingest --> Parse["Tree-sitter structural parsing<br/>AST chunks"]
    Parse --> Graph["Static call-graph construction"]
    Graph --> Embeddings["Embedding backend<br/>when available"]
    Embeddings --> Vector["ChromaDB vector index<br/>when available"]
    Graph --> Cache["Persisted chunks.pkl<br/>BM25, symbols, and evidence"]

    Cache --> Retrieval["Retrieval runtime"]
    Vector --> Retrieval
    Retrieval --> Chat["Codebase Q&A"]
    Retrieval --> Diagnosis["Bug analysis"]
    Cache --> Explorer["Explorer and architecture APIs"]
    Evaluation["Evaluation runner"] --> Cache

    Chat --> Browser
    Diagnosis --> Browser
    Explorer --> Browser
    Evaluation --> Browser
    Settings --> Browser
```

## 1. Application startup and UI

1. Run `python -m uvicorn src.api:app --reload --port 8000`.
2. FastAPI initializes its routers and recovers repository jobs that were
   interrupted by a previous shutdown.
3. `GET /` serves `static/index.html`; `/static` serves the stylesheets and
   JavaScript that implement the dashboard and feature views.
4. The browser calls the `/api/...` endpoints for data and actions. The health
   check is `GET /api/health`; API documentation is available at `/docs`.

## 2. Add and index a repository

```mermaid
flowchart TD
    Start["User adds a repository"] --> Source{"Source type"}
    Source -->|"Local directory"| Validate["Validate allowed directory"]
    Source -->|"GitHub URL"| Clone["Clone repository"]
    Source -->|"ZIP upload"| Extract["Extract ZIP safely"]
    Validate --> Register["Create or find repository record"]
    Clone --> Register
    Extract --> Register
    Register --> Request["POST /api/repositories/{id}/index"]
    Request --> Job["Start background indexing job"]
    Job --> Discover["Discover supported source files"]
    Discover --> Read["Read each source file"]
    Read --> Chunk["Parse into structural code chunks"]
    Chunk --> CallGraph["Build static call relationships"]
    CallGraph --> Embed["Create embeddings and vector index<br/>if backend is available"]
    Embed --> Save["Save chunk cache to persist directory"]
    Save --> Stats["Summarize files, functions, classes, and chunks"]
    Stats --> Ready["Mark repository ready"]
    Job --> Progress["Update stage and progress"]
    Progress --> Poll["UI polls index-status"]
    Poll --> Progress
    Job --> Cancel{"Cancelled?"}
    Cancel -->|"Yes"| Cancelled["Mark job and repository cancelled"]
    Cancel -->|"No"| Ready
    Job --> Failure["On error: log and mark failed"]
```

The source can be a local directory, a cloned public GitHub repository, or an
uploaded ZIP. The indexer discovers supported files, reads them, creates
Tree-sitter-based structural chunks, builds a static call graph, and attempts
to create embeddings and update the ChromaDB vector store. It always saves the
chunk cache used by the keyword/symbol-based features. If vector indexing is
unavailable, the application can still use that cache for non-semantic
retrieval. The indexing service reports progress and supports cancellation.

## 3. Codebase Q&A

```mermaid
flowchart LR
    Question["Question + selected repository"] --> Check["Validate repository is indexed"]
    Check --> Load["Load cached code chunks"]
    Load --> Open["Try to open semantic/vector retriever"]
    Open --> Available{"Semantic retrieval available?"}
    Available -->|"Yes"| Hybrid["Hybrid retrieval<br/>semantic + keyword/symbol signals"]
    Available -->|"No"| BM25["BM25 keyword/symbol search"]
    Hybrid --> Evidence["Ranked code evidence"]
    BM25 --> Evidence
    Evidence --> XAI{"Gemini key configured?"}
    XAI -->|"Yes"| Synthesize["Generate AI explanation from retrieved evidence"]
    XAI -->|"No / failure"| EvidenceOnly["Return evidence snippets"]
    Synthesize --> Persist["Save chat history and activity"]
    EvidenceOnly --> Persist
    Persist --> Response["Return answer, strategy, notes, and chunks"]
```

The chat endpoint is `POST /api/chat`. Retrieval settings such as `top_k` come
from runtime settings. When `GOOGLE_API_KEY` is set in `.env`, Gemini writes an
explanation grounded in the retrieved code; otherwise, or if that call fails, the
response contains the retrieved code snippets. The result is stored in
chat history.

## 4. Bug root-cause analysis

```mermaid
flowchart TD
    Input["Bug report<br/>description, error, stack trace, behavior"] --> Parse["Parse exception, stack frames,<br/>files, functions, classes, keywords"]
    Parse --> Enrich["Build bounded enriched retrieval query"]
    Enrich --> Candidate["Collect candidate chunks"]
    Candidate --> Semantic["Hybrid semantic/keyword retrieval<br/>when available"]
    Candidate --> Exact["Exact symbol and mentioned-file matches"]
    Semantic --> Merge["Merge duplicate candidates"]
    Exact --> Merge
    Merge --> Rank["Score candidates across 7 signals"]
    Rank --> Signals["Semantic, keyword, stack trace,<br/>symbol, file, dependency, structural"]
    Signals --> Direct["Select direct evidence"]
    Direct --> Expand["Expand callers/callees and related context<br/>within configured limits"]
    Expand --> Budget["Apply evidence chunk/token budgets"]
    Budget --> Citations["Build citations and structured report"]
    Citations --> XAI{"Gemini key configured?"}
    XAI -->|"Yes"| Narrative["Add AI explanation grounded in retrieved evidence"]
    XAI -->|"No / failure"| Report["Keep evidence-based report"]
    Narrative --> Save["Save bug history and activity"]
    Report --> Save
    Save --> Result["Return report, evidence, scores, and stages"]
```

`POST /api/bugs/parse-error` previews parsing. `POST /api/bugs/analyze` runs
the diagnosis pipeline. Candidate locations are ranked with explainable
signals; dependency expansion supplies context but does not replace the
primary ranking. The report includes direct and related evidence, citations,
uncertainty/assumptions, and processing stages. The AI explanation is optional; the
application keeps the evidence-based report if it is unavailable or fails.

## 5. Explorer, architecture, evaluation, and settings

- **Explorer and architecture:** `/api/repositories/{id}/files`,
  `/file`, `/symbols`, `/dependencies`, `/architecture`, and `/call-graph`
  read the saved chunk cache and expose indexed file/symbol information and
  the call graph. File reads are restricted to repository paths.
- **Evaluation:** `POST /api/evaluation/run` runs the configured benchmark
  against the sample repository; `/results` and `/comparison` return saved
  results.
- **Settings:** `GET /api/settings` returns public configuration;
  `PUT /api/settings` updates supported runtime options such as retrieval
  limits, ranking weights, and the local embedding model. The Gemini model
  is configured on the server in `.env`.
- **Dashboard:** `GET /api/dashboard` aggregates repository counts and recent
  activity.

## Main implementation locations

- Web server and UI serving: `src/api.py`
- Feature routes: `src/server/routes.py`
- Repository indexing orchestration: `src/services/indexing.py`
- Parsing, graph, embeddings, and cache pipeline: `src/indexing/pipeline.py`
- Chat retrieval and answer synthesis: `src/services/qa.py`
- Bug analysis orchestration: `src/diagnosis/analyzer.py`
- Retrieval backend selection: `src/services/retrieval_runtime.py`
