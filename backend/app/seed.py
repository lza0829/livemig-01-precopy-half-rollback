from __future__ import annotations

import json
import os
from pathlib import Path

from app.db import connect, data_dir

# 预拷流水在旧库里只有前五列；启动时补列，保证断电账目可落。
DDL = """
CREATE TABLE IF NOT EXISTS 元(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS 客机档(
  机号 TEXT PRIMARY KEY, 名文 TEXT, 内存页估 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 迁程条(
  程号 TEXT PRIMARY KEY, 机号 TEXT, 源宿 TEXT, 对端宿 TEXT, 世代 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 预拷流水(
  流水号 TEXT PRIMARY KEY, 程号 TEXT, 轮次 INTEGER, 页数 INTEGER, 字节估 INTEGER,
  应收字节 INTEGER, 实写字节 INTEGER, 态 TEXT, 砍半世代 INTEGER
);
CREATE TABLE IF NOT EXISTS 脏页环(
  环号 TEXT PRIMARY KEY, 程号 TEXT, 迭代 INTEGER, 脏页数 INTEGER, 收敛 TEXT
);
CREATE TABLE IF NOT EXISTS 切轨窗(
  窗号 TEXT PRIMARY KEY, 程号 TEXT, 停机毫秒 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 认领席(
  席号 TEXT PRIMARY KEY, 程号 TEXT, 对端卷号 TEXT, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 页差帘(
  帘号 TEXT PRIMARY KEY, 程号 TEXT, 源页账 INTEGER, 对端页账 INTEGER, 差数 INTEGER
);
CREATE TABLE IF NOT EXISTS 迁源账(
  程号 TEXT PRIMARY KEY, 机号 TEXT, 源宿 TEXT, 目标宿 TEXT,
  轮次上限 INTEGER, 写中断点 INTEGER, 砍半世代 INTEGER, 袋名 TEXT
);
CREATE TABLE IF NOT EXISTS 砍半证(
  证号 TEXT PRIMARY KEY, 程号 TEXT, 轮次 INTEGER, 砍半世代 INTEGER,
  态 TEXT, 源宿 TEXT, 目标宿 TEXT
);
CREATE TABLE IF NOT EXISTS 预拷缺口(
  缺口号 TEXT PRIMARY KEY, 程号 TEXT, 轮次 INTEGER, 欠字节 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 恢复痕迹(
  痕号 TEXT PRIMARY KEY, 程号 TEXT, 轮次 INTEGER, 方式 TEXT
);
CREATE TABLE IF NOT EXISTS 机锁(
  机号 TEXT PRIMARY KEY, 程号 TEXT, 时刻 TEXT
);
CREATE TABLE IF NOT EXISTS 旁听簿(
  序 INTEGER PRIMARY KEY AUTOINCREMENT, 机号 TEXT, 程号 TEXT, 动作 TEXT, 时刻 TEXT
);
CREATE TABLE IF NOT EXISTS 料袋(
  袋名 TEXT PRIMARY KEY, 源宿 TEXT, 目标宿 TEXT,
  轮次上限 INTEGER, 写中断点 INTEGER, 态 TEXT, 料名 TEXT
);
CREATE TABLE IF NOT EXISTS 空桩名录(名 TEXT PRIMARY KEY);
"""


def 预置目录() -> Path:
    return Path(os.environ.get("预置目录", str(Path(__file__).resolve().parents[2] / "fixtures")))


# 旧库补列：只加不改，幂等。
_补列清单 = {
    "预拷流水": {
        "应收字节": "INTEGER",
        "实写字节": "INTEGER",
        "态": "TEXT",
        "砍半世代": "INTEGER",
    },
    "料袋": {"料名": "TEXT"},
}


def _补列(con) -> None:
    for 表, 列 in _补列清单.items():
        try:
            现有 = {r["name"] for r in con.execute(f"PRAGMA table_info({表})").fetchall()}
        except Exception:
            continue
        for 名, 型 in 列.items():
            if 名 not in 现有:
                con.execute(f"ALTER TABLE {表} ADD COLUMN {名} {型}")


def _载入料袋(con) -> None:
    d = 预置目录()
    if not d.is_dir():
        return
    for p in sorted(d.glob("bag_pcut_*.json")):
        try:
            g = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        名 = str(g.get("袋名") or p.stem)
        料 = str(g.get("料名") or "")
        # 热切与顶格料名禁掺：带禁用词的料袋不得入册。
        if "热切" in 料 or "顶格" in 料:
            continue
        con.execute(
            "INSERT OR REPLACE INTO 料袋(袋名,源宿,目标宿,轮次上限,写中断点,态,料名) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                名,
                g.get("源宿", "宿甲"),
                g.get("目标宿", g.get("对端宿", "宿乙")),
                int(g.get("预拷轮次上限", g.get("轮次上限", 3))),
                int(g.get("写中断点", 3)),
                g.get("态", "候"),
                料,
            ),
        )


def 初始化库() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    con = connect()
    con.executescript(DDL)
    _补列(con)
    for name in [
        "预拷半截回滚", "同机幂等开迁", "双程争机互斥", "对端离线拒切", "跨宿架构禁迁",
        "迁程世代钉", "脏页顶格拒追", "追赶超时作废", "页账哈希核", "只读迁程禁改",
        "序轮空洞搁置", "忙点停机拒切", "邻机禁借页", "预拷半截收口", "维护冻迁写",
        "内存页容量钉", "封印拒开迁", "机迁卷位", "悬空对端收口", "预拷切轨热切",
        "入口宿钉闸", "同票迁核",
        # 断电砍半链的四颗钉：缺一不得宣称可切。
        "precopy_half_gate", "cut_tx_rollback", "gap_cut_scan", "round_ledger",
    ]:
        con.execute("INSERT OR IGNORE INTO 空桩名录(名) VALUES (?)", (name,))
    con.execute("INSERT OR IGNORE INTO 元(键,值) VALUES ('迁面世代','0')")
    _载入料袋(con)
    con.commit()
    con.close()
