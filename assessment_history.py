"""从本地 SQLite 数据库查询指定编号的评测记录。"""

import argparse
import json
from pathlib import Path
import sqlite3

from backend.storage.sqlite_store import get_assessment


def main() -> None:
    parser = argparse.ArgumentParser(description="按提交编号查询本地评测记录。")
    parser.add_argument("--database", type=Path, required=True, help="SQLite 数据库路径")
    parser.add_argument("submission_id", type=int, help="评测输出中的 submission_id")
    args = parser.parse_args()
    if not 1 <= args.submission_id <= 2**63 - 1:
        parser.error("提交编号必须是 SQLite 整数范围内的正整数")
    try:
        record = get_assessment(args.database, args.submission_id)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.error(str(error))
    if record is None:
        parser.error(f"找不到提交编号 {args.submission_id}")
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
