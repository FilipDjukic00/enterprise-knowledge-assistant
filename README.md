# Enterprise Knowledge Assistant

A secure, permission-aware Retrieval-Augmented Generation (RAG) application for searching internal company documents and answering questions with cited sources.

> **Status:** v0.1 (MVP) — in development. PDF ingestion, embedding generation, Vector Search, PostgreSQL Full-Text Search, Hybrid Search with Reciprocal Rank Fusion (RRF), and role-based retrieval filtering are implemented.

## Overview

Enterprise Knowledge Assistant is a prototype of an internal knowledge assistant for a fictional financial company, FinCore Financial Services.

Employees can ask questions about internal policies, procedures, and other company documents. The system processes PDF documents, extracts their content, splits it into smaller chunks, generates embeddings, and stores the extracted information in PostgreSQL.

When a user submits a query, the retrieval engine searches for relevant document passages using both semantic similarity and keyword matching. The results are combined using Reciprocal Rank Fusion (RRF) to produce a unified ranking.

Document access is restricted according to the user's role. Permission filtering is applied directly at the database query level, ensuring that unauthorized passages are excluded before retrieval results are returned.

The planned RAG pipeline will use the retrieved passages as context for an LLM to generate answers with source citations. If the available documents do not provide sufficient evidence, the system will refuse to answer rather than generate unsupported information.

## Implemented Features

### Document Ingestion

- PDF text extraction using pypdf.
- Page-level metadata preservation, including original page numbers.
- Text chunking with configurable chunk size and overlap.
- SHA-256 checksums for duplicate document detection.
- Document and chunk storage in PostgreSQL.
- Database transactions with rollback on ingestion failures.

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
- **Permission-aware retrieval:** SQL-level role filtering before results are returned.
- Configurable result limits and candidate limits.
- Input validation for search queries and retrieval parameters.
- PostgreSQL HNSW and GIN indexes for efficient retrieval.

### Database and Infrastructure

- PostgreSQL 17 with the pgvector extension.
- SQLAlchemy ORM for database operations.
- Alembic for database schema migrations.
- FastAPI backend with a database-aware health-check endpoint.
- Docker Compose development environment.
- Environment-based application configuration.
- Automated Pytest suite covering ingestion, embeddings, database operations, and retrieval behavior.

## Planned MVP Features

The following features are part of the v0.1 scope but have not yet been implemented:

- RAG answer generation using Qwen3 4B through Ollama.
- Source citations connecting generated answers to document passages and original page numbers.
- Controlled refusal when retrieved evidence is insufficient.
- JWT authentication with three demo roles:
  - Employee
  - Risk Analyst
  - Admin
- Minimal Streamlit user interface.
- Evaluation dataset containing approximately 20–30 questions.
- Retrieval and security evaluation using:
  - Hit@K
  - Mean Reciprocal Rank (MRR)
  - Refusal accuracy
  - Access-leakage tests.

## Tech Stack

| Area | Technologies |
|---|---|
| Language | Python 3.12 |
| Backend | FastAPI |
| Database | PostgreSQL 17 |
| Vector Search | pgvector |
| Full-Text Search | PostgreSQL Full-Text Search |
| Hybrid Retrieval | Reciprocal Rank Fusion (RRF) |
| ORM and Migrations | SQLAlchemy, Alembic |
| Embeddings | BGE-M3, Ollama |
| Planned LLM | Qwen3 4B, Ollama |
| PDF Processing | pypdf |
| Testing | Pytest |
| Code Quality | Ruff |
| Infrastructure | Docker, Docker Compose |

## Project Structure

```text
enterprise-knowledge-assistant/
├── app/
│   ├── core/                 # Application configuration
│   ├── db/                   # Database models, sessions and base
│   ├── ingestion/            # PDF extraction, chunking and embeddings
│   ├── retrieval/            # Vector, full-text and hybrid search
│   │   ├── __init__.py
│   │   └── service.py
│   └── main.py               # FastAPI application
├── migrations/               # Alembic database migrations
├── sample_documents/         # Synthetic sample PDF documents
├── tests/                    # Automated test suite
├── .env.example              # Environment variable template
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
└── pyproject.toml
```

## Setup

### Prerequisites

- Git
- Docker Desktop with Docker Compose
- Ollama (required for local embedding generation)
- Python 3.12 (required for local development and testing)

### 1. Clone the repository

```bash
git clone https://github.com/FilipDjukic00/enterprise-knowledge-assistant.git
cd enterprise-knowledge-assistant
```

### 2. Configure environment variables

Create a local `.env` file from the example:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Update the values in `.env`, especially:

- `POSTGRES_PASSWORD`
- `JWT_SECRET`

Use strong, locally generated values. Never commit the `.env` file.

### 3. Install the embedding model

Install Ollama and download BGE-M3:

```bash
ollama pull bge-m3
```

The embedding model converts document chunks and search queries into 1024-dimensional vectors.

Make sure the Ollama service is running before using the embedding functionality.

### 4. Start the application

Build the API image and start the services:

```bash
docker compose up -d --build
```

This starts:

- PostgreSQL 17 with the pgvector extension.
- FastAPI backend.

### 5. Verify the application

Check the running containers:

```bash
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

### 6. Run tests locally

Activate the Python virtual environment and run:

```powershell
ruff check .
ruff format --check .
pytest
```

The test suite uses a separate PostgreSQL test database to avoid modifying development data.

### 7. Stop the application

Stop the services:

```bash
docker compose down
```

Database data is persisted in a Docker volume and is not deleted when the services are stopped.

To remove the containers and the persisted database volume:

```bash
docker compose down -v
```

**Warning:** This permanently deletes the local database data stored in the Compose volume.

## Testing

The project uses Pytest for automated testing.

The current test suite contains **53 passing tests** covering:

- PDF extraction and text chunking.
- Document ingestion and duplicate detection.
- Embedding generation and validation.
- Vector Search and cosine-distance ranking.
- Full-Text Search and relevance ranking.
- Hybrid Search and Reciprocal Rank Fusion.
- Role-based document access filtering.
- Retrieval result limits and candidate limits.
- Input validation and error handling.
- Database transaction rollback behavior.

Ruff is used for linting and code formatting checks.

## Limitations

- This is a portfolio project and is not intended for production use.
- Only synthetic documents are used.
- PDF extraction currently relies on embedded text; scanned PDFs requiring OCR are not supported.
- Chunking currently uses character-based chunk sizes rather than token-based chunking.
- The retrieval engine currently returns ranked document passages; LLM-based answer generation and source citation integration are still under development.
- JWT authentication and the Streamlit user interface are not yet implemented.
- Evaluation metrics and the dedicated evaluation dataset are planned but not yet implemented.
