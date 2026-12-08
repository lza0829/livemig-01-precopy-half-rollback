"""预拷断电双杀：子进程开迁→预拷写到一半被杀；第二杀在落证写到一半被杀。

用法（从 backend 目录）：
    python scripts/预拷断电双杀.py --目录 /tmp/livemig-demo
退出码 0 表示两杀后账目仍不可切且末轮号回落。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent


def _run(env: dict, 脚本: str) -> int:
    return subprocess.run(
        [sys.executable, "-c", 脚本],
        cwd=str(BACKEND),
        env=env,
        capture_output=True,
    ).returncode


_开迁破袋 = r"""
import os
os.environ.setdefault("PYTHONPATH", ".")
from app.seed import 初始化库
初始化库()
from app import service
service.纳入客机()
a = service.开迁程(袋名="bag_pcut_torn")
print(a["程号"])
"""

_预拷到断 = r"""
import os
from app import service
a = service.rows(service.connect(), "SELECT 程号 FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
程号 = a[0]["程号"]
for _ in range(3):
    p = service.预拷一轮(程号)
    if p["态"] == "半截":
        break
print(程号)
"""

_落证到半 = r"""
from app import service
a = service.rows(service.connect(), "SELECT 程号 FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
service.砍半(a[0]["程号"])
"""

_读账 = r"""
import json
from app import service
from app.modules.round_ledger import 导出
con = service.connect()
print(json.dumps({
  "可切": service.可切(con)[ "可切" ],
  "导出": 导出(con),
}, ensure_ascii=False))
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--目录", default=None, help="数据目录（默认临时目录）")
    参 = ap.parse_args()
    目录 = 参.目录 or os.path.join(os.path.dirname(__file__), ".断电双杀")
    os.makedirs(目录, exist_ok=True)
    env = dict(os.environ)
    env["数据目录"] = 目录
    env["预置目录"] = str(BACKEND.parent / "fixtures")
    env["PYTHONPATH"] = "."

    rc1 = _run(env, _开迁破袋)
    if rc1 != 0:
        print(f"开迁失败 rc={rc1}", file=sys.stderr)
        return rc1
    # 真杀：第 3 轮写到一半 os._exit(137)。
    env杀 = dict(env)
    env杀["杀于轮次"] = "3"
    rc杀 = _run(env杀, _预拷到断)
    if _run(env, _读账) != 0:
        return 1

    # 第二杀：落证写到一半。
    env杀证 = dict(env)
    env杀证["杀于砍半"] = "1"
    rc证 = _run(env杀证, _落证到半)

    import json as _json

    读 = _json.loads(
        subprocess.run(
            [sys.executable, "-c", _读账], cwd=str(BACKEND), env=env,
            capture_output=True, text=True,
        ).stdout.strip().splitlines()[-1]
    )
    真可切 = 读.get("可切")
    末 = 读.get("导出", [{}])[-1].get("轮次") if 读.get("导出") else None
    print(f"第一杀 rc={rc杀} 第二杀 rc={rc证} 可切={真可切} 末轮={末}")
    ok = (rc证 != 0 or rc杀 != 0) and 真可切 is False and int(末 or 0) <= 2
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
