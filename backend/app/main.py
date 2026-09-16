from fastapi import FastAPI
from app.db.database import init_db

app = FastAPI()

@app.on_event("startup")
def startup_event():
    init_db()

@app.get("/")
def read_root():
    return {"message": "Hello LifeOS"}

@app.get("/api/health")
def health():
    return {"status": "ok"}
