<p align="center"><img src="logo.webp" alt="9anounAI Logo" width="240"/></p>

<h1 align="center">9anounAI</h1>

<p align="center">
  <strong>Localized Tunisian LegalTech RAG Backend</strong><br/>
  Grounded legal Q&amp;A with exact JORT article citations, intelligent lawyer triage, JWT authentication, verified lawyer matchmaking, and branded PDF case brief export.
</p>

---

## Overview

**9anounAI** is a FastAPI backend built for Tunisian citizens, SMEs, and startup founders. It combines a Retrieval-Augmented Generation (RAG) pipeline over official Tunisian legal texts (JORT) with automated risk triage, contract compliance analysis, role-based user authentication, lawyer discovery/matchmaking, and downloadable PDF case briefs ready to share with counsel.

> **Disclaimer:** Information juridique basée sur les textes tunisiens vérifiés — ne constitue pas un conseil d'avocat.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **API Framework** | FastAPI + Uvicorn + SlowAPI (rate limiting) |
| **LLM (Local)** | `qwen3:4b` via Ollama (`think: false`, structured JSON triage) |
| **Embeddings** | `paraphrase-multilingual-MiniLM-L12-v2` (local SentenceTransformers) |
| **Vector Database** | ChromaDB (persistent local store, article-level metadata) |
| **Relational Database** | SQLite + SQLAlchemy (`users`, `lawyers`, `cases`, `match_requests`) |
| **Authentication** | `bcrypt` password hashing + `PyJWT` Bearer tokens |
| **PDF Export & Parsing** | `fpdf2` (branded case briefs) + `pypdf` (contract analysis) |

---

## Indexed Legal Corpus (298 Articles)

All documents are extracted from official French Tunisian legal PDFs in `data/raw/`, segmented by legal article boundaries, and indexed in ChromaDB (`245` *en vigueur*, `36` *modifié*, `17` *abrogé*):

| Law / Source | Raw File | Indexed Articles | Focus Area |
| :--- | :--- | :---: | :--- |
| **Loi n° 2025-9** (Labor Reform) | `jort-journal-officiel-fr-2025-061.pdf` | 45 | CDD/CDI reform, employment rules |
| **Loi n° 2025-17** (Finance Law 2026) | `jort-journal-officiel-fr-2025-148.pdf` | 198 | Taxation, fiscal incentives, budget |
| **Startup Act (Loi n° 2018-20)** | `Loi n° 2018-20.pdf` | 29 | Startup label, founder benefits |
| **Loi n° 2024-41** (Cheque Law) | `jort-journal-officiel-fr-2024-096.pdf` | 26 | Cheque reform, banking penalties |
| **Total** | **4 official PDFs** | **298** | **French (`fr`)** |

---

## Quickstart

### Prerequisites
- Python **3.10+**
- [Ollama](https://ollama.com/) running locally with `qwen3:4b` pulled:
  ```bash
  ollama pull qwen3:4b
  ```

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
Copy `.env.example` to `.env` and update secrets (especially `JWT_SECRET_KEY`):
```bash
cp .env.example .env
```
*(On Windows PowerShell: `Copy-Item .env.example .env`)*

Key environment variables:
```env
API_HOST=0.0.0.0
API_PORT=8000
OLLAMA_BASE_URL=http://localhost:11434
CHROMADB_PERSIST_DIR=./chroma_db
JWT_SECRET_KEY=replace-with-a-long-random-secret
```

### 3. Run the ETL Pipeline (Index Legal PDFs into ChromaDB)
```bash
python scripts/run_etl.py
```

### 4. Seed Demo Lawyers (8 Profiles Across Tunisia)
```bash
python scripts/seed_lawyers.py
```

### 5. Start the API Server
```bash
python run_server.py
```

- **API Base URL:** `http://localhost:8000`
- **Interactive Swagger Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/api/health`

---

## API Endpoints Summary

### Health
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | API metadata and status |
| `GET` | `/api/health` | Public | Health check, ChromaDB article count, active Ollama model |

### Authentication (JWT + bcrypt)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/signup` | Public | Register a new user (`role="client"`), returns JWT (never exposes `password_hash`) |
| `POST` | `/api/auth/login` | Public | Authenticate with email/password, returns JWT access token |
| `GET` | `/api/auth/me` | Bearer JWT | Get current authenticated user profile |

### RAG Legal Q&A & Contract Analysis
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/chat` | Public | Grounded legal Q&A with exact citations, risk level, and lawyer triage brief |
| `POST` | `/api/analyze-contract` | Public | Upload a contract PDF to flag risky clauses with legal citations and revisions |

### Lawyers, Matchmaking & PDF Case Brief Export
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/lawyers` | Public | Discover verified lawyers (filters: `specialty`, `city`, `limit`) |
| `POST` | `/api/matchmaking/request` | Bearer JWT | Run AI triage, create an owned case, match a lawyer, return `case_id`, `share_token`, and PDF URL |
| `GET` | `/api/matchmaking/cases/{case_id}` | Bearer JWT | View full case details (`client`: own cases only; `lawyer`/`admin`: any) |
| `GET` | `/api/matchmaking/cases/{case_id}/export-pdf` | Bearer JWT | Download branded 9anounAI PDF case brief (`Content-Type: application/pdf`) |
| `GET` | `/api/matchmaking/share/{share_token}` | Public (token) | Read-only token-protected share link for matched lawyers (PII redacted) |

### Admin / ETL
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/etl/status` | API Key | Last ETL run metadata and ChromaDB stats |
| `POST` | `/api/ingest` | API Key | Re-run ETL pipeline from `data/raw/` |

---

## Project Structure

```text
QanounAI/
├── app/
│   ├── main.py                # FastAPI routes (Health, Auth, RAG, Matchmaking, PDF export)
│   ├── config.py              # Pydantic settings (.env loader)
│   ├── schemas.py             # Request/response schemas
│   ├── auth.py                # bcrypt hashing, PyJWT tokens, get_current_user, ownership check
│   ├── database.py            # SQLAlchemy models (User, Lawyer, Case, MatchRequest)
│   ├── matchmaking.py         # Lawyer filtering, scoring, and case creation
│   ├── brief_export.py        # Branded PDF case brief generator (fpdf2)
│   ├── llm.py                 # Ollama client (qwen3:4b, think=False)
│   ├── rag.py                 # ChromaDB article retrieval & grounded generation
│   ├── triage.py              # JSON-mode risk & specialty classifier
│   ├── contract_analyzer.py   # Clause-level PDF contract compliance analyzer
│   ├── security.py            # Rate limiting, prompt injection defense, PDF validation, audit logs
│   └── etl/                   # Extract, transform, and load pipeline modules
├── data/
│   ├── raw/                   # Official Tunisian legal PDFs
│   └── processed/             # Processed articles JSONL & ETL audit logs
├── scripts/
│   ├── run_etl.py             # Run full ETL pipeline
│   ├── seed_lawyers.py        # Seed 8 demo lawyer profiles
│   └── fetch_jort.py          # JORT document fetcher
├── tests/
│   └── test_basic.py          # Basic unit tests
├── logo.webp                  # 9anounAI brand logo
├── run_server.py              # Server launcher
├── requirements.txt           # Python dependencies
├── .env.example               # Environment variable template
└── .gitignore                 # Excludes .env, chroma_db/, data/qanounai.db, __pycache__/, etc.
```
