# Enterprise Knowledge Assistant

A secure, permission-aware Retrieval-Augmented Generation (RAG) application for searching internal company documents and generating evidence-based answers with source citations.

> **Status:** v0.1 (MVP) — in development. PDF ingestion, BGE-M3 embedding generation, hybrid retrieval (PostgreSQL Full-Text Search + pgvector), Reciprocal Rank Fusion (RRF), RAG answer generation using Qwen3, source citations, JWT authentication, and role-based document access are implemented.

## Overview

Enterprise Knowledge Assistant is a prototype of an internal knowledge assistant for a fictional financial company, FinCore Financial Services.

Employees can ask questions about internal policies, procedures, and other company documents. Instead of relying entirely on the LLM's pre-trained knowledge, the application retrieves relevant information from the company's document collection and uses it as context for generating answers.

The ingestion pipeline processes PDF documents, extracts text while preserving original page numbers, splits the content into smaller chunks, generates embeddings using BGE-M3, and stores the resulting data in PostgreSQL with pgvector.

When a user submits a question, the application generates a query embedding and performs two retrieval operations:

- Semantic similarity search using pgvector.
- Keyword-based search using PostgreSQL Full-Text Search.

The results are combined using Reciprocal Rank Fusion (RRF) to produce a unified ranking of relevant document passages.

Before retrieval results are returned, SQL-level role filtering ensures that users can only access documents permitted for their assigned role.

The RAG pipeline then builds a context from the retrieved passages and sends it to Qwen3 through Ollama. The generated answer includes references to the retrieved sources and their original page numbers.

If no relevant passages are retrieved, the application returns a predefined insufficient-information response instead of generating an answer without supporting context.

Authentication is implemented using JWT access tokens, with password hashing through Argon2. The API verifies the authenticated user and retrieves their role from the database before processing protected requests.

## Implemented Features

### Document Ingestion

- PDF text extraction using pypdf.
- Page-level metadata preservation, including original page numbers.
- Text chunking with configurable chunk size and overlap.
- Separate chunk processing for each PDF page.
- SHA-256 checksums for duplicate document detection.
- Document and chunk storage in PostgreSQL.
- Database transactions with rollback on ingestion failures.
- Document metadata and role-based access configuration.

### Embedding Generation

- Local embedding generation using BGE-M3 through Ollama.
- 1024-dimensional embeddings.
- Batch embedding generation.
- Embedding validation, including dimension checks and rejection of invalid numerical values.
- Vector storage using pgvector.

### Retrieval Engine

- **Vector Search:** semantic similarity search using pgvector and cosine distance.
- **Full-Text Search:** keyword-based retrieval using PostgreSQL Full-Text Search.
- **Hybrid Search:** combines Vector Search and Full-Text Search using Reciprocal Rank Fusion (RRF).
- **Relevance ranking:** cosine distance for vector results, `ts_rank` for full-text results, and RRF scores for combined results.
- **Permission-aware retrieval:** SQL-level role filtering before retrieval results are returned.
- Configurable result limits and candidate limits.
- Input validation for search queries and retrieval parameters.
- PostgreSQL HNSW and GIN indexes for efficient retrieval.
- Generated `tsvector` column for automatic Full-Text Search indexing.

### RAG Pipeline

- Context construction from retrieved document passages.
- Source identification using unique source IDs (e.g. `[S1]`, `[S2]`).
- Preservation of document titles and original page numbers.
- Structured prompt construction with system and user messages.
- Local answer generation using Qwen3 4B through Ollama.
- Answers grounded in retrieved document context.
- Source citations connecting generated answers to retrieved passages.
- Predefined insufficient-information response when no passages are retrieved.
- Instructions to avoid unsupported claims and treat retrieved document content as untrusted input.

### Authentication and API Security

- JWT-based authentication using PyJWT.
- Argon2 password hashing and verification using pwdlib.
- OAuth2 password flow integrated with FastAPI.
- Protected API endpoints using bearer tokens.
- Database-backed user authentication and active-account validation.
- Role-based authorization using database user-role relationships.
- Three seeded demo roles:
  - Employee
  - Risk Analyst
  - Admin
- SQL-level document access filtering based on the authenticated user's role.

### Database and Infrastructure

- PostgreSQL 17 with the pgvector extension.
- SQLAlchemy ORM for database operations.
- Alembic for database schema migrations.
- FastAPI backend with database-aware health checks.
- Docker Compose development environment.
- Environment-based application configuration.
- Automated Pytest suite covering ingestion, embeddings, retrieval, RAG services, authentication, and API behavior.
- Ruff for linting and code formatting.

## RAG Architecture

The application follows a two-stage workflow: document ingestion and question answering.

