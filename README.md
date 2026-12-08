# Enhanced Codebase Intelligence and Bug Root-Cause Analysis Using Structure-Aware Retrieval-Augmented Generation (RAG)

An academic & developer intelligence platform that combines **structure-aware Tree-sitter AST codebase RAG** with an **Error-Aware Bug Root-Cause Analysis pipeline** to help developers understand unfamiliar repositories and localize software bugs with verifiable code citations.

---

## Problem Statement

Understanding large or unfamiliar codebases and diagnosing production bugs from error messages or stack traces is time-consuming. Naive text-based RAG systems split source files by fixed character windows, severing function bodies from signatures, losing class/module context, and under-weighting stack-trace and call-graph signals during bug localization.

## Motivation

Developers debugging failures typically inspect three signals together: (1) stack-trace frames and error messages, (2) exact symbol/file references, and (3) surrounding callers, callees, and class initializers. Bringing these structural and error-aware signals into a unified RAG pipeline improves localization accuracy and keeps explanations grounded in real repository code.

## Objectives

1. Build a complete structure-aware codebase RAG system (Tree-sitter AST chunking, ChromaDB embeddings, BM25 symbol search, query classification, static call graph, and grounded Q&A).
2. Introduce an **Error-Aware Bug Root-Cause Analysis Pipeline** that parses bug reports/stack traces, enriches retrieval queries, ranks candidate locations with explainable multi-signal scoring, expands bounded dependency context, and generates structured citation-backed root-cause reports.
3. Provide a full-stack web application (FastAPI backend + dark developer UI) with Repository Management, Codebase Chat, Bug Analysis Workspace, Code Explorer, Interactive Architecture Graph, Evaluation Dashboard, and Settings.

---

## Proposed System

The system has two connected parts: a **structure-aware codebase RAG engine** and an **error-aware bug root-cause analysis pipeline**, with an explainable-AI layer that turns ranked evidence into readable explanations.

### A. Structure-Aware Codebase RAG
1. **Repository Ingestion (`src/ingestion/repo_loader.py`, `src/services/sources.py`)**: Loads local folders, public GitHub repositories, or `.zip` uploads, with path and zip-slip validation. Minified bundles, vendored libraries, and dependency folders are skipped so only hand-written project code is indexed.
2. **AST Structural Chunking (`src/parsing/chunker.py`, `src/parsing/language_registry.py`)**: Uses Tree-sitter to split Python, JavaScript, TypeScript, Go, and Java into whole functions, methods, and classes, keeping class and docstring context.
3. **Static Call Graph (`src/parsing/call_graph.py`)**: Links each function to its likely callers and callees.
4. **Hybrid Indexing & Retrieval (`src/indexing/`, `src/retrieval/`)**: Local `sentence-transformers` embeddings in ChromaDB for meaning-based search, a BM25 index for exact identifiers, and a query classifier that picks a `symbol`, `module`, `dependency`, `conceptual`, or `keyword` strategy.
5. **Grounded Codebase Q&A (`src/services/qa.py`, `src/synthesis/llm.py`)**: Answers developer questions only from retrieved code, with file and line citations.

### B. Error-Aware Bug Root-Cause Analysis Pipeline
1. **Bug Report Analyzer (`src/diagnosis/error_parser.py`)**: Extracts exception types, error messages, multi-language stack frames (Python, JS/TS, Java, Go), project files (filtering `site-packages`/`node_modules` noise), functions, classes, modules, and error keywords, with safe truncation for oversized stack traces.
2. **Error-Aware Query Enrichment (`src/diagnosis/query_enrichment.py`)**: Builds a bounded (`<= 1200` chars) retrieval query from error metadata, descriptions, expected/actual behavior, symbols, and relative file paths, without dumping raw tracebacks.
3. **Explainable Bug Location Ranking (`src/diagnosis/ranker.py`)**: Scores candidate code chunks across 7 normalized, configurable signals (`semantic`, `keyword`, `stack_trace` including line-range hit detection, `symbol_match`, `file_relevance`, `dependency`, `structural`) with human-readable reasons.
4. **Controlled Dependency & Class Context Expansion (`src/diagnosis/expansion.py`)**: Expands callers, callees, and parent-class / `__init__` context up to configured `expansion_depth`, `max_related_functions`, and token/chunk budgets without duplicates.
5. **Structured Root-Cause Report & Hallucination Guard (`src/diagnosis/report.py`, `src/diagnosis/report_llm.py`)**: Separates direct code evidence and verified citations from inferences and explicit uncertainty/assumptions, and removes any suggested file that is not present in the retrieved evidence.

