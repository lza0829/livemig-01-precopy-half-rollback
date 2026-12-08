"""空桩 · round_ledger · 按程号导出末轮与迁移账末轮号。"""
from __future__ import annotations


def 末轮(con, 程号: str, 仅整成: bool = False) -> dict | None:
    """末轮 = 轮次最大的一行。

    仅整成=True 时只认 应收字节 == 实写字节 的整成轮；
    末轮悬着半截字节则返回 None（末轮号不可宣称已收口）。
    """
    sql = "SELECT * FROM 预拷流水 WHERE 程号=? ORDER BY 轮次 DESC LIMIT 1"
    行 = con.execute(sql, (程号,)).fetchone()
    末 = dict(行) if 行 else None
    if 仅整成 and 末 is not None and (
        int(末.get("应收字节") or 0) != int(末.get("实写字节") or 0)
        or 末.get("态") not in ("整", "收口")
    ):
        return None
    return 末


def 末轮号(con, 程号: str) -> int | None:
    r = 末轮(con, 程号)
    return int(r["轮次"]) if r else None


def 导出(con) -> list[dict]:
    """固定四列：程号、轮次、砍半世代、证号。末轮悬半截时轮次回落砍半前。"""
    行 = con.execute(
        """
        SELECT t.程号 AS 程号, t.态 AS _态,
               (SELECT 轮次 FROM 预拷流水 p WHERE p.程号=t.程号 ORDER BY 轮次 DESC LIMIT 1) AS _末轮,
               (SELECT MAX(轮次) FROM 预拷流水 p
                 WHERE p.程号=t.程号 AND p.应收字节 = p.实写字节 AND p.应收字节 > 0
                   AND p.态 IN ('整','收口')) AS _整末轮,
               (SELECT MAX(轮次) FROM 砍半证 c WHERE c.程号=t.程号) AS _证轮,
               (SELECT 砍半世代 FROM 砍半证 c WHERE c.程号=t.程号 ORDER BY 砍半世代 DESC LIMIT 1) AS 砍半世代,
               (SELECT 证号 FROM 砍半证 c WHERE c.程号=t.程号 ORDER BY 砍半世代 DESC LIMIT 1) AS 证号
        FROM 迁程条 t ORDER BY t.程号
        """
    ).fetchall()
    out = []
    for r in 行:
        末 = r["_整末轮"] if r["_整末轮"] is not None else r["_末轮"]
        证轮 = r["_证轮"]
        # 砍半在末轮之内且末轮半截：轮次必须回砍半前（≤ 证轮），不得虚报。
        if 证轮 is not None and 末 is not None and 末 > 证轮 and r["_整末轮"] is None:
            末 = 证轮
        out.append(
            {
                "程号": r["程号"],
                "轮次": int(末) if 末 is not None else 0,
                "砍半世代": int(r["砍半世代"] or 0),
                "证号": r["证号"] or "",
            }
        )
    return out