### 1. Document Ingestion

```text
PDF Documents
     |
     v
PDF Text Extraction
     |
     v
Page Metadata Preservation
     |
     v
Text Chunking
     |
     v
BGE-M3 Embedding Generation
     |
     v
PostgreSQL + pgvector
     |
     +---- Document Metadata
     +---- Text Chunks
     +---- Embeddings
     +---- Full-Text Search Index
```

### 2. Question Answering

```text
User Question
     |
     v
JWT Authentication
     |
     v
Authenticated User Role
     |
     v
Query Embedding (BGE-M3)
     |
     +------------------------+
     |                        |
     v                        v
Vector Search             Full-Text Search
(pgvector)                (PostgreSQL)
     |                        |
     +-----------+------------+
                 |
                 v
      Reciprocal Rank Fusion
                 |
                 v
       Role-Filtered Results
                 |
                 v
          Context Builder
                 |
                 v
          Prompt Construction
                 |
                 v
          Qwen3 4B (Ollama)
                 |
                 v
       Answer with Citations
                 |
                 v
          API Response
```

## Tech Stack

| Area | Technologies |
|---|---|
| Language | Python 3.12 |
| Backend | FastAPI |
| API Documentation | Swagger UI, OpenAPI |
| Database | PostgreSQL 17 |
| Vector Search | pgvector |
| Full-Text Search | PostgreSQL Full-Text Search |
| Hybrid Retrieval | Reciprocal Rank Fusion (RRF) |
| ORM and Migrations | SQLAlchemy, Alembic |
| Embeddings | BGE-M3, Ollama |
| LLM | Qwen3 4B, Ollama |
| PDF Processing | pypdf |
| Authentication | JWT, PyJWT, OAuth2 |
| Password Hashing | Argon2, pwdlib |
| Validation | Pydantic |
| Testing | Pytest |
| Code Quality | Ruff |
| Infrastructure | Docker, Docker Compose |
| Version Control | Git, GitHub |

## Project Structure

```text
enterprise-knowledge-assistant/
├── app/
│   ├── api/
│   │   ├── dependencies.py       # Authentication dependencies
│   │   ├── routes.py              # API endpoints
│   │   └── schemas.py             # Request and response schemas
│   ├── core/
│   │   ├── config.py              # Application configuration
│   │   └── security.py            # Password hashing and JWT
│   ├── db/
│   │   ├── base.py                # SQLAlchemy declarative base
│   │   ├── models.py              # Database models
│   │   └── session.py             # Database engine and sessions
│   ├── ingestion/
│   │   ├── chunker.py              # Text chunking
│   │   ├── embedding_service.py   # BGE-M3 embeddings
│   │   ├── pdf_loader.py           # PDF text extraction
│   │   └── service.py              # Document ingestion pipeline
│   ├── rag/
│   │   ├── llm_service.py          # Ollama LLM integration
│   │   ├── prompt.py               # Prompt construction
│   │   └── service.py              # RAG orchestration
│   ├── retrieval/
│   │   ├── context_builder.py      # Retrieved context construction
│   │   └── service.py              # Vector, FTS and hybrid search
│   └── main.py                     # FastAPI application
├── migrations/                     # Alembic migrations
├── sample_documents/               # Synthetic sample PDF documents
├── scripts/
│   └── seed_demo_users.py          # Demo user creation
├── tests/                           # Automated test suite
├── .env.example                     # Environment variable template
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
└── pyproject.toml
```

## Setup

### Prerequisites

- Git
- Docker Desktop with Docker Compose
- Ollama
- Python 3.12 (required for local development and testing)

### 1. Clone the repository

```bash
git clone https://github.com/FilipDjukic00/enterprise-knowledge-assistant.git
cd enterprise-knowledge-assistant
```

### 2. Configure environment variables

Create a local `.env` file from the example:

```powershell
Copy-Item .env.example .env
```

Update the values in `.env`, especially:

- `POSTGRES_PASSWORD`
- `JWT_SECRET`

Use strong, locally generated values. Never commit the `.env` file.

### 3. Install Ollama models

Install Ollama and download the required models:

```bash
ollama pull bge-m3
ollama pull qwen3:4b
```

The models serve different purposes:

- **BGE-M3:** converts document chunks and user questions into 1024-dimensional embeddings.
- **Qwen3 4B:** generates answers using the context retrieved from PostgreSQL.

Make sure the Ollama service is running before using the application.

### 4. Start the application

Build the API image and start the services:

```powershell
docker compose up -d --build
```

This starts:

- PostgreSQL 17 with the pgvector extension.
- FastAPI backend.

The API connects to the host Ollama service through the Docker Compose configuration.

### 5. Run database migrations

