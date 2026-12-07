"""数据库引擎与会话工厂。

连接串只从环境变量 DATABASE_URL 读取，仓库与文档里不出现具体地址和口令。
"""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(database_url: str) -> Engine:
    """按连接串创建引擎（开启预检 ping，避免长连接被中间件断开）。"""
    if not database_url:
        raise RuntimeError("缺少 DATABASE_URL 环境变量")
    return create_engine(database_url, future=True, pool_pre_ping=True, pool_size=5, max_overflow=5)


def make_session_factory(engine: Engine) -> "sessionmaker[Session]":
    """构造会话工厂。"""
    return sessionmaker(bind=engine, expire_on_commit=False, future=True, autoflush=False)


def session_scope(factory: "sessionmaker[Session]") -> Iterator[Session]:
    """会话上下文：正常提交，异常回滚。"""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
