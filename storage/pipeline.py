# -*- coding: utf-8 -*-
"""
数据管道
========
数据去重、清洗和持久化写入。
使用 JSON Lines + SQLite 双写，Windows 开箱即用。
"""

import asyncio
import json
import sqlite3
from typing import Optional

from loguru import logger

from config import OUTPUT_JSON, SQLITE_DB


class DataPipeline:
    """数据管道 — 去重、清洗、持久化。

    内存去重（集合）+ JSON Lines 追加 + SQLite 存储。
    纯本地文件，无需任何数据库服务。
    """

    def __init__(self):
        """初始化数据管道，创建 SQLite 表。"""
        self._seen: set = set()
        self._lock = asyncio.Lock()
        self._total_count = 0
        self._init_sqlite()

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
        conn.commit()
        conn.close()

    def _hash_key(self, data: dict) -> str:
        """生成数据的去重键。

        Args:
            data: 待去重的数据字典。

        Returns:
            唯一标识哈希字符串。
        """
        return str(sorted(data.items()))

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

        key = self._hash_key(data)
        async with self._lock:
            if key in self._seen:
                logger.debug(f"数据去重跳过: {data.get('title', '')[:30]}")
                return False
            self._seen.add(key)

        await asyncio.to_thread(self._write, data, source)
        self._total_count += 1
        return True

    def _write(self, data: dict, source: str):
        """同步写入 JSON Lines 和 SQLite。

        Args:
            data: 数据字典。
            source: 数据来源。
        """
        # JSON Lines 追加
        with open(OUTPUT_JSON, "a", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False) + "\n")

        # SQLite 写入
        conn = sqlite3.connect(str(SQLITE_DB))
        conn.execute(
            "INSERT INTO items (source, data) VALUES (?, ?)",
            (source, json.dumps(data, ensure_ascii=False)),
        )
        conn.commit()
        conn.close()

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