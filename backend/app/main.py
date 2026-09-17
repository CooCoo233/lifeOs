from fastapi import FastAPI
from app.db.database import init_db
from app.models import User  # 导入User模型以确保它被注册到Base.metadata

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
