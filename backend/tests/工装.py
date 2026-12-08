from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures"


def 备库(tmp_path, monkeypatch):
    """每个用例一份干净库 + 预置目录。"""
    monkeypatch.setenv("数据目录", str(tmp_path / "data"))
    monkeypatch.setenv("预置目录", str(FIXTURES))
    from app.seed import 初始化库

    初始化库()


def 客户():
    from fastapi.testclient import TestClient
    from app.main import app

    return TestClient(app)


def 开迁好袋(c, 机号="机甲"):
    """开迁 + 预拷满上限（好袋 bag_pcut_ok）→ 程态 预拷，末轮整成。"""
    r = c.post("/api/纳入客机")
    assert r.json()["ok"]
    a = c.post("/api/开迁程", json={"机号": 机号, "袋名": "bag_pcut_ok"})
    assert a.json()["ok"], a.json()
    程号 = a.json()["程号"]
    b = c.post("/api/预拷至上限", json={"程号": 程号})
    assert b.json()["ok"], b.json()
    return 程号


def 开迁破袋(c, 机号="机甲"):
    """开迁 + 预拷到写中断点（破袋 bag_pcut_torn）→ 末轮半截。"""
    r = c.post("/api/纳入客机")
    assert r.json()["ok"]
    a = c.post("/api/开迁程", json={"机号": 机号, "袋名": "bag_pcut_torn"})
    assert a.json()["ok"], a.json()
    程号 = a.json()["程号"]
    for _ in range(3):
        p = c.post("/api/预拷一轮", json={"程号": 程号})
        assert p.json()["ok"], p.json()
        if p.json()["态"] == "半截":
            break
    return 程号
