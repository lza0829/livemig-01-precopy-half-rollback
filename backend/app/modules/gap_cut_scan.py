"""空桩 · gap_cut_scan · 缺口账补记再扫：末轮悬半截 → 补记缺口 → 再扫归整。"""
from __future__ import annotations

from app.db import begin_immediate


def 缺口补记(con, 程号: str) -> dict:
    """把末轮半截的欠字节补记为缺口单。缺口单一旦落，轮次必须仍是末轮（不得前跳）。"""
    begin_immediate(con)
    try:
        末 = con.execute(
            "SELECT * FROM 预拷流水 WHERE 程号=? ORDER BY 轮次 DESC LIMIT 1", (程号,)
        ).fetchone()
        if not 末:
            con.rollback()
            return {"ok": False, "err": "无预拷流水"}
        应收 = int(末["应收字节"] or 0)
        实写 = int(末["实写字节"] or 0)
        if 应收 == 实写 and 末["态"] != "半截":
            con.rollback()
            return {"ok": True, "无需补记": True, "轮次": int(末["轮次"])}
        欠 = 应收 - 实写
        现有 = con.execute(
            "SELECT * FROM 预拷缺口 WHERE 程号=? AND 轮次=? AND 态='悬'",
            (程号, int(末["轮次"]))
        ).fetchone()
        if not 现有:
            n = con.execute("SELECT COUNT(*) AS c FROM 预拷缺口").fetchone()["c"] + 1
            con.execute(
                "INSERT INTO 预拷缺口(缺口号,程号,轮次,欠字节,态) VALUES (?,?,?,?,?)",
                (f"缺{n:03d}", 程号, int(末["轮次"]), 欠, "悬"),
            )
        con.commit()
    finally:
        pass
    return {"ok": True, "程号": 程号, "轮次": int(末["轮次"]), "欠字节": 欠, "态": "悬"}


def 缺口再扫(con, 程号: str) -> dict:
    """按缺口单补写：把欠字节补回末轮，缺口置平，轮次不前跳。"""
    begin_immediate(con)
    try:
        悬 = con.execute(
            "SELECT * FROM 预拷缺口 WHERE 程号=? AND 态='悬' ORDER BY 缺口号 DESC LIMIT 1", (程号,)
        ).fetchone()
        if not 悬:
            con.rollback()
            return {"ok": False, "err": "无悬缺口"}
        末 = con.execute(
            "SELECT * FROM 预拷流水 WHERE 程号=? AND 轮次=?",
            (程号, int(悬["轮次"]))
        ).fetchone()
        if not 末:
            con.rollback()
            return {"ok": False, "err": "缺口轮次无流水"}
        con.execute(
            "UPDATE 预拷流水 SET 实写字节=应收字节, 态='收口' WHERE 流水号=?",
            (末["流水号"],),
        )
        con.execute("UPDATE 预拷缺口 SET 态='平' WHERE 缺口号=?", (悬["缺口号"],))
        con.commit()
    finally:
        pass
    return {"ok": True, "程号": 程号, "轮次": int(悬["轮次"]), "缺口号": 悬["缺口号"], "态": "平"}
