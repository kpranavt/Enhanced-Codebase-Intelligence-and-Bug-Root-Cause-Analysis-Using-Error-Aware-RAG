# Enhanced Codebase Intelligence and Bug Root-Cause Analysis Using Structure-Aware Retrieval-Augmented Generation (RAG)

An academic & developer intelligence platform that combines **structure-aware Tree-sitter AST codebase RAG** with an **Error-Aware Bug Root-Cause Analysis pipeline** to help developers understand unfamiliar repositories and localize software bugs with verifiable code citations.

---

## Problem Statement

Understanding large or unfamiliar codebases and diagnosing production bugs from error messages or stack traces is time-consuming. Naive text-based RAG systems split source files by fixed character windows, severing function bodies from signatures, losing class/module context, and under-weighting stack-trace and call-graph signals during bug localization.

## Motivation

Developers debugging failures typically inspect three signals together: (1) stack-trace frames and error messages, (2) exact symbol/file references, and (3) surrounding callers, callees, and class initializers. Bringing these structural and error-aware signals into a unified RAG pipeline improves localization accuracy and keeps explanations grounded in real repository code.

## Objectives

1. Preserve and expose a complete structure-aware codebase RAG system (Tree-sitter AST chunking, ChromaDB embeddings, BM25 symbol search, query classification, static call graph, and grounded Q&A).
2. Introduce an **Error-Aware Bug Root-Cause Analysis Pipeline** that parses bug reports/stack traces, enriches retrieval queries, ranks candidate locations with explainable multi-signal scoring, expands bounded dependency context, and generates structured citation-backed root-cause reports.
3. Provide a full-stack web application (FastAPI backend + dark developer UI) with Repository Management, Codebase Chat, Bug Analysis Workspace, Code Explorer, Interactive Architecture Graph, Evaluation Dashboard, and Settings.

---

## Existing System vs. Proposed Innovation

### Existing Codebase RAG System (Preserved)
The base repository already provides:
- Repository ingestion (`src/ingestion/repo_loader.py`)
- Tree-sitter AST-based structural chunking (`src/parsing/chunker.py`, `src/parsing/language_registry.py`) for Python, JavaScript, TypeScript, Go, and Java
- Static call-graph generation (`src/parsing/call_graph.py`)
- Local `sentence-transformers` embeddings (`src/indexing/embeddings.py`) + ChromaDB vector storage (`src/indexing/vector_store.py`)
- BM25 keyword/symbol index (`src/retrieval/symbol_index.py`)
- Query classification (`src/retrieval/query_classifier.py`) & hybrid retrieval (`src/retrieval/retriever.py`)
- Grounded codebase Q&A synthesis (`src/synthesis/llm.py`)

### Limitations of the Existing System
- Only exposed a minimal legacy API (`POST /api/index`, `POST /api/ask`) and single-page Q&A UI; extended service routers in `src/server/routes.py` were not wired into `src/api.py`.
- No error-aware bug report parsing, stack-frame line matching, or explainable multi-signal bug location ranking.
- No Code Explorer, Interactive Architecture Graph, Evaluation UI, or Settings UI.
- Initially lacked an integrated Gemini provider and relied on `tree-sitter-languages` (which lacked Python 3.14 wheels).

### Proposed System & Innovation
Our proposed innovation is the **Error-Aware Bug Root-Cause Analysis Pipeline** integrated across backend, evaluation, and UI:
1. **Bug Report Analyzer (`src/diagnosis/error_parser.py`)**: Extracts exception types, error messages, multi-language stack frames (Python, JS/TS, Java, Go), project files (filtering `site-packages`/`node_modules` noise), functions, multi-hump/backticked classes, modules, and error keywords, with safe truncation for oversized stack traces.
2. **Error-Aware Query Enrichment (`src/diagnosis/query_enrichment.py`)**: Builds a bounded (`<= 1200` chars) retrieval query from error metadata, descriptions, expected/actual behavior, symbols, and relative file tails—without dumping raw tracebacks.
3. **Explainable Bug Location Ranking (`src/diagnosis/ranker.py`)**: Scores candidate code chunks across 7 normalized, configurable signals (`semantic`, `keyword`, `stack_trace` including line-range hit detection, `symbol_match`, `file_relevance`, `dependency`, `structural`) with human-readable reasons.
4. **Controlled Dependency & Class Context Expansion (`src/diagnosis/expansion.py`)**: Expands callers, callees, and parent-class / `__init__` context up to configured `expansion_depth`, `max_related_functions`, and token/chunk budgets without duplicates.
5. **Structured Root-Cause Report & Hallucination Guard (`src/diagnosis/report.py`, `src/diagnosis/report_llm.py`)**: Separates direct code evidence and verified citations from ranking/AI inferences and explicit uncertainty/assumptions; strips any LLM-suggested alternative files not present in retrieved evidence.

