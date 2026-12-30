"""把 backend/app 同步到 cloud-functions/backend/app，供 EdgeOne Python 云函数打包。

EdgeOne Pages Python 运行时只自动复制 cloud-functions/ 目录内的辅助模块与入口；
backend/app 位于 cloud-functions 之外，不能依赖构建产物中保留仓库目录。本脚本生成
一份与 backend/app 完全一致的部署镜像（排除 __pycache__ / .pyc / 临时文件），
配合 cloud-functions/[[default]].py 与 edgeone.json 的 includeFiles 使用。

用法（仓库根目录）：
    python scripts/sync_edgeone_backend.py
    python scripts/sync_edgeone_backend.py --check   # 只校验是否同步，不写文件

修改 backend/app 后请重新运行本脚本并提交镜像；backend 测试会校验镜像一致性。
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE = REPO_ROOT / "backend" / "app"
TARGET = REPO_ROOT / "cloud-functions" / "backend" / "app"
IGNORED_DIR_NAMES = {"__pycache__", ".pytest_cache"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}


def _iter_source_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(SOURCE.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(SOURCE)
        if any(part in IGNORED_DIR_NAMES for part in rel.parts):
            continue
        if path.suffix.lower() in IGNORED_SUFFIXES:
            continue
        files.append(rel)
    return files


def sync(check_only: bool = False) -> int:
    if not SOURCE.is_dir():
        raise SystemExit(f"源目录不存在：{SOURCE}")
    expected = _iter_source_files()
    expected_set = set(expected)
    problems: list[str] = []
    if TARGET.is_dir():
        actual = {
            p.relative_to(TARGET)
            for p in TARGET.rglob("*")
            if p.is_file() and not any(part in IGNORED_DIR_NAMES for part in p.relative_to(TARGET).parts)
        }
        missing = expected_set - actual
        extra = actual - expected_set
        changed = [
            rel
            for rel in expected
            if rel in actual and not filecmp.cmp(SOURCE / rel, TARGET / rel, shallow=False)
        ]
        if missing:
            problems.append("缺少镜像文件：" + ", ".join(str(p) for p in sorted(missing)[:5]))
        if extra:
            problems.append("存在多余镜像文件：" + ", ".join(str(p) for p in sorted(extra)[:5]))
        if changed:
            problems.append("镜像内容不一致：" + ", ".join(str(p) for p in changed[:5]))
    else:
        problems.append("部署镜像目录不存在")
    if check_only:
        if problems:
            for line in problems:
                print(line, file=sys.stderr)
            return 1
        print(f"EdgeOne 部署镜像已同步：{len(expected)} 个文件")
        return 0
    if TARGET.exists():
        shutil.rmtree(TARGET)
    TARGET.mkdir(parents=True, exist_ok=True)
    for rel in expected:
        dest = TARGET / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SOURCE / rel, dest)
    print(f"已同步 backend/app -> cloud-functions/backend/app：{len(expected)} 个文件")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只校验镜像一致性，不写入文件")
    args = parser.parse_args()
    return sync(check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
