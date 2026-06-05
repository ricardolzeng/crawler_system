# -*- coding: utf-8 -*-
"""
数据管道
========
数据去重、清洗和持久化写入。
使用 JSON Lines + SQLite 双写，Windows 开箱即用。
"""

import asyncio
import hashlib
import json
import sqlite3
from typing import Optional

from loguru import logger

from config import OUTPUT_JSON, SQLITE_DB


class DataPipeline:
    """数据管道 — 去重、清洗、持久化。

    SQLite 持久化去重 + JSON Lines 追加 + SQLite 存储。
    纯本地文件，无需任何数据库服务。
    """

    def __init__(self):
        """初始化数据管道，创建 SQLite 表。"""
        self._seen: set = set()
        self._lock = asyncio.Lock()
        self._total_count = 0
        self._init_sqlite()
        self._load_seen_keys()

    def _init_sqlite(self):
        """初始化 SQLite 数据库表结构。"""
        conn = sqlite3.connect(str(SQLITE_DB))
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT,
                data TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dedupe_keys (
                key TEXT PRIMARY KEY,
                source TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
        conn.close()

    def _load_seen_keys(self):
        """加载历史去重键，支持定时任务重启后的自动去重。"""
        conn = sqlite3.connect(str(SQLITE_DB))
        try:
            rows = conn.execute("SELECT key FROM dedupe_keys").fetchall()
            self._seen = {row[0] for row in rows}
            if self._seen:
                logger.info(f"已加载 {len(self._seen)} 个历史去重键")
        finally:
            conn.close()

    def _hash_key(self, data: dict, source: str = "unknown") -> str:
        """生成数据的去重键。

        Args:
            data: 待去重的数据字典。

        Returns:
            唯一标识哈希字符串。
        """
        stable_fields = [
            data.get("url"),
            data.get("canonical_url"),
            data.get("asin"),
            data.get("sku"),
            data.get("id"),
        ]
        stable_value = next((str(v).strip() for v in stable_fields if v), "")
        if stable_value:
            raw = f"{source}|{stable_value}"
        else:
            raw = json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    async def process(
        self,
        data: dict,
        source: str = "unknown",
    ) -> bool:
        """处理并存储单条数据。

        去重检查 → 写入 JSON Lines → 写入 SQLite。

        Args:
            data: 数据字典。
            source: 数据来源标识。

        Returns:
            True 表示数据已存储，False 表示重复跳过。
        """
        if not data:
            return False

        key = self._hash_key(data, source=source)
        async with self._lock:
            if key in self._seen:
                logger.debug(f"数据去重跳过: {data.get('title', '')[:30]}")
                return False
            self._seen.add(key)

        stored = await asyncio.to_thread(self._write, data, source, key)
        if stored:
            self._total_count += 1
        return stored

    def _write(self, data: dict, source: str, key: str) -> bool:
        """同步写入 JSON Lines 和 SQLite。

        Args:
            data: 数据字典。
            source: 数据来源。
        """
        conn = sqlite3.connect(str(SQLITE_DB))
        try:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO dedupe_keys (key, source) VALUES (?, ?)",
                (key, source),
            )
            if cursor.rowcount == 0:
                return False

            payload = json.dumps(data, ensure_ascii=False, default=str)
            conn.execute(
                "INSERT INTO items (source, data) VALUES (?, ?)",
                (source, payload),
            )
            conn.commit()
        finally:
            conn.close()

        with open(OUTPUT_JSON, "a", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")
        return True

    async def process_batch(
        self,
        items: list[dict],
        source: str = "batch",
    ) -> int:
        """批量处理数据。

        Args:
            items: 数据字典列表。
            source: 数据来源标识。

        Returns:
            实际存储的数据条数。
        """
        count = 0
        for item in items:
            if await self.process(item, source):
                count += 1
        return count

    @property
    def total_stored(self) -> int:
        """已存储的数据总数。

        Returns:
            总数。
        """
        return self._total_count

    @property
    def unique_count(self) -> int:
        """去重后的唯一数据数。

        Returns:
            唯一数据数。
        """
        return len(self._seen)

    def query_sqlite(self, sql: str, params: tuple = ()) -> list:
        """直接查询 SQLite 数据库。

        Args:
            sql: SQL 查询语句。
            params: 查询参数。

        Returns:
            查询结果列表。
        """
        conn = sqlite3.connect(str(SQLITE_DB))
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(sql, params)
        rows = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return rows