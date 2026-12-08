from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from app.db import begin_immediate, connect, rows
from app.modules import precopy_half_gate as 闸
from app.modules.round_ledger import 末轮, 末轮号, 导出
from app.seed import 预置目录, 初始化库

错误码 = {
    "无证强切": "预拷砍·无砍半证",
    "对撞": "预拷砍·双开对撞",
    "同笔拧花": "预拷砍·轮次拧花",
    "已砍": "预拷砍·已砍不可切",
    "空席": "预拷砍·空席未清",
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def 落盘(程号: str, 轮: int, 应收: int, 实写: int, 断点: int | None = None) -> None:
    """进程被杀模拟：半截字节先落（外部子进程 os._exit），账目留在半截。"""
    import os

    if 断点 is not None and os.environ.get("杀于轮次") == str(断点):
        os._exit(137)


def _next(con, prefix: str, table: str, col: str) -> str:
    n = con.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"] + 1
    return f"{prefix}{n:03d}"


def _元(con, 键: str, 默认: str = "") -> str:
    r = con.execute("SELECT 值 FROM 元 WHERE 键=?", (键,)).fetchone()
    return r["值"] if r else 默认


def _置元(con, 键: str, 值: str) -> None:
    con.execute("INSERT OR REPLACE INTO 元(键,值) VALUES (?,?)", (键, str(值)))


def _征(con, 程号: str):
    """读砍半证；半截/缺号/坏态一律视为无证（归零语义）。"""
    r = con.execute("SELECT * FROM 砍半证 WHERE 程号=? ORDER BY 砍半世代 DESC LIMIT 1", (程号,)).fetchone()
    if not r:
        return None
    证 = dict(r)
    if not 证.get("证号") or 证.get("轮次") is None or int(证.get("轮次") or 0) <= 0:
        return None
    if 证.get("态") not in ("待切", "已切"):
        return None
    return 证


def _砍半世代存(con, 机号: str) -> int:
    try:
        return int(_元(con, f"砍半世代_{机号}", "0"))
    except ValueError:
        return 0


def 总览() -> dict:
    con = connect()
    out = {
        "客机": rows(con, "SELECT * FROM 客机档 ORDER BY 机号"),
        "迁程": rows(con, "SELECT * FROM 迁程条 ORDER BY 程号"),
        "预拷": rows(con, "SELECT * FROM 预拷流水 ORDER BY 流水号"),
        "脏页": rows(con, "SELECT * FROM 脏页环 ORDER BY 环号"),
        "切轨": rows(con, "SELECT * FROM 切轨窗 ORDER BY 窗号"),
        "认领": rows(con, "SELECT * FROM 认领席 ORDER BY 席号"),
        "页差": rows(con, "SELECT * FROM 页差帘 ORDER BY 帘号"),
        "迁源账": rows(con, "SELECT * FROM 迁源账 ORDER BY 程号"),
        "砍半证": rows(con, "SELECT * FROM 砍半证 ORDER BY 证号"),
        "缺口": rows(con, "SELECT * FROM 预拷缺口 ORDER BY 缺口号"),
        "旁听": rows(con, "SELECT * FROM 旁听簿 ORDER BY 序"),
        "料袋": rows(con, "SELECT * FROM 料袋 ORDER BY 袋名"),
        "可切": 可切(con) if rows(con, "SELECT 1 FROM 迁程条 LIMIT 1") else None,
        "空桩": [r["名"] for r in rows(con, "SELECT 名 FROM 空桩名录 ORDER BY 名")],
        "砍半世代存": {
            r["键"].replace("砍半世代_", ""): int(r["值"])
            for r in rows(con, "SELECT * FROM 元 WHERE 键 LIKE '砍半世代_%'")
        },
    }
    out["迁成核"] = 迁成核(con)
    con.close()
    return out


def 迁成核(con=None) -> dict:
    own = con is None
    if own:
        con = connect()
    程 = rows(con, "SELECT * FROM 迁程条 WHERE 态 IN ('成','认领','切轨','追赶','预拷') ORDER BY 程号 DESC LIMIT 1")
    if not 程:
        程 = rows(con, "SELECT * FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
    if not 程:
        out = {"通过": False, "原因": "无迁程", "预拷已入": False, "追赶收敛": False, "切轨已合": False, "对端已起": False}
        if own:
            con.close()
        return out
    程号 = 程[0]["程号"]
    预拷已入 = bool(rows(con, "SELECT 1 FROM 预拷流水 WHERE 程号=?", (程号,)))
    环 = rows(con, "SELECT * FROM 脏页环 WHERE 程号=? ORDER BY 迭代 DESC LIMIT 1", (程号,))
    追赶收敛 = bool(环 and 环[0]["收敛"] == "是")
    窗 = rows(con, "SELECT * FROM 切轨窗 WHERE 程号=? ORDER BY 窗号 DESC LIMIT 1", (程号,))
    切轨已合 = bool(窗 and 窗[0]["态"] == "合")
    席 = rows(con, "SELECT * FROM 认领席 WHERE 程号=? ORDER BY 席号 DESC LIMIT 1", (程号,))
    对端已起 = bool(席 and 席[0]["态"] == "起")
    证 = _征(con, 程号)
    证有 = bool(证 and 证.get("证号"))
    轮 = 末轮(con, 程号)
    末号 = int(轮["轮次"]) if 轮 else None
    # 程号与轮次对得上：证轮不得越过末轮，末轮半截则证轮须回砍半前。
    证轮 = int(证["轮次"]) if (证 and 证.get("轮次") is not None) else None
    轮证对得上 = not (证轮 is not None and 末号 is not None and 证轮 > 末号)
    通过 = 预拷已入 and 追赶收敛 and 切轨已合 and 对端已起
    out = {
        "通过": 通过,
        "程号": 程号,
        "预拷已入": 预拷已入,
        "追赶收敛": 追赶收敛,
        "切轨已合": 切轨已合,
        "对端已起": 对端已起,
        "砍半证有": 证有,
        "末轮号": 末号,
        "轮证对得上": 轮证对得上,
        "原因": "" if 通过 else "迁程未齐：需预拷→收敛→切轨合→对端起",
    }
    if own:
        con.close()
    return out


def 可切(con=None, 程号: str | None = None) -> dict:
    """五处同屏对拍闸。缺一即不可切。"""
    own = con is None
    if own:
        con = connect()
    if not 程号:
        排 = rows(con, "SELECT 程号 FROM 迁程条 WHERE 态 NOT IN ('废') ORDER BY 程号 DESC LIMIT 1")
        if not 排:
            if own:
                con.close()
            return {"可切": False, "原因": "无迁程", "五处": {}}
        程号 = 排[0]["程号"]
    out = 闸.对拍(con, 程号)
    if own:
        con.close()
    return out


def 迁面卸净() -> dict:
    con = connect()
    for t in ("页差帘", "认领席", "切轨窗", "脏页环", "预拷流水", "迁程条", "客机档",
              "迁源账", "砍半证", "预拷缺口", "恢复痕迹", "机锁", "旁听簿"):
        con.execute(f"DELETE FROM {t}")
    gen = int(con.execute("SELECT 值 FROM 元 WHERE 键='迁面世代'").fetchone()["值"]) + 1
    con.execute("UPDATE 元 SET 值=? WHERE 键='迁面世代'", (str(gen),))
    con.commit()
    con.close()
    return {"ok": True, "迁面世代": gen}


def 纳入客机() -> dict:
    con = connect()
    if rows(con, "SELECT 1 FROM 客机档 LIMIT 1"):
        con.close()
        return {"ok": True, "msg": "客机已在档"}
    path = 预置目录() / "预置客机.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for g in data:
        con.execute(
            "INSERT INTO 客机档(机号,名文,内存页估,态) VALUES (?,?,?,?)",
            (g["机号"], g["名文"], int(g["内存页估"]), "闲"),
        )
    con.commit()
    con.close()
    return {"ok": True, "纳入": len(data)}


def _袋(con, 袋名: str | None) -> dict:
    袋名 = 袋名 or _元(con, "当前料袋", "bag_pcut_ok")
    r = con.execute("SELECT * FROM 料袋 WHERE 袋名=?", (袋名,)).fetchone()
    if not r:
        return {"袋名": "默认", "源宿": "宿甲", "目标宿": "宿乙", "轮次上限": 3, "写中断点": 3}
    return dict(r)


def 开迁程(机号: str = "机甲", 源宿: str | None = None, 对端宿: str | None = None,
           袋名: str | None = None, 轮次上限: int | None = None, 旁听: bool = False) -> dict:
    con = connect()
    try:
        begin_immediate(con)
        g = rows(con, "SELECT * FROM 客机档 WHERE 机号=?", (机号,))
        if not g:
            con.rollback()
            return {"ok": False, "err": "无此客机"}
        袋 = _袋(con, 袋名)
        源 = 源宿 or 袋["源宿"]
        对 = 对端宿 or 袋["目标宿"]
        上限 = int(轮次上限 or 袋["轮次上限"])
        if g[0]["态"] == "迁中":
            con.rollback()
            return {"ok": False, "err": "客机已在迁中"}
        活 = rows(con, "SELECT * FROM 迁程条 WHERE 机号=? AND 态 NOT IN ('成','废')", (机号,))
        if 活:
            con.rollback()
            return {"ok": False, "err": "同机已有未完迁程"}
        锁 = con.execute("SELECT * FROM 机锁 WHERE 机号=?", (机号,)).fetchone()
        if 锁:
            持 = rows(con, "SELECT 态 FROM 迁程条 WHERE 程号=?", (锁["程号"]))
            if 持 and 持[0]["态"] not in ("成", "废"):
                con.rollback()
                return {"ok": False, "err": 错误码["对撞"], "程号": 锁["程号"]}
        程号 = _next(con, "程", "迁程条", "程号")
        页 = int(g[0]["内存页估"])
        世代 = _砍半世代存(con, 机号)
        con.execute(
            "INSERT INTO 迁程条(程号,机号,源宿,对端宿,世代,态) VALUES (?,?,?,?,1,?)",
            (程号, 机号, 源, 对, "预拷"),
        )
        con.execute("UPDATE 客机档 SET 态='迁中' WHERE 机号=?", (机号,))
        con.execute(
            "INSERT OR REPLACE INTO 机锁(机号,程号,时刻) VALUES (?,?,?)",
            (机号, 程号, _now()),
        )
        # 开迁与首轮同笔：首轮是整成基线，砍半前已写满。
        con.execute(
            "INSERT INTO 预拷流水(流水号,程号,轮次,页数,字节估,应收字节,实写字节,态,砍半世代) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (_next(con, "流", "预拷流水", "流水号"), 程号, 1, 页, 页 * 4096,
             页 * 4096, 页 * 4096, "整", 世代),
        )
        con.execute(
            "INSERT INTO 迁源账(程号,机号,源宿,目标宿,轮次上限,写中断点,砍半世代,袋名) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (程号, 机号, 源, 对, 上限, int(袋["写中断点"]), 世代, 袋["袋名"]),
        )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "程号": 程号, "流水号": f"首轮@{程号}", "轮次上限": 上限, "砍半世代": 世代}


