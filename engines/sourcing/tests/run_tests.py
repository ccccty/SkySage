"""pytest 缺失时的兜底运行器：

    python -m tests.run_tests

本机 venv 实测没有安装 pytest（也禁止 pip install），所以测试写成纯函数式
（test_*.py + 不依赖 fixture），装了 pytest 就能直接收集运行。
"""

from __future__ import annotations

import importlib
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    modules = sorted(path.stem for path in HERE.glob("test_*.py"))
    passed = 0
    failed: list[tuple[str, str]] = []
    for name in modules:
        module = importlib.import_module(f"tests.{name}")
        tests = sorted(attr for attr in dir(module) if attr.startswith("test_"))
        for attr in tests:
            func = getattr(module, attr)
            if not callable(func):
                continue
            try:
                func()
            except Exception:
                failed.append((f"{name}.{attr}", traceback.format_exc()))
                print(f"FAIL {name}.{attr}")
            else:
                passed += 1
                print(f"ok   {name}.{attr}")
    print("-" * 60)
    for label, tb in failed:
        print(f"\n=== {label} ===\n{tb}")
    print(f"{passed} passed, {len(failed)} failed, {passed + len(failed)} total")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
