import os
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

# 获取 backend 目录路径
# __file__: backend/app/db/database.py
# parent: backend/app/db
# parent.parent: backend/app
# parent.parent.parent: backend
BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend
DATABASE_URL = f"sqlite:///{BASE_DIR / 'lifeos.db'}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def init_db():
    """
    初始化数据库。
    调用 Base.metadata.create_all 创建所有表（如果尚未存在）。
    即使当前没有模型，也会创建数据库文件。
    """
    # 确保数据库文件所在目录存在
    db_path = BASE_DIR / "lifeos.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # 创建所有表
    Base.metadata.create_all(bind=engine)
