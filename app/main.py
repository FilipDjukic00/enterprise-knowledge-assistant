from fastapi import FastAPI

app = FastAPI(
    title="Enterprise Knowledge Assistant",
    description="Secure, permission-aware RAG over internal company documents.",
    version="0.1.0",
)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "Enterprise Knowledge Assistant API is running"}


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "healthy"}
