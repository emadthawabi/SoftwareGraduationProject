from fastapi import FastAPI

from app.api import auth, users

app = FastAPI(title="Legal Office API")

app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}
