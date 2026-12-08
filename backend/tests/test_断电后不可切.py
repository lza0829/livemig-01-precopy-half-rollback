from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 工装 as G  # noqa: E402


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    G.备库(tmp_path, monkeypatch)


def test_断电后不可切():
    """预拷第三轮宿机掉电：末轮悬半截，砍半前不得留下可切轨迁程。"""
    c = G.客户()
    程号 = G.开迁破袋(c)

    # 断电前的现场：末轮悬着半截字节。
    总 = c.get("/api/总览").json()
    预 = [p for p in 总["预拷"] if p["程号"] == 程号]
    assert 预 and int(预[-1]["实写字节"]) < int(预[-1]["应收字节"])
    assert 预[-1]["态"] == "半截"

    # 五处同屏：无证可切灯禁亮，可切不得亮。
    闸 = c.get("/api/可切", params={"程号": 程号}).json()
    assert 闸["可切"] is False
    assert 闸["迁程眉可切灯"] is False
    assert 闸["原因"] == "预拷砍·无砍半证"

    # 无证强切必红。
    切 = c.post("/api/开窗切轨", json={"程号": 程号, "强制": True}).json()
    assert 切["ok"] is False
    assert 切["err"] == "预拷砍·无砍半证"

    # 不带砍半证，不能宣称可切。
    assert 总["迁成核"]["通过"] is False


def test_空席即错():
    """认领席多出空席：五位同屏缺一位即错，可切灯禁亮。"""
    c = G.客户()
    程号 = G.开迁好袋(c)
    h = c.post("/api/砍半", json={"程号": 程号, "故障注入": "空席"}).json()
    assert h["ok"]
    闸 = c.get("/api/可切", params={"程号": 程号}).json()
    assert 闸["认领空席"] >= 1
    assert 闸["可切"] is False
    assert 闸["迁程眉可切灯"] is False
    切 = c.post("/api/开窗切轨", json={"程号": 程号}).json()
    assert 切["ok"] is False


def test_双线程开迁对撞失败闭():
    """真双线程开迁对撞：只许一程落下，另一必失败闭。"""
    import threading

    from app import service

    c = G.客户()
    c.post("/api/纳入客机")
    结果 = []

    def 开():
        结果.append(service.开迁程(机号="机甲"))

    ts = [threading.Thread(target=开) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sum(1 for r in 结果 if r.get("ok")) == 1
    assert sum(1 for r in 结果 if not r.get("ok")) == 1
    con = service.connect()
    行 = service.rows(con, "SELECT 程号 FROM 迁程条 WHERE 机号='机甲'")
    con.close()
    assert len(行) == 1


def test_无证却程态可切整笔错():
    """库被写坏：程态已切轨却无砍半证 —— 断电恢复须整笔拉回预拷，禁留可切轨。"""
    from app import service

    c = G.客户()
    程号 = G.开迁好袋(c)
    con = service.connect()
    con.execute("UPDATE 迁程条 SET 态='切轨' WHERE 程号=?", (程号,))
    con.commit()
    con.close()

    恢 = c.post("/api/断电恢复", json={"程号": 程号}).json()
    assert 恢["ok"] and 恢["整笔错回滚"] == "预拷砍·无证可切·整笔回滚"
    assert 恢["可切"] is False
    总 = c.get("/api/总览").json()
    程 = next(x for x in 总["迁程"] if x["程号"] == 程号)
    assert 程["态"] == "预拷"
    assert [w for w in 总["切轨"] if w["程号"] == 程号] == []
