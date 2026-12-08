"""空桩 · cut_tx_rollback · 砍半同笔事务：流水、残席残窗、证一条不落。"""
from __future__ import annotations

from datetime import datetime

from app.db import begin_immediate


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def 砍半同笔(con, 程号: str, 证号: str | None = None, 故障注入: str | None = None) -> dict:
    """要么全撤（流水砍到砍半前、残席残窗清空、证落），要么整笔回滚。

    故障注入为 '半截证' / '先删后炸' 时故意在事务中失败，
    用于验证：同笔只撤一半、缺口单却已落 —— 一律按失败回滚。
    """
    begin_immediate(con)
    try:
        程 = con.execute("SELECT * FROM 迁程条 WHERE 程号=?", (程号,)).fetchone()
        if not 程:
            con.rollback()
            return {"ok": False, "err": "无此迁程"}
        账 = con.execute("SELECT * FROM 迁源账 WHERE 程号=?", (程号,)).fetchone()
        世 = int(账["砍半世代"]) if 账 else 0
        新世 = 世 + 1
        证 = 证号 or f"砍{程号}-{新世:02d}"
        末 = con.execute(
            "SELECT * FROM 预拷流水 WHERE 程号=? ORDER BY 轮次 DESC LIMIT 1", (程号,)
        ).fetchone()
        # 砍半证只认整成轮：末轮半截时轮次回砍半前，且末轮降为半截（整笔按半截态核）。
        轮 = int(末["轮次"]) if 末 else 0
        半截 = bool(末 and int(末["实写字节"] or 0) != int(末["应收字节"] or 0))
        if 半截 and 末 is not None:
            轮 = max(0, int(末["轮次"]) - 1)

        已 = con.execute("SELECT * FROM 砍半证 WHERE 证号=?", (证,)).fetchone()
        if 已:
            con.rollback()
            return {"ok": True, "程号": 程号, "证号": 证, "已存在": True}

        # 1) 砍半流水：只留砍半前整成轮，末轮之后一律作废。
        con.execute(
            "DELETE FROM 预拷流水 WHERE 程号=? AND 轮次 > ?", (程号, 轮)
        )
        con.execute("UPDATE 预拷流水 SET 态='整' WHERE 程号=? AND 态='半截'", (程号,))
        # 2) 清残：空席、残窗、缺口悬账。
        con.execute("DELETE FROM 认领席 WHERE 程号=? AND 态 IN ('空','悬')", (程号,))
        con.execute("DELETE FROM 切轨窗 WHERE 程号=? AND 态 != '合'", (程号,))
        con.execute("DELETE FROM 预拷缺口 WHERE 程号=? AND 态='悬'", (程号,))
        # 3) 落证。
        con.execute(
            "INSERT INTO 砍半证(证号,程号,轮次,砍半世代,态,源宿,目标宿) VALUES (?,?,?,?,?,?,?)",
            (证, 程号, int(轮), 新世, "半截" if 半截 else "待切", 程["源宿"], 程["对端宿"]),
        )
        con.execute("UPDATE 迁源账 SET 砍半世代=? WHERE 程号=?", (新世, 程号))
        # 证落且末轮整：程态进可切轨的 '追赶'；半截则留在 '预拷' 等收口。
        if not 半截:
            con.execute("UPDATE 迁程条 SET 态='追赶' WHERE 程号=? AND 态 IN ('预拷','追赶')", (程号,))
        con.execute(
            "INSERT OR REPLACE INTO 元(键,值) VALUES (?,?)",
            (f"砍半世代_{程['机号']}", str(新世)),
        )

        if 故障注入 == "先删后炸":
            # 流水已删一半、证未落 —— 事务必须整笔回滚。
            con.rollback()
            return {"ok": False, "err": "预拷砍·同笔半撤", "注入": 故障注入}
        if 故障注入 == "半截证":
            # 证只写半个：证号空、轮次 0 —— 落库侧仍要归零。
            con.execute(
                "UPDATE 砍半证 SET 证号='', 轮次=0, 态='残' WHERE 证号=?", (证,)
            )
        if 故障注入 == "空席":
            # 抛出一张空席：五位同屏里认领席位即错，可切灯不得亮。
            n = con.execute("SELECT COUNT(*) AS c FROM 认领席").fetchone()["c"] + 1
            con.execute(
                "INSERT INTO 认领席(席号,程号,对端卷号,态) VALUES (?,?,?,?)",
                (f"席{n:03d}", 程号, f"悬-{程号}", "空"),
            )
        # 落库写到一半杀掉进程：未提交事务由 SQLite 回滚，禁止假可切。
        import os

        if os.environ.get("杀于砍半"):
            os._exit(137)
        con.commit()
    except Exception as e:  # noqa: BLE001
        con.rollback()
        return {"ok": False, "err": f"预拷砍·同笔异常：{e}"}
    return {"ok": True, "程号": 程号, "证号": 证, "轮次": int(轮), "砍半世代": 新世,
            "半截": 半截, "证据": "半截" if 半截 else "待切"}


