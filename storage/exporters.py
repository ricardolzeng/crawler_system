# -*- coding: utf-8 -*-
"""
多格式数据导出器
=================
支持 JSON、CSV、SQLite 三种格式的数据导出。
读取 DataPipeline 存储的数据并转换为目标格式。
"""

import csv
import json
import sqlite3
from pathlib import Path
from typing import Optional

import pandas as pd
from loguru import logger

from config import OUTPUT_JSON, OUTPUT_CSV, SQLITE_DB


class DataExporter:
    """数据导出器 — 支持 JSON、CSV、SQLite 格式互转。

    从 SQLite 或 JSON Lines 读取数据，导出为指定格式文件。
    """

    def __init__(self):
        """初始化导出器。"""
        pass

    def json_to_csv(
        self,
        output_path: Optional[Path] = None,
        fields: Optional[list[str]] = None,
    ) -> Path:
        """将 JSON Lines 数据导出为 CSV。

        Args:
            output_path: 输出 CSV 文件路径，默认使用配置中的路径。
            fields: 需要导出的字段列表，None 表示全部字段。

        Returns:
            输出文件的 Path 对象。
        """
        path = output_path or OUTPUT_CSV
        records = self._read_json_lines()

        if not records:
            logger.warning("无数据可导出")
            return path

        if fields is None:
            fields = sorted(set().union(*(r.keys() for r in records)))

        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)

        logger.info(f"已导出 {len(records)} 条数据到 CSV: {path}")
        return path

    def json_to_sqlite(
        self,
        table_name: str = "exported_items",
    ) -> int:
        """将 JSON Lines 数据导入 SQLite（创建新表）。

        Args:
            table_name: 目标表名。

        Returns:
            导入的记录数。
        """
        records = self._read_json_lines()
        if not records:
            return 0

        conn = sqlite3.connect(str(SQLITE_DB))
        columns = sorted(set().union(*(r.keys() for r in records)))
        cols_def = ", ".join(f'"{c}" TEXT' for c in columns)

        conn.execute(f"DROP TABLE IF EXISTS {table_name}")
        conn.execute(f"CREATE TABLE {table_name} (id INTEGER PRIMARY KEY, {cols_def})")

        placeholders = ", ".join("?" for _ in columns)
        insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"

        rows = [tuple(r.get(c, "") for c in columns) for r in records]
        conn.executemany(insert_sql, rows)
        conn.commit()
        conn.close()

        logger.info(f"已导入 {len(rows)} 条数据到 SQLite 表 {table_name}")
        return len(rows)

    def sqlite_to_json(
        self,
        output_path: Optional[Path] = None,
        query: str = "SELECT data FROM items",
    ) -> Path:
        """从 SQLite 导出数据为 JSON Lines。

        Args:
            output_path: 输出路径。
            query: SQL 查询语句。

        Returns:
            输出文件 Path。
        """
        path = output_path or OUTPUT_JSON

        conn = sqlite3.connect(str(SQLITE_DB))
        cursor = conn.execute(query)
        count = 0

        with open(path, "w", encoding="utf-8") as f:
            for row in cursor:
                data = row[0] if isinstance(row[0], str) else json.dumps(row)
                f.write(data + "\n")
                count += 1

        conn.close()
        logger.info(f"已从 SQLite 导出 {count} 条数据: {path}")
        return path

    def sqlite_to_dataframe(self, query: str = "SELECT * FROM items") -> "pd.DataFrame":
        """从 SQLite 读取数据为 Pandas DataFrame。

        Args:
            query: SQL 查询语句。

        Returns:
            Pandas DataFrame。
        """
        conn = sqlite3.connect(str(SQLITE_DB))
        df = pd.read_sql_query(query, conn)
        conn.close()
        return df

    def dataframe_to_csv(self, df: "pd.DataFrame", output_path: Optional[Path] = None) -> Path:
        """将 DataFrame 导出为 CSV。

        Args:
            df: Pandas DataFrame。
            output_path: 输出路径。

        Returns:
            输出文件 Path。
        """
        path = output_path or OUTPUT_CSV
        df.to_csv(path, index=False, encoding="utf-8-sig")
        logger.info(f"DataFrame 已导出 {len(df)} 行到 CSV: {path}")
        return path

    def _read_json_lines(self) -> list[dict]:
        """读取 JSON Lines 文件返回字典列表。

        Returns:
            数据字典列表。
        """
        if not OUTPUT_JSON.exists():
            return []

        records = []
        with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return records