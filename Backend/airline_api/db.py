from contextlib import contextmanager

from flask import current_app
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool


def init_app(app):
    """Create one thread-safe PostgreSQL connection pool for this Flask app."""
    dsn = app.config.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError(
            "DATABASE_URL is required. Copy .env.example to .env and configure it."
        )
    pool = ThreadedConnectionPool(
        minconn=app.config["DB_POOL_MIN"],
        maxconn=app.config["DB_POOL_MAX"],
        dsn=dsn,
        connect_timeout=5,
        application_name="airline_reservation_api",
    )
    app.extensions["airline_db_pool"] = pool


def close_pool(app):
    pool = app.extensions.get("airline_db_pool")
    if pool:
        pool.closeall()


@contextmanager
def get_db():
    """Yield a pooled connection; commit on success and rollback on failure."""
    pool = current_app.extensions["airline_db_pool"]
    conn = pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn, close=bool(conn.closed))


def fetch_one(conn, sql, params=()):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]
