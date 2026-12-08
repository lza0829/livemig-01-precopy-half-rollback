from __future__ import annotations

import os
import sqlite3
from pathlib import Path


def data_dir() -> Path:
    return Path(os.environ.get("数据目录", "data-smoke"))


def connect() -> sqlite3.Connection:
    data_dir().mkdir(parents=True, exist_ok=True)
    # 开迁对撞要能等到写锁而不是立刻报 "database is locked"；
    # 进程被杀时未提交事务由 SQLite 回滚，正是本机的砍半收口语义。
    con = sqlite3.connect(data_dir() / "livemig.db", timeout=30, isolation_level="DEFERRED")
    con.row_factory = sqlite3.Row
    return con


def begin_immediate(con: sqlite3.Connection) -> None:
    """开迁/落证用写锁事务：先拿锁再读，双线程对撞必有一方让路。"""
    con.execute("BEGIN IMMEDIATE")


def rows(con: sqlite3.Connection, sql: str, args=()) -> list[dict]:
    return [dict(r) for r in con.execute(sql, args).fetchall()]
