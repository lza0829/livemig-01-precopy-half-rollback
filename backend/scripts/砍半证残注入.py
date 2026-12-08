"""砍半证残注入：证写到一半被杀、残证留库；随后断电恢复必须能收口，禁止假可切。

用法（从 backend 目录）：
    python scripts/砍半证残注入.py --目录 /tmp/livemig-res
退出码 0 表示：注入后不可切、恢复后可切、导出四列齐。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


_开迁好 = r"""
from app.seed import 初始化库
初始化库()
from app import service
service.纳入客机()
a = service.开迁程(袋名="bag_pcut_ok")
service.预拷至上限(a["程号"])
print(a["程号"])
"""

_残注入 = r"""
import json
from app import service
a = service.rows(service.connect(), "SELECT 程号 FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
print(json.dumps(service.砍半(a[0]["程号"], 故障注入="半截证"), ensure_ascii=False))
"""

_恢复 = r"""
import json
from app import service
a = service.rows(service.connect(), "SELECT 程号 FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
print(json.dumps(service.断电恢复(a[0]["程号"]), ensure_ascii=False))
"""

_对拍 = r"""
import json
from app import service
from app.modules.round_ledger import 导出
con = service.connect()
print(json.dumps({"可切": service.可切(con)["可切"], "导出": 导出(con)}, ensure_ascii=False))
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--目录", default=None)
    参 = ap.parse_args()
    目录 = 参.目录 or os.path.join(os.path.dirname(__file__), ".证残注入")
    os.makedirs(目录, exist_ok=True)
    env = dict(os.environ, 数据目录=目录, 预置目录=str(BACKEND.parent / "fixtures"), PYTHONPATH=".")

    if _run(env, _开迁好) != 0:
        return 1
    _run(env, _残注入)

    注入后 = _json(_run_out(env, _对拍))
    恢 = _json(_run_out(env, _恢复))
    恢复后 = _json(_run_out(env, _对拍))
    导出 = 恢复后.get("导出") or []
    四列 = all(set(x) == {"程号", "轮次", "砍半世代", "证号"} for x in 导出)

    ok = (
        注入后.get("可切") is False
        and 恢.get("ok") is True
        and 恢复后.get("可切") is True
        and 四列
    )
    print(f"注入后可切={注入后.get('可切')} 恢复后可切={恢复后.get('可切')} 导出={导出}")
    return 0 if ok else 1


def _run(env, 脚本):
    return subprocess.run([sys.executable, "-c", 脚本], cwd=str(BACKEND), env=env, capture_output=True).returncode


def _run_out(env, 脚本):
    p = subprocess.run([sys.executable, "-c", 脚本], cwd=str(BACKEND), env=env, capture_output=True, text=True)
    return p.stdout.strip().splitlines()[-1] if p.stdout.strip() else "{}"


def _json(s):
    try:
        return json.loads(s)
    except Exception:
        return {}


if __name__ == "__main__":
    sys.exit(main())
