from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 工装 as G  # noqa: E402


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    G.备库(tmp_path, monkeypatch)


def _证(c, 程号):
    pref = c.get("/api/总览").json()
    return next((x for x in pref["砍半证"] if x["程号"] == 程号), None)


def test_无证强切红():
    """无砍半证不得亮可切；邻机另开迁程时本程证号不得被改写。"""
    c = G.客户()
    甲 = G.开迁好袋(c, 机号="机甲")
    h = c.post("/api/砍半", json={"程号": 甲}).json()
    assert h["ok"] and h["证据"] == "待切"
    assert c.get("/api/可切", params={"程号": 甲}).json()["可切"] is True

    证前 = _证(c, 甲)
    assert 证前 and 证前["证号"]

    # 邻机另开一程：本程砍半证号与砍半世代均不得被改写。
    乙 = G.开迁好袋(c, 机号="机乙")
    assert c.post("/api/砍半", json={"程号": 乙}).json()["ok"]
    证后 = _证(c, 甲)
    assert 证后["证号"] == 证前["证号"]
    assert 证后["砍半世代"] == 证前["砍半世代"]

    # 另开一台（未落证）强切必红。
    c.post("/api/迁面卸净")
    c.post("/api/纳入客机")
    a = c.post("/api/开迁程", json={"机号": "机甲", "袋名": "bag_pcut_ok"}).json()
    assert a["ok"]
    新 = a["程号"]
    c.post("/api/预拷至上限", json={"程号": 新})
    切 = c.post("/api/开窗切轨", json={"程号": 新, "强制": True}).json()
    assert 切["ok"] is False
    assert 切["err"] == "预拷砍·无砍半证"
    assert c.get("/api/可切", params={"程号": 新}).json()["迁程眉可切灯"] is False
