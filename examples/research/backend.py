"""SQLite storage for the synthetic account research example."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4


class ResearchStore:
    def __init__(self, data_dir: Path) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "research.sqlite3"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS lists (
                    list_id TEXT PRIMARY KEY, account_ids_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS lookups (
                    list_id TEXT NOT NULL, scope TEXT NOT NULL, account_id TEXT NOT NULL,
                    source_id TEXT NOT NULL, PRIMARY KEY (list_id, scope, account_id)
                );
                CREATE TABLE IF NOT EXISTS reports (
                    report_id TEXT PRIMARY KEY, list_id TEXT NOT NULL, scope TEXT NOT NULL,
                    csv_bytes BLOB NOT NULL
                );
            """)

    def import_accounts(self, data: bytes, known_accounts: set[str]) -> tuple[str, int]:
        try:
            reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
            if next(reader, None) != ["account_id"]:
                raise ValueError("Expected one account_id column.")
            account_ids = {}
            for row in reader:
                if len(row) != 1 or row[0] not in known_accounts:
                    raise ValueError("Each row must contain one account ID from the synthetic catalog.")
                account_ids[row[0]] = None
        except (UnicodeDecodeError, csv.Error):
            raise ValueError("Expected a UTF-8 CSV file.") from None

        if not account_ids:
            raise ValueError("Provide at least one account ID.")
        list_id = uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO lists VALUES (?, ?)", (list_id, json.dumps(list(account_ids))))
        return list_id, len(account_ids)

    def list_accounts(self, list_id: str) -> list[str] | None:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT account_ids_json FROM lists WHERE list_id = ?", (list_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def save_report(self, report_id: str, list_id: str, scope: str, rows: list[dict[str, str]]) -> None:
        fields = ["account_id", "sector", "source_id"]
        if scope == "account_and_role":
            fields.append("role")
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

        # A replay after the database commit can reuse the same graph-generated report ID.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany(
                "INSERT INTO lookups VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
                [(list_id, scope, row["account_id"], row["source_id"]) for row in rows],
            )
            db.execute(
                "INSERT INTO reports VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (report_id, list_id, scope, buffer.getvalue().encode()),
            )

    def read_report(self, report_id: str) -> bytes | None:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT csv_bytes FROM reports WHERE report_id = ?", (report_id,)).fetchone()
        return row[0] if row else None
