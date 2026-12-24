# Enterprise Knowledge Assistant

A multi-tenant, permission-aware Retrieval-Augmented Generation (RAG) application for searching internal company documents and generating evidence-based answers with source citations.

> **Status:** v0.1 (MVP) — Backend implementation completed. The application includes PDF ingestion and upload, BGE-M3 embeddings, hybrid retrieval, RAG answer generation, JWT authentication, role-based access control, organization-level tenant isolation, company registration, Admin user management, document management, password management, login event logging, and failed-login rate limiting. Frontend development is planned as the next phase.

## Overview

Enterprise Knowledge Assistant is a prototype of an internal knowledge assistant designed for companies that need to search their internal documentation securely.

Multiple companies can use the same application infrastructure while keeping their data isolated. Each organization has its own users, documents, and access permissions.

Employees can ask questions about internal policies, procedures, and other company documents. Instead of relying entirely on the LLM's pre-trained knowledge, the application retrieves relevant information from the authenticated user's organization and uses it as context for generating answers.

The ingestion pipeline processes PDF documents, extracts text while preserving original page numbers, splits the content into smaller chunks, generates embeddings using BGE-M3, and stores the resulting data in PostgreSQL with pgvector.

When a user submits a question, the application generates a query embedding and performs two retrieval operations:

- Semantic similarity search using pgvector.
- Keyword-based search using PostgreSQL Full-Text Search.

The results are combined using Reciprocal Rank Fusion (RRF) to produce a unified ranking of relevant document passages.

Retrieval is restricted by both the authenticated user's organization and assigned role. This ensures that users cannot retrieve documents belonging to another organization or documents their role is not permitted to access.

The RAG pipeline builds a context from the retrieved passages and sends it to Qwen3 through Ollama. The generated answer includes references to the retrieved sources and their original page numbers.

If no relevant passages are retrieved, the application returns a predefined insufficient-information response instead of generating an answer without supporting context.

Authentication uses JWT access tokens and Argon2 password hashing. User roles and organization membership are retrieved from the database rather than trusted from client-provided data.

## Implemented Features

### Multi-Tenant Architecture and Access Isolation

- Organization model for separating company data.
- Organization ownership associated with users and documents.
- Existing demo data assigned to a default organization (FinCore Financial Services).
- Company registration with automatic organization creation.
- The first user registering an organization becomes its Admin.
- Configurable public company registration.
- Organization ID derived from the authenticated user on protected operations.
- Organization-level filtering in vector search and Full-Text Search.
- Organization-level filtering in hybrid retrieval and RAG.
- Organization-scoped document upload, listing, and deletion.
- Document IDs are always checked together with organization ownership when accessing documents.
- Cross-organization access attempts return `404 Not Found` for document-specific operations.
- Document checksums are unique within an organization rather than globally.
- Configurable document quotas per organization.

The application uses a shared backend and database with logical tenant isolation. It does not currently use PostgreSQL Row-Level Security (RLS).

### Document Ingestion and Management

- PDF text extraction using pypdf.
- Page-level metadata preservation, including original page numbers.
- Text chunking with configurable chunk size and overlap.
- Separate chunk processing for each PDF page.
- SHA-256 checksums for duplicate document detection within an organization.
- Document and chunk storage in PostgreSQL.
- Database transactions with rollback on ingestion failures.
- Document metadata and role-based access configuration.
- Authenticated, Admin-only PDF upload endpoint.
- File type, PDF signature, empty file, and upload size validation.
- Organization-specific document storage paths.
- UUID-based stored PDF filenames.
- Admin-only document listing endpoint.
- Admin-only document deletion endpoint.
- Associated chunks are deleted when their parent document is deleted.
- PDF file deletion with error logging.
- Persistent storage for uploaded PDF documents using Docker volumes.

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
- **Tenant-aware retrieval:** organization filtering is applied to both retrieval methods.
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
- Organization membership associated with each user.
- Three application roles:
  - Employee
  - Risk Analyst
  - Admin
- Admin-only document management operations.
- Admin-managed user creation and role assignment.
- User account deactivation.
- Temporary password support with mandatory password change.
- Authenticated user profile endpoint.
- Password change endpoint with current-password verification.
- SQL-level document access filtering based on the authenticated user's role and organization.
- Login event logging for successful and failed authentication attempts.
- Failed-login rate limiting: maximum of five failed attempts within a 15-minute window.
- Email normalization for consistent authentication and rate limiting.

### Document Management API

| Method | Endpoint | Description | Access |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Authenticate and obtain a JWT access token | Public |
| POST | `/api/v1/ask` | Ask a question using the RAG pipeline | Authenticated |
| POST | `/api/v1/documents/upload` | Upload and ingest a PDF | Admin |
| GET | `/api/v1/documents` | List documents belonging to the Admin's organization | Admin |
| DELETE | `/api/v1/documents/{document_id}` | Delete an organization's document | Admin |
| GET | `/health` | Check application and database health | Public |

Additional authentication and user-management endpoints are implemented for company registration, user profiles, password changes, and Admin user management.

### Database and Infrastructure

- PostgreSQL 17 with the pgvector extension.
- SQLAlchemy ORM for database operations.
- Alembic for database schema migrations.
- FastAPI backend with database-aware health checks.
- Docker Compose development environment.
- Persistent Docker volumes for database data and uploaded documents.
- Environment-based application configuration.
- Automated Pytest suite.
- Ruff for linting and code formatting.

## RAG Architecture

The application follows two main workflows: document ingestion and question answering.

### 1. Document Ingestion

