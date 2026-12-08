"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import RETIRED_SEED, SEED_ROWS


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active = ContextVar("workbench_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )
            # 停用模块的受理凭据与交接回执独立成表，不进入通用资源路由，
            # 因此无法被通用登记接口“悄悄新建”业务数据。
            db.execute(
                "CREATE TABLE IF NOT EXISTS retired_receipts ("
                "id INTEGER PRIMARY KEY, data TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS retired_audits ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO retired_receipts VALUES (?,?)",
                [
                    (row["id"], json.dumps(row, ensure_ascii=False))
                    for row in RETIRED_SEED["receipts"]
                ],
            )
            if not db.execute("SELECT 1 FROM retired_audits LIMIT 1").fetchone():
                db.executemany(
                    "INSERT INTO retired_audits(data) VALUES (?)",
                    [
                        (json.dumps(row, ensure_ascii=False),)
                        for row in RETIRED_SEED["audits"]
                    ],
                )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def edit(self, module):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            records = self.read(db, module)
            token = self.active.set((db, module, records))
            try:
                yield
                db.execute(
                    "UPDATE modules SET records=? WHERE name=?",
                    (json.dumps(records, ensure_ascii=False), module),
                )
            finally:
                self.active.reset(token)

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(SEED_ROWS)

    def rows(self, module):
        active = self.active.get()
        if active:
            db, current, records = active
            return records if module == current else self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def retired_rows(self, table):
        """读取停用模块的凭据或交接回执表。"""
        with closing(self.connect()) as db:
            if table == "retired_audits":
                return [
                    {**json.loads(data), "id": row_id}
                    for row_id, data in db.execute(
                        "SELECT id, data FROM retired_audits ORDER BY id"
                    )
                ]
            return [
                json.loads(row[0])
                for row in db.execute("SELECT data FROM retired_receipts ORDER BY id")
            ]

    def retired_find(self, table, entry_id):
        return next((row for row in self.retired_rows(table) if row["id"] == entry_id), None)

    def retired_replace_receipts(self, rows):
        """凭据整表写回：接管/交回在一次事务内完成，保证同一凭据只在一个岗位处。"""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM retired_receipts")
            db.executemany(
                "INSERT INTO retired_receipts(id, data) VALUES (?, ?)",
                [(row["id"], json.dumps(row, ensure_ascii=False)) for row in rows],
            )

    def retired_append_audit(self, entry):
        with closing(self.connect()) as db, db:
            cursor = db.execute(
                "INSERT INTO retired_audits(data) VALUES (?)",
                (json.dumps(entry, ensure_ascii=False),),
            )
            entry["id"] = cursor.lastrowid
            return entry

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