def 预拷一轮(程号: str | None = None, 带中断: bool | None = None,
             欠字节: int | None = None, 写中断点: int | None = None) -> dict:
    """推进一轮预拷。命中写中断点则落半截（真断电半写）。"""
    con = connect()
    try:
        begin_immediate(con)
        if not 程号:
            活 = rows(con, "SELECT * FROM 迁程条 WHERE 态 IN ('预拷','追赶') ORDER BY 程号 DESC LIMIT 1")
            if not 活:
                con.rollback()
                return {"ok": False, "err": "无预拷中的迁程"}
            程号 = 活[0]["程号"]
        程 = rows(con, "SELECT * FROM 迁程条 WHERE 程号=?", (程号,))
        if not 程 or 程[0]["态"] not in ("预拷", "追赶"):
            con.rollback()
            return {"ok": False, "err": "迁程不可预拷"}
        账 = rows(con, "SELECT * FROM 迁源账 WHERE 程号=?", (程号,))
        中断点 = int(账[0]["写中断点"]) if 账 else 3
        页 = int(rows(con, "SELECT 页数 FROM 预拷流水 WHERE 程号=? ORDER BY 轮次 DESC LIMIT 1", (程号,))[0]["页数"])
        末 = 末轮(con, 程号)
        if 末 and int(末.get("应收字节") or 0) != int(末.get("实写字节") or 0):
            con.rollback()
            return {"ok": False, "err": "预拷半截未回滚", "待收口": 程号}
        轮 = (int(末["轮次"]) if 末 else 0) + 1
        应收 = 页 * 4096
        真断 = bool(带中断) if 带中断 is not None else (轮 == 中断点)
        实写 = 应收
        断点 = 中断点
        if 真断:
            欠 = int(欠字节) if 欠字节 is not None else max(1, min(应收 // 3, 1300))
            实写 = max(0, 应收 - 欠)
        态 = "半截" if 实写 < 应收 else "整"
        流水 = _next(con, "流", "预拷流水", "流水号")
        con.execute(
            "INSERT INTO 预拷流水(流水号,程号,轮次,页数,字节估,应收字节,实写字节,态,砍半世代) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (流水, 程号, 轮, 页, 应收, 应收, 实写, 态,
             int(账[0]["砍半世代"]) if 账 else 0),
        )
        con.execute("UPDATE 迁程条 SET 态='预拷' WHERE 程号=?", (程号,))
        con.commit()
        # 半截字节先落账、后死：断电后末轮悬着半截字节。
        落盘(程号, 轮, 应收, 实写, 断点=中断点 if 真断 else None)
    finally:
        con.close()
    return {"ok": True, "程号": 程号, "流水号": 流水, "轮次": 轮, "应收字节": 应收,
            "实写字节": 实写, "态": 态, "末轮整成": 态 == "整", "写中断点": 中断点}


def _末轮号(con, 程号: str) -> int | None:
    r = con.execute("SELECT MAX(轮次) AS m FROM 预拷流水 WHERE 程号=?", (程号,)).fetchone()
    return int(r["m"]) if r and r["m"] is not None else None


def 预拷至上限(程号: str | None = None) -> dict:
    """把预拷推满轮次上限，末轮须整成。满后程态'追赶'（可切态）。"""
    if not 程号:
        活 = rows(connect(), "SELECT * FROM 迁程条 WHERE 态 IN ('预拷','追赶') ORDER BY 程号 DESC LIMIT 1")
        程号 = 活[0]["程号"] if 活 else None
    最后一 = None
    for _ in range(12):
        con = connect()
        上限 = _上限(con, 程号)
        本末 = _末轮号(con, 程号)
        现 = con.execute("SELECT 态 FROM 迁程条 WHERE 程号=?", (程号,)).fetchone()
        con.close()
        if 现 and 现["态"] == "追赶":
            break
        if 本末 is not None and 本末 >= 上限:
            break
        r = 预拷一轮(程号)
        if not r.get("ok"):
            return r
        最后一 = r
    con = connect()
    真末 = 末轮(con, 程号)
    if 真末 is None or int(真末.get("应收字节") or 0) != int(真末.get("实写字节") or 0):
        con.close()
        return {"ok": False, "err": "预拷砍·末轮半截", "程号": 程号}
    con.execute("UPDATE 迁程条 SET 态='追赶' WHERE 程号=?", (程号,))
    con.commit()
    末 = 末轮(con, 程号)
    con.close()
    return {"ok": True, "程号": 程号, "末轮": 末, "轮次上限": 上限}


def _上限(con, 程号: str) -> int:
    r = con.execute("SELECT 轮次上限 FROM 迁源账 WHERE 程号=?", (程号,)).fetchone()
    return int(r["轮次上限"]) if r else 3



def 砍半(程号: str | None = None, 证号: str | None = None,
         故障注入: str | None = None, 旁听: bool = False) -> dict:
    """同笔事务：先砍半流水、清残席残窗，再落砍半证。任一失败全回滚。"""
    from app.modules.cut_tx_rollback import 砍半同笔

    con = connect()
    try:
        if not 程号:
            活 = rows(con, "SELECT * FROM 迁程条 WHERE 态 IN ('预拷','追赶','切轨') ORDER BY 程号 DESC LIMIT 1")
            if not 活:
                return {"ok": False, "err": "无迁程可砍半"}
            程号 = 活[0]["程号"]
        r = 砍半同笔(con, 程号, 证号, 故障注入)
        if r.get("ok") and not 旁听:
            旁听记(程号, "砍半", r.get("证号"))
        return r
    finally:
        con.close()


def 砍半证查询(程号: str | None = None) -> dict:
    con = connect()
    try:
        if not 程号:
            排 = rows(con, "SELECT 程号 FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
            程号 = 排[0]["程号"] if 排 else None
        if not 程号:
            return {"ok": False, "err": "无迁程"}
        证 = _征(con, 程号)
        if not 证:
            return {"ok": False, "err": 错误码["无证强切"], "程号": 程号, "证": None}
        return {"ok": True, "程号": 程号, "证": 证, "可切": 可切(con, 程号)["可切"]}
    finally:
        con.close()


def 断电恢复(程号: str | None = None, 故障注入: str | None = None) -> dict:
    """断电重启账：末轮半截按缺口账补记再扫；无证却程态可切整笔错 → 回滚到预拷。"""
    from app.modules.gap_cut_scan import 缺口补记, 缺口再扫

    con = connect()
    try:
        if not 程号:
            排 = rows(con, "SELECT 程号 FROM 迁程条 WHERE 态 NOT IN ('成','废') ORDER BY 程号 DESC LIMIT 1")
            程号 = 排[0]["程号"] if 排 else None
        if not 程号:
            return {"ok": False, "err": "无迁程"}
        末 = 末轮(con, 程号)
        补 = 记 = None
        if 末 is not None and int(末.get("应收字节") or 0) != int(末.get("实写字节") or 0):
            补 = 缺口补记(con, 程号)
            记 = 缺口再扫(con, 程号)
        # 半截证收口：证落半截、末轮已补平，则按当前砍半世代重签一张整证。
        con2 = connect()
        try:
            from app.modules.cut_tx_rollback import 半截证收口

            收 = 半截证收口(con2, 程号)
        finally:
            con2.close()
        证 = _征(con, 程号)
        排 = rows(con, "SELECT * FROM 迁程条 WHERE 程号=?", (程号,))[0]
        错 = None
        if 证 is None and 排["态"] in ("切轨", "成"):
            # 无证却程态可切：整笔错，拉回预拷，禁止假可切。
            # 砍半未落证即无效，切轨窗与认领席一并撤掉，不得留下可切轨迁程。
            con.execute("BEGIN IMMEDIATE")
            con.execute("UPDATE 迁程条 SET 态='预拷' WHERE 程号=?", (程号,))
            con.execute("DELETE FROM 切轨窗 WHERE 程号=?", (程号,))
            con.execute("DELETE FROM 认领席 WHERE 程号=?", (程号,))
            con.execute(
                "UPDATE 客机档 SET 态='迁中' WHERE 机号=(SELECT 机号 FROM 迁程条 WHERE 程号=?)",
                (程号,),
            )
            con.commit()
            错 = "预拷砍·无证可切·整笔回滚"
        闸 = 可切(con, 程号)
        return {
            "ok": True, "程号": 程号, "补记": 补, "再扫": 记,
            "整笔错回滚": 错, "可切": 闸["可切"], "五处": 闸,
        }
    finally:
        con.close()


def 清残(程号: str | None = None) -> dict:
    from app.modules.cut_tx_rollback import 清残 as _清

    con = connect()
    try:
        if not 程号:
            排 = rows(con, "SELECT 程号 FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
            程号 = 排[0]["程号"] if 排 else None
        if not 程号:
            return {"ok": False, "err": "无迁程"}
        r = _清(con, 程号)
        return {"ok": True, **r}
    finally:
        con.close()


def 缺口补记(程号: str | None = None) -> dict:
    from app.modules.gap_cut_scan import 缺口补记 as _补

    con = connect()
    try:
        if not 程号:
            排 = rows(con, "SELECT 程号 FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
            程号 = 排[0]["程号"] if 排 else None
        if not 程号:
            return {"ok": False, "err": "无迁程"}
        return _补(con, 程号)
    finally:
        con.close()


def 缺口再扫(程号: str | None = None) -> dict:
    from app.modules.gap_cut_scan import 缺口再扫 as _扫

    con = connect()
    try:
        if not 程号:
            排 = rows(con, "SELECT 程号 FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
            程号 = 排[0]["程号"] if 排 else None
        if not 程号:
            return {"ok": False, "err": "无迁程"}
        return _扫(con, 程号)
    finally:
        con.close()


def 旁听记(程号: str | None, 动作: str, 说明: str | None = None) -> None:
    """旁听入口：只记簿，不推进迁程。"""
    con = connect()
    try:
        机号 = None
        if 程号:
            r = con.execute("SELECT 机号 FROM 迁程条 WHERE 程号=?", (程号,)).fetchone()
            机号 = r["机号"] if r else None
        con.execute(
            "INSERT INTO 旁听簿(机号,程号,动作,时刻) VALUES (?,?,?,?)",
            (机号, 程号, f"{动作}:{说明 or ''}", _now()),
        )
        con.commit()
    finally:
        con.close()


def 旁听开迁(机号: str = "机甲", 源宿: str | None = None, 对端宿: str | None = None,
             袋名: str | None = None) -> dict:
    """客机档旁听开迁入口：复用开迁，但在旁听簿记一笔，不改他程证号。"""
    r = 开迁程(机号, 源宿, 对端宿, 袋名, 旁听=True)
    if r.get("ok"):
        旁听记(r["程号"], "旁听开迁")
    return r




def 追赶一轮(程号: str | None = None) -> dict:
    con = connect()
    try:
        if not 程号:
            活 = rows(con, "SELECT * FROM 迁程条 WHERE 态 IN ('预拷','追赶') ORDER BY 程号 DESC LIMIT 1")
            if not 活:
                return {"ok": False, "err": "无追赶中的迁程"}
            程号 = 活[0]["程号"]
        程 = rows(con, "SELECT * FROM 迁程条 WHERE 程号=?", (程号,))
        if not 程 or 程[0]["态"] not in ("预拷", "追赶"):
            return {"ok": False, "err": "迁程不可追赶"}
        预 = 末轮(con, 程号)
        if not 预:
            return {"ok": False, "err": "无预拷不可追赶"}
        既有 = rows(con, "SELECT * FROM 脏页环 WHERE 程号=? ORDER BY 迭代 DESC LIMIT 1", (程号,))
        迭代 = (既有[0]["迭代"] + 1) if 既有 else 1
        基 = max(1, int(预["页数"]))
        脏 = max(0, 基 // (8 * 迭代))
        收敛 = "是" if 脏 <= max(1, 基 // 64) or 迭代 >= 3 else "否"
        con.execute(
            "INSERT INTO 脏页环(环号,程号,迭代,脏页数,收敛) VALUES (?,?,?,?,?)",
            (_next(con, "环", "脏页环", "环号"), 程号, 迭代, 脏, 收敛),
        )
        con.execute("UPDATE 迁程条 SET 态='追赶' WHERE 程号=?", (程号,))
        con.commit()
        环号 = con.execute(
            "SELECT 环号 FROM 脏页环 WHERE 程号=? ORDER BY 迭代 DESC LIMIT 1", (程号,)
        ).fetchone()["环号"]
    finally:
        con.close()
    return {"ok": True, "环号": 环号, "迭代": 迭代, "脏页数": 脏, "收敛": 收敛}


def 开窗切轨(程号: str | None = None, 强制: bool = False) -> dict:
    """切轨窗在无证时禁亮可切。五处同屏缺一即拒，强制也须有证。"""
    con = connect()
    try:
        if not 程号:
            活 = rows(con, "SELECT * FROM 迁程条 WHERE 态 IN ('追赶','切轨') ORDER BY 程号 DESC LIMIT 1")
            if not 活:
                return {"ok": False, "err": "无追赶中迁程"}
            程号 = 活[0]["程号"]
        闸 = 可切(con, 程号)
        if not _征(con, 程号):
            return {"ok": False, "err": 错误码["无证强切"], "可切": False, "五处": 闸}
        if not 闸["可切"] and not 强制:
            return {"ok": False, "err": 闸["原因"] or "可切闸未合", "可切": False, "五处": 闸}
        环 = rows(con, "SELECT * FROM 脏页环 WHERE 程号=? AND 收敛='是' ORDER BY 迭代 DESC LIMIT 1", (程号,))
        if not 环 and not 强制:
            return {"ok": False, "err": "脏页未收敛，拒切轨", "五处": 闸}
        begin_immediate(con)
        窗号 = _next(con, "窗", "切轨窗", "窗号")
        con.execute(
            "INSERT INTO 切轨窗(窗号,程号,停机毫秒,态) VALUES (?,?,?,?)",
            (窗号, 程号, 180, "合"),
        )
        con.execute("UPDATE 迁程条 SET 态='切轨' WHERE 程号=?", (程号,))
        con.execute(
            "UPDATE 客机档 SET 态='已切' WHERE 机号=(SELECT 机号 FROM 迁程条 WHERE 程号=?)",
            (程号,),
        )
        con.commit()
        return {"ok": True, "窗号": 窗号, "停机毫秒": 180, "强制": 强制, "可切": True, "五处": 闸}
    finally:
        con.close()


def 对端认领起卷(程号: str | None = None) -> dict:
    con = connect()
    try:
        if not 程号:
            活 = rows(con, "SELECT * FROM 迁程条 WHERE 态='切轨' ORDER BY 程号 DESC LIMIT 1")
            if not 活:
                return {"ok": False, "err": "无已切轨迁程"}
            程号 = 活[0]["程号"]
        窗 = rows(con, "SELECT * FROM 切轨窗 WHERE 程号=? AND 态='合'", (程号,))
        if not 窗:
            return {"ok": False, "err": "切轨窗未合"}
        证 = _征(con, 程号)
        if not 证:
            return {"ok": False, "err": 错误码["无证强切"]}
        末 = 末轮(con, 程号)
        排 = rows(con, "SELECT * FROM 迁程条 WHERE 程号=?", (程号,))[0]
        # 轮次与程态拧花：证轮越过末轮即为错。
        if 末 and int(证["轮次"]) > int(末["轮次"]):
            return {"ok": False, "err": 错误码["同笔拧花"], "证轮": int(证["轮次"]), "末轮": int(末["轮次"])}
        环 = rows(con, "SELECT * FROM 脏页环 WHERE 程号=? ORDER BY 迭代 DESC LIMIT 1", (程号,))[0]
        源页 = int(末["页数"])
        对端页 = 源页 - int(环["脏页数"])
        begin_immediate(con)
        席号 = _next(con, "席", "认领席", "席号")
        卷号 = f"卷-{排['对端宿']}-{程号}"
        con.execute(
            "INSERT INTO 认领席(席号,程号,对端卷号,态) VALUES (?,?,?,?)",
            (席号, 程号, 卷号, "起"),
        )
        帘号 = _next(con, "帘", "页差帘", "帘号")
        con.execute(
            "INSERT INTO 页差帘(帘号,程号,源页账,对端页账,差数) VALUES (?,?,?,?,?)",
            (帘号, 程号, 源页, 对端页, abs(源页 - 对端页)),
        )
        con.execute("UPDATE 迁程条 SET 态='成' WHERE 程号=?", (程号,))
        con.commit()
        核 = 迁成核(con)
        return {"ok": True, "席号": 席号, "对端卷号": 卷号, "帘号": 帘号, "迁成核": 核}
    finally:
        con.close()


def 零一主链() -> dict:
    迁面卸净()
    纳入客机()
    a = 开迁程()
    if not a.get("ok"):
        return a
    b = 预拷至上限(a["程号"])
    if not b.get("ok"):
        return b
    r = 追赶一轮(a["程号"])
    while r.get("ok") and r.get("收敛") != "是":
        r = 追赶一轮(a["程号"])
    if not r.get("ok"):
        return r
    # 开迁与砍半证同成败：无证不切。
    h = 砍半(a["程号"])
    if not h.get("ok"):
        return h
    c = 开窗切轨(a["程号"])
    if not c.get("ok"):
        return c
    d = 对端认领起卷(a["程号"])
    return {"ok": True, "开迁": a, "预拷": b, "砍半": h, "切轨": c, "认领": d,
            "迁成核": d.get("迁成核")}