---

## Architecture

```mermaid
flowchart TD
    Repo[Local / GitHub / ZIP Repo] --> Ingest[Ingestion & Validation]
    Ingest --> AST[Tree-sitter AST Chunker]
    AST --> CG[Static Call-Graph Builder]
    CG --> Emb[Embeddings + ChromaDB]
    CG --> BM25[BM25 Symbol Index]

    Query[Developer Chat Query] --> QC[Query Classifier]
    QC --> HR[Hybrid Retriever]
    Emb --> HR
    BM25 --> HR
    HR --> LLM[Grounded Gemini Synthesis]

    Bug[Bug Report & Stack Trace] --> Parser[Error & Stack Parser]
    Parser --> Enrich[Error-Aware Query Enrichment]
    Enrich --> HR
    HR --> Ranker[7-Signal Explainable Ranker]
    Ranker --> Expand[Bounded Call-Graph & Parent Expansion]
    Expand --> Report[Structured Root-Cause Report + Citations]
```

---

## Features

- **Dashboard**: Real repository totals (indexed files, functions, classes, chunks), recent activity log, and quick navigation.
- **Repository Management**: Add local directories, clone public HTTPS GitHub URLs, upload `.zip` archives (with zip-slip & size protection), monitor live indexing stages, cancel indexing, re-index, or delete indexes.
- **Codebase Chat**: Multi-turn persisted Q&A per repository, retrieval-strategy badges (`symbol`, `module`, `dependency`, `conceptual`, `keyword`), AI explanations grounded in retrieved code, syntax-highlighted markdown, and expandable code citations.
- **Bug Analysis Workspace**: Structured bug intake form, live error signal preview (`/api/bugs/parse-error`), pipeline stage tracking, explainable ranking signal breakdown, direct/related code evidence cards, suggested fix & tests, uncertainty separation, and bug history.
- **Code Explorer**: Searchable file tree and AST symbol browser, line-numbered source viewer, stale-index indicator, and call-graph dependency inspector.
- **Project Architecture View**: Interactive SVG graph (zoom, pan, node selection, connected-edge highlighting, edge filters for `contains`, `calls`, and cross-file `depends_on`).
- **Evaluation Dashboard**: On-demand experimental comparison between Baseline BM25 and the Proposed Enhanced System over `evaluation/cases.json` on `examples/sample_repo`.
- **Settings**: Configure the embedding model, `top_k`, dependency depth, context budgets, and ranking weights. The Gemini explanation model is fixed on the server through `.env`.

---

## Technologies Used

- **Backend**: Python 3.10–3.14, FastAPI, Uvicorn, Pydantic
- **Parsing & Static Analysis**: Tree-sitter (`tree-sitter`, `tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-typescript`, `tree-sitter-go`, `tree-sitter-java`)
- **Retrieval & Storage**: ChromaDB, `rank-bm25`, `sentence-transformers` (optional local embeddings), JSON persistence (`data/`)
- **Generative AI**: Google Gemini for code-grounded Q&A and bug-report narrative synthesis
- **Frontend**: React 18, Tailwind CSS, Highlight.js, Marked.js (served statically via FastAPI)
- **Testing**: `pytest`, `httpx` / FastAPI `TestClient`

---

## Installation & Environment Setup

```bash
python -m pip install -r requirements.txt
cp .env.example .env
```

Put your Gemini API key in `GOOGLE_API_KEY` in the project-root `.env` file. Copy `.env.example` if `.env` does not exist. The key stays on the server and is not returned to the browser. Without a key, retrieval, ranking, and citation-backed evidence still work without generated prose.

### AI/ML Contribution

- **Neural semantic retrieval**: a pretrained `all-MiniLM-L6-v2` sentence-transformer encodes code chunks and questions as vectors; ChromaDB retrieves semantically similar code. This is a pretrained model used for inference, not a model trained from scratch in this project.
- **Hybrid information retrieval**: BM25 keyword/symbol search complements vector similarity, helping find exact identifiers that embeddings can miss.
- **Explainable bug localization**: a configurable weighted ranker combines semantic, keyword, stack-frame/line, symbol, file, dependency, and structural signals. This is an explainable scoring method, not a supervised classifier trained on labeled bug data.
- **Program structure**: Tree-sitter parses source into functions/classes and a static call-graph pass links likely callers and callees. These are program-analysis methods, not learned models.
- **Generative AI**: Gemini receives retrieved code evidence and writes a grounded explanation or suggested fix. It does not choose the ranked location, and citations remain tied to repository chunks.