### C. Explainable AI (XAI) Layer
- The ranker, not the language model, chooses the most likely bug location. Every score is broken down by signal with written reasons.
- Gemini then explains the ranked evidence in plain language. It receives only retrieved code, and its output is checked against that evidence.
- If no explanation can be generated, the evidence-based report is still returned.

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
    HR --> QA[Grounded Q&A + Citations]
    QA --> XAI

    Bug[Bug Report & Stack Trace] --> Parser[Error & Stack Parser]
    Parser --> Enrich[Error-Aware Query Enrichment]
    Enrich --> HR
    HR --> Ranker[7-Signal Explainable Ranker]
    Ranker --> Expand[Bounded Call-Graph & Parent Expansion]
    Expand --> Report[Structured Root-Cause Report + Citations]
    Report --> XAI[Explainable AI Layer: Gemini Explanation]
```

---

## Features

- **Dashboard**: Real repository totals (indexed files, functions, classes, chunks), recent activity log, and quick navigation.
- **Repository Management**: Add local directories, clone public HTTPS GitHub URLs, upload `.zip` archives (with zip-slip & size protection), monitor live indexing stages, cancel indexing, re-index, or delete indexes.
- **Codebase Chat**: Multi-turn persisted Q&A per repository, retrieval-strategy badges (`symbol`, `module`, `dependency`, `conceptual`, `keyword`), AI explanations grounded in retrieved code, syntax-highlighted markdown, and expandable code citations.
- **Bug Analysis Workspace**: Structured bug intake form, sample bug reports matched to the active repository, live error signal preview (`/api/bugs/parse-error`), a "most likely location" summary with a per-signal contribution chart, pipeline stage tracking, direct/related code evidence cards, suggested fix & tests, uncertainty separation, and bug history.
- **Code Explorer**: Searchable file tree and AST symbol browser, line-numbered source viewer, stale-index indicator, and call-graph dependency inspector.
- **Project Architecture View**: Interactive SVG graph that opens as a file-level dependency map; click a file to expand its classes and functions. Supports zoom, pan, node selection, connected-edge highlighting, and edge filters for `contains`, `calls`, and cross-file `depends_on`.
- **Evaluation Dashboard**: On-demand experimental comparison between Baseline BM25 and the Proposed Enhanced System over `evaluation/cases.json` on `examples/sample_repo`.
- **Settings**: Configure the embedding model, `top_k`, dependency depth, context budgets, and ranking weights. The Gemini explanation model is fixed on the server through `.env`. A **Reset Demo Data** action clears chat history, bug history, and recent activity while keeping indexed repositories.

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
3. **Bug Analysis**: Open **Bug Analysis**, fill in any combination of description, exception type, error message, and stack trace (or pick one from **Load sample bug…**), optionally preview parsed signals via **Parse Error**, and click **ANALYZE BUG**.

---

## API Documentation

Interactive OpenAPI docs are available at **`http://localhost:8000/docs`** when running the server.

