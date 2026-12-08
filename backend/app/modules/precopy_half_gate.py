"""空桩 · precopy_half_gate · 五处对拍闸：缺一位不得宣称可切。"""
from __future__ import annotations

from pathlib import Path

四钉 = ("precopy_half_gate", "cut_tx_rollback", "gap_cut_scan", "round_ledger")

# 五位同屏对拍的固定位名：缺位即错。
五位 = ("预拷末轮", "迁程态", "认领空席", "迁程眉可切灯", "砍半证")

错误码_缺证 = "预拷砍·无砍半证"
错误码_缺钉 = "预拷砍·四钉缺位"
错误码_缺位 = "预拷砍·五处缺位"


def 钉盘() -> dict[str, bool]:
    """按文件系统核对四颗钉，避免 import 侧效应。"""
    here = Path(__file__).resolve().parent
    return {名: (here / f"{名}.py").exists() for 名 in 四钉}


def 四钉齐() -> bool:
    return all(钉盘().values())


def 对拍(con, 程号: str) -> dict:
    """五处同屏取数 + 可切判定。

    返回的 可切 只在这里亮：四钉齐、证在未砍、程态可切、
    末轮整成、无空席，五处缺一即灭。
    """
    from app.modules.round_ledger import 末轮

    钉 = 钉盘()
    末 = 末轮(con, 程号, 仅整成=True)
    排 = con.execute("SELECT * FROM 迁程条 WHERE 程号=?", (程号,)).fetchone()
    迁程态 = dict(排)["态"] if 排 else None
    席空 = _取席空(con, 程号)
    证 = _取证(con, 程号)
    # 半截证（证号空/轮次非正/态坏）按无证归零，禁止亮可切灯。
    证有效 = bool(
        证 is not None
        and 证.get("证号")
        and int(证.get("轮次") or 0) > 0
        and 证.get("态") in ("待切", "已切")
    )

    缺位 = []
    if 末 is None:
        缺位.append("预拷末轮")
    if 迁程态 is None:
        缺位.append("迁程态")
    if not 证有效:
        缺位.append("砍半证")

    证未砍 = bool(证有效 and 证.get("态") != "已砍")
    态可切 = 迁程态 in ("追赶", "切轨")
    末整 = bool(末 and int(末.get("应收字节") or 0) == int(末.get("实写字节") or 0))
    无空席 = 席空 == 0
    可切 = bool(all(钉.values()) and 证未砍 and 态可切 and 末整 and 无空席 and not 缺位)
    灯 = bool(证有效 and 证未砍 and 可切)

    if not all(钉.values()):
        缺位.append("四钉")
    原因 = ""
    if not 可切:
        if not all(钉.values()):
            原因 = 错误码_缺钉
        elif not 证有效:
            原因 = 错误码_缺证
        elif 证.get("态") == "已砍":
            原因 = "预拷砍·已砍半"
        elif not 末整:
            原因 = "预拷砍·末轮半截"
        elif 席空:
            原因 = "预拷砍·空席未清"
        elif not 态可切:
            原因 = "预拷砍·程态不可切"
        elif 缺位:
            原因 = 错误码_缺位

    return {
        "程号": 程号,
        "预拷末轮": 末,
        "迁程态": 迁程态,
        "认领空席": 席空,
        "迁程眉可切灯": 灯,
        "砍半证": 证,
        "四钉": 钉,
        "缺位": 缺位,
        "可切": 可切,
        "原因": 原因,
    }


def _取证(con, 程号: str):
    r = con.execute(
        "SELECT * FROM 砍半证 WHERE 程号=? ORDER BY 砍半世代 DESC, 证号 DESC LIMIT 1", (程号,)
    ).fetchone()
    return dict(r) if r else None


def _取席空(con, 程号: str) -> int:
    r = con.execute(
        "SELECT COUNT(*) AS c FROM 认领席 WHERE 程号=? AND 态='空'", (程号,)
    ).fetchone()
    return int(r["c"])
