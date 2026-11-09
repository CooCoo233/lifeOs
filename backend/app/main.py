from fastapi import FastAPI
from app import models  # 导入模型以注册所有表
from app.db.database import init_db
from app.routers import auth, habits, plans

app = FastAPI()
app.include_router(auth.router)
app.include_router(habits.router)
app.include_router(plans.router)

@app.on_event("startup")
def startup_event():
    init_db()

@app.get("/")
def read_root():
    return {"message": "Hello LifeOS"}

@app.get("/api/health")
def health():
    return {"status": "ok"}
