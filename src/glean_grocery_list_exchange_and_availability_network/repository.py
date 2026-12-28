"""SQLite persistence with transactions, indexes and optimistic concurrency."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

from .errors import ConflictError, NotFoundError, ValidationError
from .validation import require_text, utc_now


class SQLiteRepository:
    """Small SQLite repository; one serialized connection per application instance."""

    def __init__(self, database_path: str = ":memory:") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:" and not self.database_path.startswith("file:"):
            Path(self.database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            self.database_path,
            check_same_thread=False,
            isolation_level=None,
            timeout=5.0,
            uri=self.database_path.startswith("file:"),
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 5000")
        if self.database_path != ":memory:":
            self._connection.execute("PRAGMA journal_mode = WAL")
        self._initialize()

    def _initialize(self) -> None:
        with self._lock:
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS entities (
                    kind TEXT NOT NULL,
                    id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(kind, id)
                );
                CREATE INDEX IF NOT EXISTS idx_entities_kind_owner_created
                    ON entities(kind, owner_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_entities_kind_created
                    ON entities(kind, created_at DESC);
                CREATE TABLE IF NOT EXISTS audit_events (
                    id TEXT PRIMARY KEY,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    resource_id TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_audit_actor_created
                    ON audit_events(actor_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_audit_resource_created
                    ON audit_events(resource_type, resource_id, created_at DESC);
                """
            )

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except Exception:
                self._connection.rollback()
                raise
            else:
                self._connection.commit()

    @staticmethod
    def _encode(payload: dict[str, Any]) -> str:
        if not isinstance(payload, dict):
            raise ValidationError("payload must be an object")
        try:
            return json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError):
            raise ValidationError("payload must contain JSON-compatible values") from None

    @staticmethod
    def _entity(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "kind": row["kind"],
            "id": row["id"],
            "owner_id": row["owner_id"],
            "data": json.loads(row["payload"]),
            "version": row["version"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create_entity(
        self, kind: str, owner_id: str, payload: dict[str, Any], *, entity_id: str | None = None
    ) -> dict[str, Any]:
        kind = require_text(kind, "kind", maximum=60)
        owner_id = require_text(owner_id, "owner_id", maximum=120)
        identifier = entity_id or str(uuid4())
        now = utc_now()
        encoded = self._encode(payload)
        try:
            with self._transaction() as connection:
                connection.execute(
                    """INSERT INTO entities(kind,id,owner_id,payload,version,created_at,updated_at)
                       VALUES(?,?,?,?,1,?,?)""",
                    (kind, identifier, owner_id, encoded, now, now),
                )
                row = connection.execute(
                    "SELECT * FROM entities WHERE kind=? AND id=?", (kind, identifier)
                ).fetchone()
        except sqlite3.IntegrityError:
            raise ConflictError("resource identifier already exists") from None
        return self._entity(row)  # type: ignore[return-value]

    def get_entity(self, kind: str, entity_id: str, *, owner_id: str | None = None) -> dict[str, Any]:
        query = "SELECT * FROM entities WHERE kind=? AND id=?"
        parameters: list[Any] = [kind, entity_id]
        if owner_id is not None:
            query += " AND owner_id=?"
            parameters.append(owner_id)
        with self._lock:
            row = self._connection.execute(query, parameters).fetchone()
        entity = self._entity(row)
        if entity is None:
            raise NotFoundError(f"{kind} was not found")
        return entity

    def list_entities(
        self, kind: str, *, owner_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[dict[str, Any]]:
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValidationError("limit must be an integer between 1 and 500")
        if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
            raise ValidationError("offset must be a non-negative integer")
        query = "SELECT * FROM entities WHERE kind=?"
        parameters: list[Any] = [kind]
        if owner_id is not None:
            query += " AND owner_id=?"
            parameters.append(owner_id)
        query += " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?"
        parameters.extend([limit, offset])
        with self._lock:
            rows = self._connection.execute(query, parameters).fetchall()
        return [self._entity(row) for row in rows]  # type: ignore[misc]

    def update_entity(
        self,
        kind: str,
        entity_id: str,
        owner_id: str,
        payload: dict[str, Any],
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        encoded = self._encode(payload)
        now = utc_now()
        with self._transaction() as connection:
            row = connection.execute(
                "SELECT version FROM entities WHERE kind=? AND id=? AND owner_id=?",
                (kind, entity_id, owner_id),
            ).fetchone()
            if row is None:
                raise NotFoundError(f"{kind} was not found")
            current = int(row["version"])
            if expected_version is not None and expected_version != current:
                raise ConflictError("resource version is stale")
            cursor = connection.execute(
                """UPDATE entities SET payload=?, version=version+1, updated_at=?
                   WHERE kind=? AND id=? AND owner_id=? AND version=?""",
                (encoded, now, kind, entity_id, owner_id, current),
            )
            if cursor.rowcount != 1:
                raise ConflictError("resource changed during update")
            updated = connection.execute(
                "SELECT * FROM entities WHERE kind=? AND id=?", (kind, entity_id)
            ).fetchone()
        return self._entity(updated)  # type: ignore[return-value]

    def delete_entity(
        self, kind: str, entity_id: str, owner_id: str, *, expected_version: int | None = None
    ) -> None:
        with self._transaction() as connection:
            row = connection.execute(
                "SELECT version FROM entities WHERE kind=? AND id=? AND owner_id=?",
                (kind, entity_id, owner_id),
            ).fetchone()
            if row is None:
                raise NotFoundError(f"{kind} was not found")
            if expected_version is not None and expected_version != int(row["version"]):
                raise ConflictError("resource version is stale")
            connection.execute(
                "DELETE FROM entities WHERE kind=? AND id=? AND owner_id=?",
                (kind, entity_id, owner_id),
            )

    def append_audit_event(
        self, actor_id: str, action: str, resource_type: str, resource_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event = {
            "id": str(uuid4()),
            "actor_id": require_text(actor_id, "actor_id", maximum=120),
            "action": require_text(action, "action", maximum=80),
            "resource_type": require_text(resource_type, "resource_type", maximum=60),
            "resource_id": require_text(resource_id, "resource_id", maximum=120),
            "metadata": metadata or {},
            "created_at": utc_now(),
        }
        encoded = self._encode(event["metadata"])
        with self._transaction() as connection:
            connection.execute(
                """INSERT INTO audit_events(id,actor_id,action,resource_type,resource_id,metadata,created_at)
                   VALUES(?,?,?,?,?,?,?)""",
                (event["id"], event["actor_id"], event["action"], event["resource_type"],
                 event["resource_id"], encoded, event["created_at"]),
            )
        return event

    def list_audit_events(
        self, *, actor_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValidationError("limit must be an integer between 1 and 500")
        query = "SELECT * FROM audit_events"
        parameters: list[Any] = []
        if actor_id is not None:
            query += " WHERE actor_id=?"
            parameters.append(actor_id)
        query += " ORDER BY created_at DESC, id DESC LIMIT ?"
        parameters.append(limit)
        with self._lock:
            rows = self._connection.execute(query, parameters).fetchall()
        return [
            {"id": row["id"], "actor_id": row["actor_id"], "action": row["action"],
             "resource_type": row["resource_type"], "resource_id": row["resource_id"],
             "metadata": json.loads(row["metadata"]), "created_at": row["created_at"]}
            for row in rows
        ]

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        with self._lock:
            self._connection.close()
