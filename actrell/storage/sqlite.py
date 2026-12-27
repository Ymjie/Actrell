"""One WAL database per project, with indexed, instance-scoped receipts."""

import json
import sqlite3
import time
from contextlib import closing, contextmanager

from ..kernel.errors import InvalidState, StorageBusy
from ..kernel.storage import check_metadata, summary
from ..kernel.values import decode

APPLICATION_ID = 0x41433933  # AC93


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def unpack(text):
    try:
        return decode(text)
    except (ValueError, TypeError) as error:
        raise InvalidState(f"invalid SQLite JSON: {error}") from error


def is_busy(error):
    # Python 3.10 has no sqlite_errorcode attribute.
    code = getattr(error, "sqlite_errorcode", None)
    if code is None:
        return "locked" in str(error) or "busy" in str(error)
    return code & 0xFF in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)


def metadata(row):
    return {"id": row[0], "architecture": {"name": row[1], "version": row[2]}, "revision": row[3]}


def partitions(data):
    columns = {"id", "architecture", "revision", "state", "records"}
    runtime = {key: value for key, value in data.items() if key not in columns}
    return encode(data["state"]), encode(runtime), encode(data["records"])


def read_snapshot(db, instance_id):
    row = db.execute("SELECT id, name, version, revision, state, runtime, records FROM instances WHERE id = ?",
                     (instance_id,)).fetchone()
    if row is None:
        raise InvalidState(f"cannot read instance {instance_id}")
    return {**unpack(row[5]), **metadata(row), "state": unpack(row[4]), "records": unpack(row[6])}


class SQLiteTransaction:
    def __init__(self, db, instance_id):
        self.db = db
        self.snapshot = read_snapshot(db, instance_id)

    def receipt(self, request_id):
        row = self.db.execute(
            "SELECT signature, revision, result FROM receipts WHERE instance_id = ? AND request_id = ?",
            (self.snapshot["id"], request_id),
        ).fetchone()
        if row is None:
            return None
        return {"signature": row[0], "revision": row[1], "result": unpack(row[2])}

    def commit(self, request_id, receipt):
        data = self.snapshot
        self.db.execute("UPDATE instances SET revision = ?, state = ?, runtime = ?, records = ?, sealed = ? WHERE id = ?",
                        (data["revision"], *partitions(data), data["sealed"] is not None, data["id"]))
        if request_id is not None:
            self.db.execute("INSERT INTO receipts VALUES (?, ?, ?, ?, ?)",
                            (data["id"], request_id, receipt["signature"], receipt["revision"],
                             encode(receipt["result"])))
        self.db.execute("COMMIT")


class SQLiteStorage:
    def __init__(self, path, timeout_ms):
        self.path = path
        self.timeout = timeout_ms / 1000

    def _enable_wal(self, db):
        # Concurrent first opens can race upgrading an empty database to WAL.
        # SQLite may skip its busy handler for the journal mode change.
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                mode = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if mode != "wal":
                    raise InvalidState(f"WAL unavailable for {self.path}")
                return
            except sqlite3.OperationalError as error:
                remaining = deadline - time.monotonic()
                if not is_busy(error) or remaining <= 0:
                    raise
                time.sleep(min(remaining, 0.005))

    def _check_database(self, db):
        if db.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID:
            return True
        # Another creator can commit while we inspect a fresh database.
        db.execute("BEGIN")
        application = db.execute("PRAGMA application_id").fetchone()[0]
        occupied = db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        db.execute("COMMIT")
        if application == APPLICATION_ID:
            return True
        if application or occupied:
            raise InvalidState("unsupported SQLite database", code="storage.version",
                               expected=APPLICATION_ID, actual=application)
        return False

    @contextmanager
    def _connection(self, *, create=False):
        if create:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        mode = "rwc" if create else "rw"
        uri = self.path.as_uri() + "?mode=" + mode
        try:
            with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=self.timeout)) as db:
                db.execute("PRAGMA synchronous=FULL")
                if not self._check_database(db) and create:
                    self._enable_wal(db)
                yield db
        except sqlite3.Error as error:
            if is_busy(error):
                raise StorageBusy(f"SQLite lock timeout: {self.path}") from error
            raise InvalidState(f"cannot access SQLite storage {self.path}: {error}") from error

    def create(self, snapshot):
        with self._connection(create=True) as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA application_id").fetchone()[0] == 0:
                db.execute("""CREATE TABLE instances (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL,
                    revision INTEGER NOT NULL, state TEXT NOT NULL,
                    runtime TEXT NOT NULL, records TEXT NOT NULL, definition_id TEXT NOT NULL,
                    summary TEXT NOT NULL, sealed INTEGER NOT NULL
                )""")
                db.execute("""CREATE TABLE receipts (
                    instance_id TEXT NOT NULL, request_id TEXT NOT NULL, signature TEXT NOT NULL,
                    revision INTEGER NOT NULL, result TEXT NOT NULL,
                    PRIMARY KEY (instance_id, request_id)
                ) WITHOUT ROWID""")
                db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            identity = snapshot["architecture"]
            db.execute("INSERT INTO instances VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (snapshot["id"], identity["name"], identity["version"], snapshot["revision"],
                        *partitions(snapshot), snapshot["definition_id"],
                         summary(snapshot), snapshot["sealed"] is not None))
            db.execute("COMMIT")

    def instances(self):
        if not self.path.exists():
            return []
        with self._connection() as db:
            if db.execute("PRAGMA application_id").fetchone()[0] == 0:
                return []
            result = []
            for row in db.execute("""SELECT id, name, version, revision, definition_id, summary, sealed,
                                            json_extract(runtime, '$.contract_version') FROM instances ORDER BY id"""):
                data = {**metadata(row), "definition_id": row[4]}
                check_metadata(data)
                result.append({"instance_id": data["id"], "architecture": data["architecture"],
                               "revision": data["revision"], "contract_version": row[7],
                               "definition_id": data["definition_id"], "summary": row[5], "completed": bool(row[6])})
            return result

    def read(self, instance_id):
        with self._connection() as db:
            return read_snapshot(db, instance_id)

    @contextmanager
    def transaction(self, instance_id):
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            # Closing the connection discards any uncommitted draft.
            yield SQLiteTransaction(db, instance_id)
