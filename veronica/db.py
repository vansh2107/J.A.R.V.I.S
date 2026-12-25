"""
Async database client for VERONICA.
Maintains absolute compatibility between SQLite and PostgreSQL.
Translates query parameters dynamically and executes blocking calls inside asyncio threadpools to keep execution non-blocking.
"""

from __future__ import annotations
import asyncio
import os
import re
import sqlite3
from typing import Any, Dict, List, Optional, Union
from veronica.interfaces import IDatabase
from veronica.logging import VeronicaLogger


class VeronicaDatabase(IDatabase):
    """Production-grade async-safe SQLite/Postgres compatible database engine."""

    def __init__(self, db_url: str) -> None:
        self.db_url = db_url
        self.is_postgres = db_url.startswith("postgresql://") or db_url.startswith("postgres://")
        self._sqlite_conn: Optional[sqlite3.Connection] = None
        self._pg_pool: Optional[Any] = None
        self._initialized = False
        self._lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()  # Serializes all write transactions to avoid locked issues

    async def initialize(self) -> None:
        """Establish the database connection pool or file handle, and auto-migrate."""
        async with self._lock:
            if self._initialized:
                return

            VeronicaLogger.debug("Initializing database connection...")
            if self.is_postgres:
                await self._init_postgres()
            else:
                await self._init_sqlite()

            self._initialized = True
            await self._run_migrations()
            VeronicaLogger.debug("Database initialized successfully.")

    async def shutdown(self) -> None:
        """Close connection pools or standard file connection handles."""
        async with self._lock:
            if not self._initialized:
                return

            VeronicaLogger.debug("Shutting down database client...")
            if self.is_postgres:
                if self._pg_pool is not None:
                    await self._pg_pool.close()
                    self._pg_pool = None
            else:
                if self._sqlite_conn is not None:
                    # Closing in executor to avoid blocking
                    await asyncio.to_thread(self._sqlite_conn.close)
                    self._sqlite_conn = None

            self._initialized = False
            VeronicaLogger.debug("Database shut down complete.")

    async def _init_sqlite(self) -> None:
        """Initialize SQLite database connection with high-performance concurrent WAL settings."""
        clean_path = self.db_url.replace("sqlite:///", "")
        os.makedirs(os.path.dirname(clean_path) or ".", exist_ok=True)

        def connect():
            conn = sqlite3.connect(clean_path, check_same_thread=False, timeout=30.0)
            conn.row_factory = sqlite3.Row
            # Disable Python's implicit transaction management so explicit
            # BEGIN/COMMIT/ROLLBACK in execute_batch don't collide.
            conn.isolation_level = None
            # Enable WAL mode and normal synchronization for lightning fast concurrent execution
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            return conn

        self._sqlite_conn = await asyncio.to_thread(connect)

    async def _init_postgres(self) -> None:
        """Lazy load asyncpg and establish a connection pool for PostgreSQL."""
        try:
            import asyncpg
            self._pg_pool = await asyncpg.create_pool(self.db_url)
        except ImportError:
            raise ImportError(
                "PostgreSQL support requires the 'asyncpg' library. "
                "Install it using: pip install asyncpg"
            )

    def _translate_sqlite_to_pg(self, query: str) -> str:
        """Translate SQLite-specific dialects (like INSERT OR REPLACE) to standard PostgreSQL syntax."""
        query_upper = query.upper().strip()
        
        # 1. Translate INSERT OR REPLACE for veronica_personality
        if "INSERT OR REPLACE INTO VERONICA_PERSONALITY" in query_upper:
            cleaned = query.replace("INSERT OR REPLACE", "INSERT")
            cleaned = cleaned.rstrip().rstrip(";")
            return cleaned + " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at;"
            
        # 2. Translate INSERT OR REPLACE for veronica_memories
        if "INSERT OR REPLACE INTO VERONICA_MEMORIES" in query_upper:
            cleaned = query.replace("INSERT OR REPLACE", "INSERT")
            cleaned = cleaned.rstrip().rstrip(";")
            return cleaned + " ON CONFLICT (id) DO UPDATE SET updated_at = EXCLUDED.updated_at, category = EXCLUDED.category, summary = EXCLUDED.summary, details = EXCLUDED.details, importance = EXCLUDED.importance, access_count = EXCLUDED.access_count, last_accessed_at = EXCLUDED.last_accessed_at;"
            
        return query

    def _normalize_query(self, query: str) -> str:
        """Translate parameterized SQL tokens between SQLite (:param) and Postgres (%(param)s)."""
        if self.is_postgres:
            return self._translate_sqlite_to_pg(query)
        return query

    async def execute(self, query: str, params: Optional[Union[dict, tuple]] = None) -> int:
        """Execute a write transaction asynchronously, secured via the write transaction lock."""
        if not self._initialized:
            await self.initialize()

        async with self._write_lock:
            if self.is_postgres:
                return await self._execute_pg(query, params)
            else:
                return await self._execute_sqlite(query, params)

    async def execute_batch(self, query: str, params_list: List[Union[dict, tuple]]) -> int:
        """Execute a batch of identical statements inside a single transaction with automatic rollback."""
        if not self._initialized:
            await self.initialize()

        if not params_list:
            return 0

        async with self._write_lock:
            if self.is_postgres:
                async with self._pg_pool.acquire() as conn:
                    async with conn.transaction():
                        count = 0
                        for params in params_list:
                            translated = self._translate_sqlite_to_pg(query)
                            q, p = self._convert_pg_params(translated, params)
                            await conn.execute(q, *p)
                            count += 1
                        return count
            else:
                def run():
                    cursor = self._sqlite_conn.cursor()
                    try:
                        cursor.execute("BEGIN TRANSACTION;")
                        for params in params_list:
                            cursor.execute(query, params)
                        self._sqlite_conn.commit()
                        return len(params_list)
                    except Exception as e:
                        try:
                            self._sqlite_conn.rollback()
                        except Exception:
                            pass
                        VeronicaLogger.error(f"SQLite execute_batch rolled back due to error: {e}")
                        raise e
                return await asyncio.to_thread(run)

    async def fetch_all(self, query: str, params: Optional[Union[dict, tuple]] = None) -> List[Dict[str, Any]]:
        """Fetch multiple rows asynchronously."""
        if not self._initialized:
            await self.initialize()

        if self.is_postgres:
            return await self._fetch_all_pg(query, params)
        else:
            return await self._fetch_all_sqlite(query, params)

    async def fetch_one(self, query: str, params: Optional[Union[dict, tuple]] = None) -> Optional[Dict[str, Any]]:
        """Fetch a single row asynchronously."""
        if not self._initialized:
            await self.initialize()

        if self.is_postgres:
            return await self._fetch_one_pg(query, params)
        else:
            return await self._fetch_one_sqlite(query, params)

    async def execute_script(self, script: str) -> None:
        """Execute a raw SQL script containing semicolon-separated queries."""
        if not self._initialized:
            await self.initialize()

        async with self._write_lock:
            if self.is_postgres:
                async with self._pg_pool.acquire() as conn:
                    await conn.execute(script)
            else:
                def run():
                    cursor = self._sqlite_conn.cursor()
                    cursor.executescript(script)
                    self._sqlite_conn.commit()

                await asyncio.to_thread(run)

    # --- SQLite Driver Wrappers ---
    async def _execute_sqlite(self, query: str, params: Optional[Union[dict, tuple]] = None) -> int:
        def run():
            cursor = self._sqlite_conn.cursor()
            p = params if params is not None else {}
            cursor.execute(query, p)
            self._sqlite_conn.commit()
            return cursor.rowcount

        return await asyncio.to_thread(run)

    async def _fetch_all_sqlite(self, query: str, params: Optional[Union[dict, tuple]] = None) -> List[Dict[str, Any]]:
        # Serialize on the write lock: all sqlite operations share a single
        # connection (check_same_thread=False), so concurrent reads and writes
        # from executor threads would otherwise interleave on that connection.
        async with self._write_lock:
            def run():
                cursor = self._sqlite_conn.cursor()
                p = params if params is not None else {}
                cursor.execute(query, p)
                rows = cursor.fetchall()
                return [dict(row) for row in rows]

            return await asyncio.to_thread(run)

    async def _fetch_one_sqlite(self, query: str, params: Optional[Union[dict, tuple]] = None) -> Optional[Dict[str, Any]]:
        async with self._write_lock:  # single shared connection — see _fetch_all_sqlite
            def run():
                cursor = self._sqlite_conn.cursor()
                p = params if params is not None else {}
                cursor.execute(query, p)
                row = cursor.fetchone()
                return dict(row) if row is not None else None

            return await asyncio.to_thread(run)

    # --- PostgreSQL (asyncpg) Driver Wrappers ---
    def _convert_pg_params(self, query: str, params: Optional[Union[dict, tuple]]) -> tuple[str, list]:
        """Convert a named dictionary query (e.g. :name) into asyncpg positional syntax ($1, $2) and list."""
        if not params or not isinstance(params, dict):
            return query, list(params) if params else []

        ordered_vals = []
        keys = re.findall(r":([a-zA-Z0-9_]+)", query)
        
        seen = set()
        unique_keys = []
        for k in keys:
            if k not in seen:
                seen.add(k)
                unique_keys.append(k)

        for i, k in enumerate(unique_keys, 1):
            query = query.replace(f":{k}", f"${i}")
            ordered_vals.append(params.get(k))

        return query, ordered_vals

    async def _execute_pg(self, query: str, params: Optional[Union[dict, tuple]] = None) -> int:
        translated = self._translate_sqlite_to_pg(query)
        q, p = self._convert_pg_params(translated, params)
        async with self._pg_pool.acquire() as conn:
            res = await conn.execute(q, *p)
            # res is usually a string like "INSERT 0 1" or "UPDATE 5"
            match = re.search(r"\d+$", res)
            return int(match.group(0)) if match else 0

    async def _fetch_all_pg(self, query: str, params: Optional[Union[dict, tuple]] = None) -> List[Dict[str, Any]]:
        translated = self._translate_sqlite_to_pg(query)
        q, p = self._convert_pg_params(translated, params)
        async with self._pg_pool.acquire() as conn:
            records = await conn.fetch(q, *p)
            return [dict(r) for r in records]

    async def _fetch_one_pg(self, query: str, params: Optional[Union[dict, tuple]] = None) -> Optional[Dict[str, Any]]:
        translated = self._translate_sqlite_to_pg(query)
        q, p = self._convert_pg_params(translated, params)
        async with self._pg_pool.acquire() as conn:
            record = await conn.fetchrow(q, *p)
            return dict(record) if record is not None else None

    # --- Auto Migration System ---
    async def _run_migrations(self) -> None:
        """Create tables automatically if they do not exist."""
        sqlite_script = """
        CREATE TABLE IF NOT EXISTS veronica_observations (
            id TEXT PRIMARY KEY,
            timestamp REAL NOT NULL,
            observation_type TEXT NOT NULL,
            payload TEXT NOT NULL,
            importance REAL DEFAULT 0.5,
            consolidated INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS veronica_memories (
            id TEXT PRIMARY KEY,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            category TEXT NOT NULL,
            summary TEXT NOT NULL,
            details TEXT,
            importance REAL DEFAULT 0.5,
            access_count INTEGER DEFAULT 1,
            last_accessed_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS veronica_personality (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS veronica_initiatives (
            id TEXT PRIMARY KEY,
            timestamp REAL NOT NULL,
            initiative_type TEXT NOT NULL,
            suggestion TEXT NOT NULL,
            user_response TEXT DEFAULT 'no_response',
            context_snapshot TEXT
        );
        """

        pg_script = """
        CREATE TABLE IF NOT EXISTS veronica_observations (
            id VARCHAR(64) PRIMARY KEY,
            timestamp DOUBLE PRECISION NOT NULL,
            observation_type VARCHAR(100) NOT NULL,
            payload TEXT NOT NULL,
            importance DOUBLE PRECISION DEFAULT 0.5,
            consolidated INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS veronica_memories (
            id VARCHAR(64) PRIMARY KEY,
            created_at DOUBLE PRECISION NOT NULL,
            updated_at DOUBLE PRECISION NOT NULL,
            category VARCHAR(100) NOT NULL,
            summary TEXT NOT NULL,
            details TEXT,
            importance DOUBLE PRECISION DEFAULT 0.5,
            access_count INTEGER DEFAULT 1,
            last_accessed_at DOUBLE PRECISION NOT NULL
        );

        CREATE TABLE IF NOT EXISTS veronica_personality (
            key VARCHAR(100) PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at DOUBLE PRECISION NOT NULL
        );

        CREATE TABLE IF NOT EXISTS veronica_initiatives (
            id VARCHAR(64) PRIMARY KEY,
            timestamp DOUBLE PRECISION NOT NULL,
            initiative_type VARCHAR(100) NOT NULL,
            suggestion TEXT NOT NULL,
            user_response VARCHAR(30) DEFAULT 'no_response',
            context_snapshot TEXT
        );
        """

        script = pg_script if self.is_postgres else sqlite_script
        await self.execute_script(script)