---

## Running the Application

### 1. Start the Backend & Frontend Server
The FastAPI server serves both the REST API and the web frontend (`static/index.html`):

```bash
python -m uvicorn src.api:app --reload --port 8000
```

**Working prototype (local):** [http://localhost:8000](http://localhost:8000). This address is available only on the machine running the server; it is not a public deployment.

### 2. CLI Usage (Optional)

```bash
# Index a repository
python -m src.cli index --repo-path ./examples/sample_repo --persist-dir ./chroma_db

# Ask a question
python -m src.cli ask "what calls validate_session_token" --persist-dir ./chroma_db --no-explain

# Diagnose a bug
python -m src.cli diagnose --persist-dir ./chroma_db --title "Null store" --error-message "'NoneType' object has no attribute 'get'" --no-explain --no-semantic
```

---

## Using the Web Application

1. **Index a Repository**: Open **Repositories**, choose **Local Directory** (e.g., `./examples/sample_repo`), **GitHub URL**, or **Upload ZIP**, and click **Add & Index Repository**. Wait for status to become `Ready`.
2. **Codebase Chat**: Open **Codebase Chat**, verify the active repository in the left sidebar, and ask architecture, symbol, or call-graph questions (`Enter` to send, `Shift+Enter` for newline).
3. **Bug Analysis**: Open **Bug Analysis**, fill in any combination of description, exception type, error message, and stack trace (or click **Fill Sample Input**), optionally preview parsed signals via **Parse Error**, and click **ANALYZE BUG**.

---

## API Documentation

Interactive OpenAPI docs are available at **`http://localhost:8000/docs`** when running the server.

| Group | Endpoints |
|---|---|
| Health & Dashboard | `GET /api/health`, `GET /api/dashboard` |
| Repositories | `GET /api/repositories`, `POST /api/repositories`, `POST /api/repositories/clone`, `POST /api/repositories/upload`, `GET /api/repositories/{id}`, `DELETE /api/repositories/{id}`, `POST /api/repositories/{id}/index`, `POST /api/repositories/{id}/index/cancel`, `GET /api/repositories/{id}/index-status` |
| Explorer & Architecture | `GET /api/repositories/{id}/files`, `GET /api/repositories/{id}/file`, `GET /api/repositories/{id}/symbols`, `GET /api/repositories/{id}/dependencies`, `GET /api/repositories/{id}/architecture`, `GET /api/repositories/{id}/call-graph` |
| Chat | `POST /api/chat`, `GET /api/chat/history`, `DELETE /api/chat/history` |
| Bug Diagnosis | `POST /api/bugs/parse-error`, `POST /api/bugs/analyze`, `GET /api/bugs/history`, `GET /api/bugs/{id}` |
| Evaluation | `POST /api/evaluation/run`, `GET /api/evaluation/results`, `GET /api/evaluation/comparison` |
| Settings | `GET /api/settings`, `PUT /api/settings` |

---

## Testing & Evaluation Methodology

### Run Automated Tests
```bash
python -m pytest -v
```
Tests cover AST chunking across languages (`tests/test_chunker.py`), error/stack parsing, query enrichment, ranking, dependency expansion, hallucination guards (`tests/test_diagnosis.py`), and end-to-end API, security, empty-repo, failure, and evaluation flows (`tests/test_api_and_evaluation.py`).

### Evaluation Methodology
`src/evaluation/runner.py` benchmarks labeled bug cases in `evaluation/cases.json` against `examples/sample_repo`, comparing:
- **Baseline**: `SymbolIndex` (BM25) over raw title, description, error message, and exception type.
- **Proposed**: Full error-aware parsing, enriched query, stack/symbol/structural ranking, and dependency expansion.
Computed metrics include Top-1 Accuracy, Recall@1/5/10, MRR, Precision@1/5/10, Citation Correctness, Root-Cause Symbol Correctness, and Context Relevance.

---

## Limitations & Future Work

- **Static Call Graph**: Uses identifier call-pattern matching rather than full type inference or cross-file import resolution; same-named methods on different classes can produce extra edges.
- **Embedding Model Availability**: Local semantic embeddings require `sentence-transformers` and a one-time download of `all-MiniLM-L6-v2`; without the package/model, retrieval falls back to BM25 + AST + stack signals.
- **Future Work**: Import-aware symbol disambiguation, incremental git-diff re-indexing, and larger multi-repository bug localization benchmarks.
