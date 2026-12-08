from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 工装 as G  # noqa: E402


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    G.备库(tmp_path, monkeypatch)


def test_清残后再开绿():
    """交错半写清残后，新开一程须走到绿；旧程砍半世代仍可翻。"""
    c = G.客户()
    旧 = G.开迁破袋(c, 机号="机甲")

    # 半写清残：末轮补平、空席残窗清掉。
    清 = c.post("/api/清残", json={"程号": 旧}).json()
    assert 清["ok"]

    # 砍半世代仍可翻：清残后可再落证，世代前进。
    翻 = c.post("/api/砍半", json={"程号": 旧}).json()
    assert 翻["ok"] and 翻["砍半世代"] >= 1

    # 再开须绿：另一台客机走完整链。
    新 = G.开迁好袋(c, 机号="机乙")
    h = c.post("/api/砍半", json={"程号": 新}).json()
    assert h["ok"]
    c.post("/api/追赶一轮", json={"程号": 新})
    while True:
        r = c.post("/api/追赶一轮", json={"程号": 新}).json()
        if not r.get("ok") or r.get("收敛") == "是":
            break
    cut = c.post("/api/开窗切轨", json={"程号": 新}).json()
    assert cut["ok"], cut
    d = c.post("/api/对端认领起卷", json={"程号": 新}).json()
    assert d["ok"], d

    核 = c.get("/api/迁成核").json()
    assert 核["通过"] is True
    assert 核["砍半证有"] is True

    闸 = c.get("/api/可切", params={"程号": 旧}).json()
    assert 闸["迁程眉可切灯"] is True
