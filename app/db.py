"""Database connections.

A *pool* keeps a few connections to PostgreSQL open and lends them out, so
each request doesn't pay to open a new one.

Every endpoint uses this pattern:

    with db.connection() as conn:
        conn.execute(...)

When the block finishes normally, everything it did is saved (COMMIT). If
anything inside it raises an error, all of it is undone (ROLLBACK), so a
checkout can never half-happen.
"""
from contextlib import contextmanager

from psycopg import Connection, sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app import config

SCHEMA_FILE = config.ROOT / "app" / "schema.sql"

_pool: ConnectionPool | None = None


def open_pool(url: str | None = None) -> None:
    global _pool
    close_pool()
    _pool = ConnectionPool(
        url or config.DATABASE_URL,
        min_size=1,
        max_size=10,
        # Rows come back as dicts ({"title": ...}); CURRENT_DATE uses the library's time zone.
        kwargs={"row_factory": dict_row, "options": f"-c TimeZone={config.TIMEZONE}"},
        open=True,
    )
    _pool.wait(timeout=30)


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def connection():
    if _pool is None:
        raise RuntimeError("Database pool is not open")
    with _pool.connection() as conn:   # commits on success, rolls back on error
        yield conn


def apply_schema(conn: Connection) -> None:
    """Create any missing tables, indexes, triggers and views (safe to repeat)."""
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))


def update_row(conn: Connection, table: str, key: str, key_value: int, changes: dict) -> None:
    """UPDATE table SET <changes> WHERE key = key_value.

    Column names come from our own Pydantic models, never from raw user text,
    and sql.Identifier quotes them anyway.
    """
    if not changes:
        return
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(col), sql.Placeholder(col)) for col in changes
    )
    query = sql.SQL("UPDATE {} SET {} WHERE {} = {}").format(
        sql.Identifier(table), assignments, sql.Identifier(key), sql.Placeholder("_key")
    )
    conn.execute(query, {**changes, "_key": key_value})
