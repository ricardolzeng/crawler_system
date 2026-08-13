# Created by Ricardo
# -*- coding: utf-8 -*-
"""
桌面 xlsx 更新器
================
在 Windows 桌面查找 COSORI MDS 价格表，并按「已有表头」追加/更新当日价格。

支持两种常见布局（自动识别）:
1) 纵向日志：每行一次采集（含日期/SKU/价格等列）→ 追加新行
2) 横向日期：行为 SKU，列为日期 → 新增当日列并填价

若桌面找不到目标 xlsx，会复制一份模板到桌面供你改名/替换成原文件。
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from loguru import logger

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.worksheet.worksheet import Worksheet
except ImportError as exc:  # pragma: no cover
    raise SystemExit("请先安装 openpyxl: pip install openpyxl") from exc


DESKTOP_CANDIDATE_NAMES = (
    "COSORI MDS Price Tracking.xlsx",
    "COSORI_MDS_Price_Tracking.xlsx",
    "Cosori MDS Price Tracking.xlsx",
    "cosori_mds_price_tracking.xlsx",
    "COSORI MDS.xlsx",
)

DESKTOP_NAME_PATTERNS = (
    re.compile(r"cosori.*mds.*price", re.I),
    re.compile(r"mds.*price.*track", re.I),
    re.compile(r"cosori.*mediamarkt", re.I),
)


def get_desktop_dir() -> Path:
    """返回当前用户桌面目录（兼容 OneDrive 桌面）。"""
    home = Path.home()
    candidates = [
        home / "Desktop",
        home / "桌面",
        home / "OneDrive" / "Desktop",
        home / "OneDrive" / "桌面",
        Path.home() / "OneDrive" / "桌面",
    ]
    for path in candidates:
        if path.exists():
            return path
    # 兜底：仍返回 Desktop，调用方可创建
    desktop = home / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    return desktop


def find_desktop_xlsx(explicit: Optional[str] = None) -> Optional[Path]:
    """在桌面查找 COSORI MDS xlsx。"""
    if explicit:
        path = Path(explicit).expanduser()
        if path.exists():
            return path
        logger.error(f"指定的 xlsx 不存在: {path}")
        return None

    desktop = get_desktop_dir()
    for name in DESKTOP_CANDIDATE_NAMES:
        path = desktop / name
        if path.exists():
            return path

    # 模糊匹配桌面上所有 xlsx
    matches: list[Path] = []
    for path in desktop.glob("*.xlsx"):
        if path.name.startswith("~$"):
            continue
        if any(pat.search(path.stem) for pat in DESKTOP_NAME_PATTERNS):
            matches.append(path)

    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        # 选最近修改的
        matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        logger.warning(f"桌面找到多个候选 xlsx，使用最近修改的: {matches[0].name}")
        return matches[0]
    return None


def _norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def _header_map(ws: Worksheet, row: int = 1) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for col in range(1, (ws.max_column or 1) + 1):
        value = ws.cell(row, col).value
        if value is None or str(value).strip() == "":
            continue
        mapping[_norm(value)] = col
    return mapping


def _guess_layout(headers: dict[str, int]) -> str:
    """返回 vertical 或 horizontal。"""
    keys = set(headers)
    vertical_hints = {
        "scraped_at",
        "date",
        "日期",
        "时间",
        "sku",
        "model",
        "型号",
        "price",
        "price_eur",
        "价格",
        "preis",
    }
    if keys & vertical_hints:
        # 若同时有很多看起来像日期的表头，偏向横向
        date_like = [k for k in keys if re.search(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[.]\d{1,2}", k)]
        if len(date_like) >= 2 and ("sku" in keys or "型号" in keys or "model" in keys):
            return "horizontal"
        return "vertical"

    date_like = [k for k in keys if re.search(r"\d{4}|\d{1,2}[.]\d{1,2}", k)]
    if date_like:
        return "horizontal"
    return "vertical"


def _pick_col(headers: dict[str, int], candidates: list[str]) -> Optional[int]:
    for name in candidates:
        if name in headers:
            return headers[name]
    return None


def create_desktop_template(desktop: Optional[Path] = None) -> Path:
    """在桌面创建一份默认模板（仅当找不到原文件时）。"""
    desktop = desktop or get_desktop_dir()
    path = desktop / "COSORI MDS Price Tracking.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "MDS_Prices"
    headers = [
        "scraped_at",
        "sku",
        "name",
        "mm_article_id",
        "merchant",
        "price_eur",
        "currency",
        "availability",
        "source",
        "status",
        "url",
        "error",
    ]
    ws.append(headers)
    wb.save(path)
    logger.info(f"已在桌面创建模板: {path}")
    return path


def update_desktop_xlsx(records: list[dict], xlsx_path: Path) -> Path:
    """把本轮价格写入桌面 xlsx（保留原格式）。"""
    wb = load_workbook(xlsx_path)
    ws = wb.active
    headers = _header_map(ws, 1)
    if not headers:
        # 空表：写默认纵向头
        default_headers = [
            "scraped_at",
            "sku",
            "name",
            "mm_article_id",
            "merchant",
            "price_eur",
            "currency",
            "availability",
            "source",
            "status",
            "url",
            "error",
        ]
        for idx, name in enumerate(default_headers, start=1):
            ws.cell(1, idx, name)
        headers = _header_map(ws, 1)

    layout = _guess_layout(headers)
    today = datetime.now().strftime("%Y-%m-%d")
    logger.info(f"更新桌面表: {xlsx_path.name} | 布局={layout} | 日期={today}")

    if layout == "horizontal":
        _update_horizontal(ws, headers, records, today)
    else:
        _update_vertical(ws, headers, records)

    # 备份后保存
    backup = xlsx_path.with_suffix(xlsx_path.suffix + f".bak_{datetime.now():%Y%m%d_%H%M%S}")
    try:
        backup.write_bytes(xlsx_path.read_bytes())
        logger.info(f"已备份原文件: {backup.name}")
    except Exception as exc:
        logger.warning(f"备份失败（继续保存）: {exc}")

    wb.save(xlsx_path)
    logger.info(f"已写回桌面 xlsx: {xlsx_path}")
    return xlsx_path


def _update_vertical(ws: Worksheet, headers: dict[str, int], records: list[dict]) -> None:
    """纵向日志：追加新行，列名能对上就填。"""
    field_aliases = {
        "scraped_at": ["scraped_at", "date", "日期", "时间", "timestamp", "采集时间"],
        "sku": ["sku", "model", "型号", "artikel", "article", "mm_article_id", "art.-nr.", "artnr"],
        "name": ["name", "title", "产品", "产品名", "product", "produkt"],
        "mm_article_id": ["mm_article_id", "article_id", "artnr", "art.-nr.", "artikelnummer"],
        "merchant": ["merchant", "shop", "seller", "商家", "店铺"],
        "price_eur": ["price_eur", "price", "preis", "价格", "当前价", "挂价"],
        "currency": ["currency", "币种", "waehrung"],
        "availability": ["availability", "stock", "库存", "可售"],
        "source": ["source", "数据源", "来源"],
        "status": ["status", "状态"],
        "url": ["url", "link", "链接"],
        "error": ["error", "错误", "备注", "note", "comment"],
    }

    col_for_field: dict[str, int] = {}
    for field, aliases in field_aliases.items():
        col = _pick_col(headers, aliases)
        if col:
            col_for_field[field] = col

    next_row = (ws.max_row or 1) + 1
    for record in records:
        for field, col in col_for_field.items():
            value = record.get(field)
            if field == "scraped_at" and not value:
                value = datetime.now().isoformat(timespec="seconds")
            ws.cell(next_row, col, value)
        next_row += 1


def _update_horizontal(
    ws: Worksheet,
    headers: dict[str, int],
    records: list[dict],
    today: str,
) -> None:
    """横向日期：找到/创建今日列，按 SKU 行填价。"""
    sku_col = _pick_col(headers, ["sku", "model", "型号", "article", "artikel", "name", "产品", "产品名"])
    if not sku_col:
        # 找不到 SKU 列时退回纵向追加
        logger.warning("横向布局未找到 SKU/产品列，改为纵向追加")
        _update_vertical(ws, headers, records)
        return

    # 今日列
    today_aliases = [today, today.replace("-", "."), today.replace("-", "/"), datetime.now().strftime("%d.%m.%Y")]
    today_col = _pick_col(headers, [_norm(x) for x in today_aliases])
    if not today_col:
        # 也直接用原文字匹配
        for col, name in ((c, k) for k, c in headers.items() for c in [headers[k]]):
            pass
        for header_name, col in headers.items():
            if any(_norm(alias) == header_name for alias in today_aliases):
                today_col = col
                break
    if not today_col:
        today_col = (ws.max_column or 1) + 1
        ws.cell(1, today_col, today)
        headers[_norm(today)] = today_col

    # 建立 SKU/名称 -> 行号
    row_index: dict[str, int] = {}
    for row in range(2, (ws.max_row or 1) + 1):
        key = _norm(ws.cell(row, sku_col).value)
        if key:
            row_index[key] = row

    for record in records:
        keys = [
            _norm(record.get("sku")),
            _norm(record.get("mm_article_id")),
            _norm(record.get("name")),
            _norm(record.get("title")),
        ]
        target_row = None
        for key in keys:
            if key and key in row_index:
                target_row = row_index[key]
                break
        if target_row is None:
            target_row = (ws.max_row or 1) + 1
            ws.cell(target_row, sku_col, record.get("sku") or record.get("name"))
            row_index[_norm(record.get("sku"))] = target_row

        price = record.get("price_eur")
        ws.cell(target_row, today_col, price if price is not None else record.get("status"))


def resolve_or_create_desktop_xlsx(explicit: Optional[str] = None) -> Path:
    """找到桌面目标表；没有则创建模板。"""
    found = find_desktop_xlsx(explicit)
    if found:
        logger.info(f"使用桌面价格表: {found}")
        return found
    logger.warning("桌面未找到 COSORI MDS xlsx，将创建模板文件（请把你的原表替换/改名成同名）")
    return create_desktop_template()
