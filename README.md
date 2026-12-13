# Enterprise Knowledge Assistant

A secure, permission-aware RAG (Retrieval-Augmented Generation) application for answering
questions about internal company documents, with cited sources.

> **Status:** v0.1 (MVP) in development. Features below are planned, not yet implemented.

## Overview

Employees of a fictional financial company (FinCore Financial Services) ask questions about
internal policies and procedures. The system searches synthetic PDF documents, retrieves the
most relevant passages, and generates an answer with citations. Users only ever see content
they are authorized to access. If the documents do not contain enough evidence, the system
refuses to answer instead of guessing.

## Planned MVP (v0.1)

- PDF ingestion with page-level metadata
- Hybrid retrieval: PostgreSQL Full-Text Search + pgvector, merged with Reciprocal Rank Fusion
- Permission-aware retrieval (role-based filters applied in SQL)
- Cited answers and controlled refusal when evidence is insufficient
- JWT authentication with three demo roles
- Minimal Streamlit interface
- Evaluation with Hit@K, MRR, refusal accuracy and access-leakage tests

## Tech stack

Python 3.12, FastAPI, PostgreSQL 17 + pgvector, SQLAlchemy, Alembic, Ollama (Qwen3 4B,
BGE-M3), Streamlit, Pytest, Docker Compose.


## Setup

### Prerequisites

- Docker Desktop with Docker Compose
- Git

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

On Windows PowerShell, use:

```powershell
Copy-Item .env.example .env
```

Update the default values in `.env`, especially:

- `POSTGRES_PASSWORD`
- `JWT_SECRET`

Use strong, locally generated values. Never commit the `.env` file.

### 3. Start the application

Build the API image and start the services:

```bash
docker compose up -d --build
```

This starts:

- PostgreSQL 17 with the pgvector extension
- FastAPI backend

### 4. Verify the application

Check the running containers:

```bash
docker compose ps
```

Check the API health endpoint:

`http://localhost:8000/health`

Interactive API documentation is available at:

`http://localhost:8000/docs`

### 5. Stop the application

```bash
docker compose down
```

Database data is persisted in a Docker volume and is not deleted when the services are stopped.


## Limitations

This is a portfolio project. It uses only synthetic data and is not intended for production use.