def 清残(con, 程号: str) -> dict:
    """半写清残：抹平半截流水、空席残窗，但砍半世代要能翻可翻。"""
    begin_immediate(con)
    try:
        账 = con.execute("SELECT * FROM 迁源账 WHERE 程号=?", (程号,)).fetchone()
        世 = int(账["砍半世代"]) if 账 else 0
        con.execute("UPDATE 预拷流水 SET 实写字节=应收字节, 态='整' WHERE 程号=? AND 态='半截'", (程号,))
        con.execute("DELETE FROM 认领席 WHERE 程号=? AND 态 IN ('空','悬')", (程号,))
        con.execute("DELETE FROM 切轨窗 WHERE 程号=? AND 态 != '合'", (程号,))
        con.execute(
            "INSERT INTO 恢复痕迹(痕号,程号,轮次,方式) VALUES (?,?,?,?)",
            (f"清{程号}-{世}", 程号,
             con.execute("SELECT MAX(轮次) AS m FROM 预拷流水 WHERE 程号=?", (程号,)).fetchone()["m"] or 0,
             "清残"),
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        pass
    return {"ok": True, "程号": 程号, "砍半世代": 世}


def 半截证收口(con, 程号: str, 证号: str | None = None) -> dict:
    """半写清残后砍半世代仍可翻：把半截证按当前世代重签为整证，证号不被邻程改写。"""
    begin_immediate(con)
    try:
        坏 = con.execute(
            "SELECT * FROM 砍半证 WHERE 程号=? ORDER BY 砍半世代 DESC, 证号 DESC LIMIT 1", (程号,)
        ).fetchone()
        if not 坏:
            con.rollback()
            return {"ok": True, "无需收口": True}
        # 半截/残证：证号空、轮次非正、态坏，一律视为待收口。
        有效 = bool(
            坏["证号"] and int(坏["轮次"] or 0) > 0 and 坏["态"] in ("待切", "已切")
        )
        if 有效:
            con.rollback()
            return {"ok": True, "无需收口": True}
        末 = con.execute(
            "SELECT * FROM 预拷流水 WHERE 程号=? ORDER BY 轮次 DESC LIMIT 1", (程号,)
        ).fetchone()
        if not 末 or int(末["实写字节"] or 0) != int(末["应收字节"] or 0):
            con.rollback()
            return {"ok": False, "err": "末轮仍半截，不可收口"}
        新证 = 证号 or f"砍{程号}-{int(坏['砍半世代']) + 1:02d}"
        # 旧半截证作废（证号空时按 rowid 定位），新证按当前世代重签。
        旧态 = "坏" if (坏["态"] == "残" or not 坏["证号"]) else "已砍"
        con.execute(
            "UPDATE 砍半证 SET 态=?, 证号=? WHERE 程号=? AND 砍半世代=?",
            (旧态, 坏["证号"] or f"残{程号}-{int(坏['砍半世代'])}", 程号, int(坏["砍半世代"])),
        )
        con.execute(
            "INSERT INTO 砍半证(证号,程号,轮次,砍半世代,态,源宿,目标宿) VALUES (?,?,?,?,?,?,?)",
            (新证, 程号, int(末["轮次"]), int(坏["砍半世代"]) + 1, "待切", 坏["源宿"], 坏["目标宿"]),
        )
        机 = con.execute("SELECT 机号 FROM 迁程条 WHERE 程号=?", (程号,)).fetchone()
        if 机:
            con.execute(
                "INSERT OR REPLACE INTO 元(键,值) VALUES (?,?)",
                (f"砍半世代_{机['机号']}", str(int(坏["砍半世代"]) + 1)),
            )
        con.execute(
            "UPDATE 迁源账 SET 砍半世代=? WHERE 程号=?", (int(坏["砍半世代"]) + 1, 程号)
        )
        con.execute("UPDATE 迁程条 SET 态='追赶' WHERE 程号=? AND 态 IN ('预拷','追赶')", (程号,))
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {"ok": True, "程号": 程号, "新证": 新证, "砍半世代": int(坏["砍半世代"]) + 1}