```text
PDF Upload
    |
    v
Authentication and Admin Authorization
    |
    v
Organization Identification
    |
    v
PDF Validation and Storage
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
    +---- Organization and Document Metadata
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
Authenticated User
    |
    +---- Organization ID
    |
    +---- Assigned Role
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
       Organization and
        Role Filtering
                |
                v
       Reciprocal Rank Fusion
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
│   │   ├── dependencies.py       # Authentication and authorization dependencies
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
│   │   ├── chunker.py             # Text chunking
│   │   ├── embedding_service.py   # BGE-M3 embeddings
│   │   ├── pdf_loader.py          # PDF text extraction
│   │   └── service.py             # Document ingestion pipeline
│   ├── rag/
│   │   ├── llm_service.py         # Ollama LLM integration
│   │   ├── prompt.py              # Prompt construction
│   │   └── service.py             # RAG orchestration
│   ├── retrieval/
│   │   ├── context_builder.py     # Retrieved context construction
│   │   └── service.py             # Vector, FTS and hybrid search
│   └── main.py                    # FastAPI application
├── migrations/
│   └── versions/                  # Alembic migration scripts
├── sample_documents/              # Synthetic sample PDF documents
├── scripts/
│   └── seed_demo_users.py         # Demo user creation
├── tests/                          # Automated test suite
├── .env.example                    # Environment variable template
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

The example configuration also includes:

- `ALLOW_COMPANY_REGISTRATION` — controls whether public company registration is enabled.
- `MAX_DOCUMENTS_PER_ORGANIZATION` — maximum number of documents allowed per organization.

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

The script creates the demo roles and their associated users. It prompts for passwords interactively and stores only Argon2 password hashes.

The current demo users belong to the default FinCore Financial Services organization.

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

### 8. Test authentication and document management

Open Swagger UI:

```text
http://localhost:8000/docs
```

Use the following workflow:

1. Call `POST /api/v1/auth/login` with a demo user's email and password.
2. Copy the returned JWT access token.
3. Click **Authorize** in Swagger UI and provide the bearer token.
4. Use `POST /api/v1/documents/upload` to upload a PDF as an Admin.
5. Use `GET /api/v1/documents` to list documents belonging to that Admin's organization.
6. Use `DELETE /api/v1/documents/{document_id}` to delete one of the organization's documents.
7. Use `POST /api/v1/ask` to ask questions about accessible documents.

The upload endpoint accepts `multipart/form-data` with the following fields:

- `file` — PDF file.
- `title` — document title.
- `category` — document category.
- `allowed_roles` — one or more roles permitted to access the document.

The organization is determined from the authenticated Admin account. The client cannot select an organization ID for document upload.

### 9. Test question answering

Example request to `POST /api/v1/ask`:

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

### 10. Run tests locally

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

### 11. Stop the application

Stop the services:

```powershell
docker compose down
```

Database data and uploaded documents are persisted in Docker volumes and are not deleted when the services are stopped.

To remove the containers and persisted volumes:

```powershell
docker compose down -v
```

**Warning:** This permanently deletes the local database data and uploaded documents stored in the Compose volumes. Do not run this command unless you intentionally want to remove that data.

## Testing

The project uses Pytest for automated testing.

The current test suite contains **134 passing tests** and covers:

- PDF extraction and text chunking.
- Document ingestion and duplicate detection.
- Embedding generation and validation.
- Vector Search and cosine-distance ranking.
- Full-Text Search and relevance ranking.
- Hybrid Search and Reciprocal Rank Fusion.
- Organization-level retrieval isolation.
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
- Authenticated role and organization propagation to the RAG service.
- Organization registration and configuration.
- Organization-level document quotas.
- Admin user management and role assignment.
- Authenticated user profile retrieval.
- Temporary password enforcement and password change validation.
- Organization-scoped document upload.
- Document listing and Admin authorization.
- Document deletion and associated chunk removal.
- Cross-organization document access prevention.
- Database transaction rollback behavior.
- Successful and failed login event recording.
- Login event handling for unknown and inactive users.
- Failed-login rate limiting and normalized email handling.
- Expiration of failed login attempts outside the configured time window.

Ruff is used for linting and code formatting checks.

## Current Limitations

- This is a portfolio project and is not intended for production use.
- Only synthetic documents are used.
- PDF extraction currently relies on embedded text; scanned PDFs requiring OCR are not supported.
- Chunking currently uses character-based chunk sizes rather than token-based chunking.
- The insufficient-information response is triggered when retrieval returns no passages; a more advanced evidence-sufficiency mechanism is not implemented.
- Prompt instructions alone cannot guarantee that an LLM will never produce unsupported information.
- Organization isolation is implemented at the application and SQL query level; PostgreSQL Row-Level Security (RLS) is not enabled.
- Login rate limiting is based on email and database-recorded attempts. It does not yet include IP-based throttling or distributed locking for concurrent requests.
- If database deletion succeeds but filesystem deletion fails, the error is logged, but automatic retry and orphaned-file cleanup are not yet implemented.
- Retrieval quality and security evaluation metrics have not yet been implemented.
- The application requires a running local Ollama service for embedding generation and answer generation.
- The application currently exposes a FastAPI backend. A separate frontend has not yet been implemented.

## Roadmap

The following improvements are planned as future development work.

### MVP v0.1 — Remaining Work

- Minimal frontend using Next.js, React, TypeScript, Tailwind CSS, and shadcn/ui:
  - Login page.
  - Dashboard.
  - Chat interface connected to the RAG API.
  - Source and citation display.
  - Document listing and PDF upload.
  - Admin user and document management.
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
- Improved document lifecycle management and storage cleanup.
- More robust login throttling for concurrent requests and distributed deployments.
- Additional production-oriented security and operational improvements.

## License

This project is licensed under the MIT License. See the `LICENSE` file for details.