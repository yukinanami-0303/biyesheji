"""使用 SQLite 保存题目快照、提交源码和评测报告。"""

from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3

from backend.problems.config import ProblemConfig


SCHEMA = """
CREATE TABLE IF NOT EXISTS problem_versions (
    problem_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    snapshot_json TEXT NOT NULL,
    PRIMARY KEY (problem_id, version)
);

CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY,
    problem_id TEXT NOT NULL,
    problem_version INTEGER NOT NULL,
    source_name TEXT NOT NULL,
    source TEXT NOT NULL,
    report_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (problem_id, problem_version) REFERENCES problem_versions (problem_id, version)
);
"""


def save_assessment(
    database: Path,
    *,
    problem: ProblemConfig,
    testbench_source: str,
    source_name: str,
    source: str,
    report: dict,
) -> int:
    """在同一事务中登记题目版本并保存一次评测，返回提交编号。"""
    snapshot = asdict(problem)
    snapshot["testbench"] = problem.testbench.name
    snapshot["testbench_source"] = testbench_source
    snapshot_json = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
    report_json = json.dumps(report, ensure_ascii=False)
    key = (problem.problem_id, problem.version)

    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        connection.execute(
            """INSERT INTO problem_versions (problem_id, version, snapshot_json)
               VALUES (?, ?, ?) ON CONFLICT (problem_id, version) DO NOTHING""",
            (*key, snapshot_json),
        )
        (previous_snapshot,) = connection.execute(
            "SELECT snapshot_json FROM problem_versions WHERE problem_id = ? AND version = ?",
            key,
        ).fetchone()
        if previous_snapshot != snapshot_json:
            raise ValueError(f"题目 {problem.problem_id} 的第 {problem.version} 版已保存旧配置，请增加 version")

        submission_id = connection.execute(
            """INSERT INTO submissions (problem_id, problem_version, source_name, source, report_json)
               VALUES (?, ?, ?, ?, ?)""",
            (*key, source_name, source, report_json),
        ).lastrowid
        assert submission_id is not None
        return submission_id


def get_assessment(database: Path, submission_id: int) -> dict | None:
    """按编号只读查询提交、评测报告和对应题目快照。"""
    if not database.is_file():
        raise FileNotFoundError(f"找不到评测数据库 {database}")
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        row = connection.execute(
            """SELECT s.id, s.source_name, s.source, s.recorded_at, p.snapshot_json, s.report_json
               FROM submissions AS s
               JOIN problem_versions AS p ON p.problem_id = s.problem_id AND p.version = s.problem_version
               WHERE s.id = ?""",
            (submission_id,),
        ).fetchone()
    if row is None:
        return None
    saved_id, source_name, source, recorded_at, snapshot_json, report_json = row
    return {
        "submission_id": saved_id,
        "source_name": source_name,
        "source": source,
        "recorded_at": recorded_at,
        "problem": json.loads(snapshot_json),
        "assessment": json.loads(report_json),
    }
