from sqlalchemy import Column, Integer, String, DateTime, func
from app.db.database import Base

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    nickname = Column(String(30), nullable=True)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    @property
    def display_name(self) -> str:
        """旧账号没有昵称时，使用账号名作为显示名。"""
        return self.nickname or self.username

    @property
    def nickname_identifier(self) -> str:
        """使用已保存用户的主键区分同名用户。"""
        if self.id is None:
            raise ValueError("用户尚未保存，不能生成昵称标识")
        return f"{self.display_name}#{self.id}"

    def __repr__(self):
        return f"<User(id={self.id}, username='{self.username}')>"