| Group | Endpoints |
|---|---|
| Health & Dashboard | `GET /api/health`, `GET /api/dashboard`, `POST /api/demo/reset` |
| Repositories | `GET /api/repositories`, `POST /api/repositories`, `POST /api/repositories/clone`, `POST /api/repositories/upload`, `GET /api/repositories/{id}`, `DELETE /api/repositories/{id}`, `POST /api/repositories/{id}/index`, `POST /api/repositories/{id}/index/cancel`, `GET /api/repositories/{id}/index-status` |
| Explorer & Architecture | `GET /api/repositories/{id}/files`, `GET /api/repositories/{id}/file`, `GET /api/repositories/{id}/symbols`, `GET /api/repositories/{id}/dependencies`, `GET /api/repositories/{id}/architecture`, `GET /api/repositories/{id}/call-graph` |
| Chat | `POST /api/chat`, `GET /api/chat/history`, `DELETE /api/chat/history` |
| Bug Diagnosis | `POST /api/bugs/parse-error`, `POST /api/bugs/analyze`, `GET /api/bugs/samples`, `GET /api/bugs/history`, `GET /api/bugs/{id}` |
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
`src/evaluation/runner.py` benchmarks 23 labeled bug cases in `evaluation/cases.json` against `examples/sample_repo` (8 files: authentication, billing, payments, caching, orders, date utilities, and a JavaScript cart). The cases mix full stack traces, partial traces, error-message-only reports, description-only reports, and a JavaScript stack. It compares:
- **Baseline**: `SymbolIndex` (BM25) over the raw report text (title, description, error message, exception type, expected/actual behavior).
- **Proposed**: Full error-aware parsing, enriched query, stack/symbol/structural ranking, and dependency expansion.
Computed metrics include Top-1 Accuracy, Recall@1/5/10, MRR, Precision@1/5/10, Citation Correctness, Root-Cause Symbol Correctness, and Context Relevance.

### Current Results (23 cases, keyword + structural signals)

| Metric | Baseline (BM25) | Proposed System |
|---|---|---|
| Top-1 Accuracy | 73.9% | **95.7%** |
| Recall@5 | 91.3% | **100%** |
| MRR | 0.78 | **0.97** |
| Precision@5 | 50.4% | **71.3%** |
| Citation Correctness | 78.3% | **95.7%** |
| Context Relevance | 0.55 | **0.75** |

The remaining miss is a description-only report that names no function or file. Results can be reproduced from the **Evaluation** page or with `POST /api/evaluation/run`.

---

## Security & Input Validation

- **HTTP hardening:** every response sends a Content-Security-Policy, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a Permissions-Policy. CORS is limited to localhost.
- **Request limits:** JSON bodies over 512 KB and uploads over the zip limit are rejected with 413. Expensive endpoints (chat, analysis, clone, upload, indexing, evaluation) are rate-limited per client and return 429 with `Retry-After`.
- **Input validation:** repository and report ids must be 12 hex characters. Text fields, query parameters and settings have length and range limits. Embedding model names are checked against a safe pattern.
- **Repository sources:** clone URLs must be `https://` on github.com, gitlab.com or bitbucket.org (extend with `CLONE_ALLOWED_HOSTS`). Clones are shallow, never prompt for credentials and time out after 5 minutes. Zip extraction blocks path traversal and symbolic links and counts bytes actually written.
- **Safe rendering:** answers are rendered from Markdown and sanitized with DOMPurify, so code or text in a repository cannot run scripts in the browser. Error messages do not expose internal details.
- **Secrets:** the Gemini key is read from `.env`, which is not committed.

## Limitations & Future Work

- **Static Call Graph**: Uses identifier call-pattern matching rather than full type inference or cross-file import resolution; same-named methods on different classes can produce extra edges.
- **Embedding Model Availability**: Local semantic embeddings require `sentence-transformers` and a one-time download of `all-MiniLM-L6-v2`; without the package/model, retrieval falls back to BM25 + AST + stack signals.
- **Future Work**: Import-aware symbol disambiguation, incremental git-diff re-indexing, and larger multi-repository bug localization benchmarks.
