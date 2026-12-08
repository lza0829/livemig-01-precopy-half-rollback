from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 工装 as G  # noqa: E402


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    G.备库(tmp_path, monkeypatch)


def _导出(c):
    文本 = c.get("/api/导出砍半世代").text
    行 = [x for x in 文本.strip().splitlines() if x]
    assert 行[0] == "程号,轮次,砍半世代,证号"
    return [dict(zip(["程号", "轮次", "砍半世代", "证号"], x.split(","))) for x in 行[1:]]


def test_砍半证半截归零():
    """砍半证半截注入：半截位须亮，末轮号回砍半前；断电恢复后按当前世代重签。"""
    c = G.客户()
    程号 = G.开迁破袋(c)

    # 半截证注入：证号空、轮次 0。
    h = c.post("/api/砍半", json={"程号": 程号, "故障注入": "半截证"}).json()
    assert h["ok"] and h["证据"] == "半截"
    assert h["轮次"] == 2  # 砍半前

    证 = c.get("/api/可切", params={"程号": 程号}).json()
    assert 证["可切"] is False
    assert 证["迁程眉可切灯"] is False

    # 导出：末轮号必须回砍半前，不得虚报半截轮。
    表 = _导出(c)
    row = next(x for x in 表 if x["程号"] == 程号)
    assert int(row["轮次"]) == 2

    # 半截归零：无有效证时不能切。
    切 = c.post("/api/开窗切轨", json={"程号": 程号, "强制": True}).json()
    assert 切["ok"] is False

    # 断电恢复走缺口补记再扫 → 半截证收口 → 当前世代重签，可切灯亮。
    恢 = c.post("/api/断电恢复", json={"程号": 程号}).json()
    assert 恢["ok"] and 恢["可切"] is True
    闸 = c.get("/api/可切", params={"程号": 程号}).json()
    assert 闸["迁程眉可切灯"] is True
    表2 = _导出(c)
    row2 = next(x for x in 表2 if x["程号"] == 程号)
    assert int(row2["砍半世代"]) >= 2
    assert row2["证号"].endswith("-02")


def test_进程写半被杀后不假可切(tmp_path):
    """真子进程：预拷第 3 轮写到一半被杀、落证写到一半被杀，账上禁止假可切。"""
    import subprocess
    import sys as _sys
    from pathlib import Path as _P

    BACKEND = _P(__file__).resolve().parents[1]
    脚本 = BACKEND / "scripts" / "预拷断电双杀.py"
    assert 脚本.exists()
    目录 = tmp_path / "断电"
    p = subprocess.run(
        [_sys.executable, str(脚本), "--目录", str(目录)],
        cwd=str(BACKEND), capture_output=True, text=True,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "可切=False" in p.stdout


def test_残证注入脚本(tmp_path):
    """残证注入脚本：注入后不可切、恢复后可切、四列导出齐。"""
    import subprocess
    import sys as _sys
    from pathlib import Path as _P

    BACKEND = _P(__file__).resolve().parents[1]
    脚本 = BACKEND / "scripts" / "砍半证残注入.py"
    assert 脚本.exists()
    p = subprocess.run(
        [_sys.executable, str(脚本), "--目录", str(tmp_path / "证残")],
        cwd=str(BACKEND), capture_output=True, text=True,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "注入后可切=False" in p.stdout
    assert "恢复后可切=True" in p.stdout