Apply the database schema:

```powershell
docker compose exec api alembic upgrade head
```

### 6. Create demo users

Run the demo user seeding script:

```powershell
docker compose exec api python -m scripts.seed_demo_users
```

The script creates the three demo roles and their associated users. It prompts for passwords interactively and stores only Argon2 password hashes.

Demo email addresses:

| Role | Email |
|---|---|
| Employee | `employee@fincore.local` |
| Risk Analyst | `risk.analyst@fincore.local` |
| Admin | `admin@fincore.local` |

Set passwords locally when running the seeding script. Do not use real credentials.

### 7. Verify the application

Check the running containers:

```powershell
docker compose ps
```

Check the API health endpoint:

```text
http://localhost:8000/health
```

Interactive API documentation:

```text
http://localhost:8000/docs
```

The health endpoint also verifies the database connection.

### 8. Test authentication and question answering

Open Swagger UI:

```text
http://localhost:8000/docs
```

Use the following endpoints:

- `POST /api/v1/auth/login` — authenticate using a demo user's email and password.
- `POST /api/v1/ask` — submit a question using the authenticated user's JWT access token.

Swagger UI supports bearer-token authentication through the **Authorize** button.

Example request:

```json
{
  "question": "Which factors does the bank consider when assessing credit risk?"
}
```

Example response:

```json
{
  "answer": "Based on the retrieved context [S1], the bank considers several factors when assessing credit risk...",
  "sources": [
    {
      "source_id": "S1",
      "document_title": "Credit Risk Assessment Policy",
      "page_number": 1
    }
  ]
}
```

The actual answer depends on the available documents and retrieval results.

### 9. Run tests locally

Create and activate a Python virtual environment if you have not already done so.

Install the project with development dependencies:

```powershell
python -m pip install -e ".[dev]"
```

Run code quality checks and tests:

```powershell
ruff check .
ruff format --check .
pytest
```

The test suite uses a separate PostgreSQL test database to avoid modifying development data.

### 10. Stop the application

Stop the services:

```powershell
docker compose down
```

Database data is persisted in a Docker volume and is not deleted when the services are stopped.

To remove the containers and the persisted database volume:

```powershell
docker compose down -v
```

**Warning:** This permanently deletes the local database data stored in the Compose volume.

## Testing

The project uses Pytest for automated testing.

The test suite covers:

- PDF extraction and text chunking.
- Document ingestion and duplicate detection.
- Embedding generation and validation.
- Vector Search and cosine-distance ranking.
- Full-Text Search and relevance ranking.
- Hybrid Search and Reciprocal Rank Fusion.
- Role-based document access filtering.
- Context construction and source metadata preservation.
- Prompt construction and validation.
- LLM service input validation and error handling.
- RAG orchestration and insufficient-information handling.
- JWT creation and validation.
- Password hashing and verification.
- Login success and invalid credentials.
- Protected endpoint authentication.
- Inactive and nonexistent user rejection.
- Authenticated role propagation to the RAG service.
- Database transaction rollback behavior.

Ruff is used for linting and code formatting checks.

## Limitations

- This is a portfolio project and is not intended for production use.
- Only synthetic documents are used.
- PDF extraction currently relies on embedded text; scanned PDFs requiring OCR are not supported.
- Chunking currently uses character-based chunk sizes rather than token-based chunking.
- The insufficient-information response is triggered when retrieval returns no passages; a more advanced evidence-sufficiency mechanism is planned.
- Prompt instructions alone cannot guarantee that an LLM will never produce unsupported information.
- The current document ingestion pipeline is implemented as an application service; a complete user-facing document upload workflow is not yet available.
- The application currently exposes a FastAPI backend; the Streamlit user interface is not yet implemented.
- Retrieval quality and security evaluation metrics have not yet been implemented.
- The application requires a running local Ollama service for embedding generation and answer generation.

## Roadmap

The following improvements are planned as future development work.

### MVP v0.1 — Remaining Work

- Minimal Streamlit user interface.
- Evaluation dataset containing approximately 20–30 questions.
- Retrieval evaluation using:
  - Hit@K
  - Mean Reciprocal Rank (MRR)
- Answer evaluation using refusal accuracy.
- Security evaluation using access-leakage tests.
- README screenshots or demo GIF.

### v0.2 — Future Improvements

- LangGraph-based corrective RAG workflow and baseline comparison.
- PostgreSQL Row-Level Security (RLS) as an additional defense-in-depth layer.
- Audit logging for user queries and document access.
- Prompt injection testing.
- More advanced RAG evaluation, potentially using Ragas.
- Improved document ingestion and upload management.

## License

This project is licensed under the MIT License. See the `LICENSE` file for details.
