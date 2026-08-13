# Created by Ricardo
# -*- coding: utf-8 -*-
"""
COSORI MDS Price Tracking
=========================
循环抓取 MediaMarkt DE / Saturn（合称 MDS）上若干 COSORI 产品的公开标价。

数据源策略（自动降级）:
  1. mediamarkt — 直连商品页（本机 Windows / 住宅 IP 更易通过验证码）
  2. klarna    — Klarna Shopping 比价页中的 MediaMarkt 商家报价（云端更稳）
  3. idealo    — Idealo 报价列表中 shop_id=mediamarkt/saturn 的价格

示例:
  # 跑一轮（自动选可用数据源）
  python scripts/cosori_mds_price_tracking.py

  # Windows 桌面：写回桌面已有 xlsx（推荐本地）
  python scripts/cosori_mds_price_tracking.py --desktop-xlsx --headed

  # 强制用 Klarna，每 60 分钟循环，最多 24 次
  python scripts/cosori_mds_price_tracking.py --source klarna --interval-minutes 60 --max-runs 24

  # 本机直连 MediaMarkt（需 Chrome，可能需手动过一次验证码）
  python scripts/cosori_mds_price_tracking.py --source mediamarkt --headed
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger

from config import (
    BASE_DIR,
    DATA_DIR,
    LOG_DIR,
    LOG_FORMAT,
    LOG_ROTATION,
    LOG_RETENTION,
    REPORT_DIR,
    chrome_path_or_none,
)
from scheduler.interval_scheduler import IntervalScheduler, ScheduleConfig
from storage.exporters import DataExporter

# ── 日志 ────────────────────────────────────────────────────────────
logger.remove()
logger.add(
    LOG_DIR / "cosori_mds_price.log",
    format=LOG_FORMAT,
    rotation=LOG_ROTATION,
    retention=LOG_RETENTION,
    level="DEBUG",
    encoding="utf-8",
)
logger.add(sys.stderr, format=LOG_FORMAT, level="INFO")

PRODUCTS_FILE = BASE_DIR / "config_files" / "cosori_mds_products.json"
HISTORY_JSONL = DATA_DIR / "cosori_mds_price_history.jsonl"

# Idealo 店铺 ID（公开比价页中可见）
IDEALO_SHOP_MEDIAMARKT = "285519"
IDEALO_SHOP_SATURN = "281846"

CAPTCHA_MARKERS = (
    "Nur einen Moment",
    "Das ging uns leider zu schnell",
    "vervollständigen Sie bitte nachfolgendes Captcha",
    "Attention Required",
    "cf-challenge",
)


def load_products(path: Path = PRODUCTS_FILE) -> list[dict]:
    """读取产品清单。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    products = data.get("products") or []
    if not products:
        raise ValueError(f"产品清单为空: {path}")
    return products


def now_iso() -> str:
    """当前 UTC 时间 ISO 字符串。"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_euro(value: Any) -> Optional[float]:
    """把各种欧元价格字符串转成 float。"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    text = text.replace("€", "").replace("\xa0", " ").strip()
    text = text.replace(".", "").replace(",", ".") if re.search(r"\d+,\d{2}$", text) else text
    text = re.sub(r"[^\d.]", "", text)
    try:
        return float(text) if text else None
    except ValueError:
        return None


# ── HTTP / Browser helpers ──────────────────────────────────────────


async def http_get(url: str, timeout: float = 35.0) -> tuple[int, str]:
    """用 curl_cffi 伪装 Chrome TLS 指纹请求页面。"""
    from curl_cffi.requests import AsyncSession

    headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
        "Cache-Control": "no-cache",
    }
    async with AsyncSession() as session:
        resp = await session.get(
            url,
            impersonate="chrome131",
            headers=headers,
            timeout=timeout,
            allow_redirects=True,
        )
        return resp.status_code, resp.text or ""


def looks_like_captcha(html: str, title: str = "") -> bool:
    """粗略判断是否卡在验证码/挑战页。"""
    blob = f"{title}\n{html[:8000]}"
    return any(marker.lower() in blob.lower() for marker in CAPTCHA_MARKERS)


async def browser_get(url: str, headed: bool = False, wait_ms: int = 5000) -> tuple[int, str, str]:
    """用 Playwright + 本机 Chrome 打开页面，返回 (status, html, title)。"""
    from playwright.async_api import async_playwright

    chrome = chrome_path_or_none()
    async with async_playwright() as p:
        launch_kwargs: dict[str, Any] = {
            "headless": not headed,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        }
        if chrome:
            launch_kwargs["executable_path"] = chrome
        browser = await p.chromium.launch(**launch_kwargs)
        context = await browser.new_context(
            locale="de-DE",
            timezone_id="Europe/Berlin",
            viewport={"width": 1366, "height": 768},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()
        await page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        resp = await page.goto(url, wait_until="domcontentloaded", timeout=90000)
        await page.wait_for_timeout(wait_ms)
        # 若出现验证码且 headed，多等一会方便人工通过
        title = await page.title()
        html = await page.content()
        if looks_like_captcha(html, title) and headed:
            logger.warning("检测到验证码，headed 模式下额外等待 45 秒，请在浏览器窗口完成验证…")
            await page.wait_for_timeout(45000)
            title = await page.title()
            html = await page.content()
        status = resp.status if resp else 0
        await browser.close()
        return status, html, title


# ── Parsers ─────────────────────────────────────────────────────────


def extract_mediamarkt_price(html: str) -> dict:
    """从 MediaMarkt/Saturn 商品页 HTML 提取价格。"""
    result: dict[str, Any] = {
        "price": None,
        "strike_price": None,
        "currency": "EUR",
        "availability": "",
        "title": "",
    }

    # JSON-LD Product
    for m in re.finditer(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.S | re.I,
    ):
        raw = m.group(1).strip()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("@type") in ("Product", ["Product"]) or "Product" in str(item.get("@type")):
                result["title"] = item.get("name") or result["title"]
                offers = item.get("offers") or {}
                if isinstance(offers, list) and offers:
                    offers = offers[0]
                if isinstance(offers, dict):
                    result["price"] = parse_euro(offers.get("price") or offers.get("lowPrice"))
                    result["currency"] = offers.get("priceCurrency") or "EUR"
                    avail = offers.get("availability") or ""
                    result["availability"] = str(avail).split("/")[-1]
                break

    # __NEXT_DATA__ / 内嵌 JSON 兜底
    if result["price"] is None:
        for pat in (
            r'"price"\s*:\s*"?(?P<p>[\d.,]+)"?',
            r'"currentPrice"\s*:\s*(?P<p>[\d.]+)',
            r'"amount"\s*:\s*(?P<p>[\d.]+)',
            r'itemprop=["\']price["\'][^>]*content=["\'](?P<p>[\d.,]+)["\']',
        ):
            m = re.search(pat, html)
            if m:
                result["price"] = parse_euro(m.group("p"))
                if result["price"] is not None:
                    break

    if not result["title"]:
        m = re.search(r"<title>(.*?)</title>", html, re.I | re.S)
        if m:
            result["title"] = re.sub(r"\s+", " ", m.group(1)).strip()[:200]

    return result


def extract_klarna_mediamarkt_price(html: str) -> dict:
    """从 Klarna Shopping 页提取 MediaMarkt / Saturn 商家最低价。"""
    result: dict[str, Any] = {
        "price": None,
        "strike_price": None,
        "currency": "EUR",
        "availability": "",
        "title": "",
        "merchant": "",
    }

    # AggregateOffer 作兜底标题
    for m in re.finditer(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.S | re.I,
    ):
        try:
            data = json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Product":
            result["title"] = data.get("name") or result["title"]

    # merchantFilterOption: MediaMarkt / Saturn
    pattern = re.compile(
        r'\{\s*"type"\s*:\s*"merchantFilterOption"[^{}]*?"name"\s*:\s*"(?P<name>MediaMarkt|Saturn|saturn\.de|mediamarkt\.de)"'
        r'[^{}]*?"lowestPrice"\s*:\s*\{\s*"amount"\s*:\s*"(?P<amount>[\d.]+)"\s*,\s*"currency"\s*:\s*"(?P<cur>[A-Z]+)"',
        re.S,
    )
    # HTML 里可能是转义后的 JSON（无多余空白）
    pattern2 = re.compile(
        r'"type":"merchantFilterOption","id":"[^"]+","name":"(?P<name>MediaMarkt|Saturn)"'
        r',"count":\d+,"lowestPrice":\{"amount":"(?P<amount>[\d.]+)","currency":"(?P<cur>[A-Z]+)"\}'
    )

    candidates: list[tuple[str, float, str]] = []
    for pat in (pattern, pattern2):
        for m in pat.finditer(html):
            price = parse_euro(m.group("amount"))
            if price is not None:
                candidates.append((m.group("name"), price, m.group("cur")))

    # aria-label 兜底: Öffne das Angebot von MediaMarkt. Preis: 169,00 €.
    for m in re.finditer(
        r'aria-label="[^"]*?(MediaMarkt|Saturn)[^"]*?Preis:\s*([\d.,]+)\s*€',
        html,
        re.I,
    ):
        price = parse_euro(m.group(2))
        if price is not None:
            candidates.append((m.group(1), price, "EUR"))

    if candidates:
        # 优先 MediaMarkt，其次 Saturn；同商家取最低价
        mm = [c for c in candidates if "media" in c[0].lower()]
        sa = [c for c in candidates if "saturn" in c[0].lower()]
        chosen = min(mm or sa or candidates, key=lambda x: x[1])
        result["merchant"] = chosen[0]
        result["price"] = chosen[1]
        result["currency"] = chosen[2]
        result["availability"] = "listed"

    return result


def extract_idealo_mds_price(html: str) -> dict:
    """从 Idealo 报价页提取 MediaMarkt / Saturn 价格。"""
    result: dict[str, Any] = {
        "price": None,
        "strike_price": None,
        "currency": "EUR",
        "availability": "",
        "title": "",
        "merchant": "",
    }

    m = re.search(r"<title>(.*?)</title>", html, re.I | re.S)
    if m:
        result["title"] = re.sub(r"\s+", " ", m.group(1)).strip()[:200]

    prices: list[tuple[str, float]] = []

    for m in re.finditer(
        r'"shop_name":"(mediamarkt\.de|saturn\.de)"[^}]*?"price":([0-9.]+)',
        html,
    ):
        prices.append((m.group(1), float(m.group(2))))

    for m in re.finditer(
        r'price=([0-9.]+)&productid=\d+&sid=(285519|281846)',
        html,
    ):
        shop = "mediamarkt.de" if m.group(2) == IDEALO_SHOP_MEDIAMARKT else "saturn.de"
        prices.append((shop, float(m.group(1))))

    for m in re.finditer(
        r'sid=(285519|281846)&[^"]*?price=([0-9.]+)',
        html,
    ):
        shop = "mediamarkt.de" if m.group(1) == IDEALO_SHOP_MEDIAMARKT else "saturn.de"
        prices.append((shop, float(m.group(2))))

    if prices:
        mm = [p for p in prices if "mediamarkt" in p[0]]
        sa = [p for p in prices if "saturn" in p[0]]
        chosen = min(mm or sa or prices, key=lambda x: x[1])
        result["merchant"] = chosen[0]
        result["price"] = chosen[1]
        result["availability"] = "listed"

    return result


# ── Per-product fetch ───────────────────────────────────────────────


async def fetch_one(
    product: dict,
    source: str,
    headed: bool = False,
) -> dict:
    """抓取单个产品在指定数据源上的价格。"""
    sku = product.get("sku", "")
    name = product.get("name", "")
    record: dict[str, Any] = {
        "scraped_at": now_iso(),
        "sku": sku,
        "name": name,
        "mm_article_id": product.get("mm_article_id") or "",
        "source": source,
        "merchant": "",
        "price_eur": None,
        "strike_price_eur": None,
        "currency": "EUR",
        "availability": "",
        "title": "",
        "url": "",
        "status": "error",
        "error": "",
    }

    if source == "mediamarkt":
        url = product.get("mediamarkt_url") or product.get("saturn_url") or ""
        record["url"] = url
        if not url:
            record["error"] = "缺少 mediamarkt_url"
            return record
        try:
            status, html, title = await browser_get(url, headed=headed)
            if looks_like_captcha(html, title) or status == 403:
                record["error"] = f"MediaMarkt 验证码/拦截 (HTTP {status}, title={title!r})"
                record["status"] = "blocked"
                return record
            parsed = extract_mediamarkt_price(html)
            record.update(
                {
                    "merchant": "mediamarkt.de",
                    "price_eur": parsed.get("price"),
                    "strike_price_eur": parsed.get("strike_price"),
                    "currency": parsed.get("currency") or "EUR",
                    "availability": parsed.get("availability") or "",
                    "title": parsed.get("title") or name,
                    "status": "ok" if parsed.get("price") is not None else "no_price",
                    "error": "" if parsed.get("price") is not None else "未解析到价格",
                }
            )
        except Exception as exc:
            record["error"] = f"MediaMarkt 抓取失败: {exc}"
        return record

    if source == "klarna":
        url = product.get("klarna_url") or ""
        record["url"] = url
        if not url:
            record["error"] = "缺少 klarna_url"
            return record
        try:
            status, html = await http_get(url)
            if status >= 400 or looks_like_captcha(html):
                # 再试浏览器
                status, html, title = await browser_get(url, headed=headed)
                if looks_like_captcha(html, title) or status >= 400:
                    record["error"] = f"Klarna 访问失败 (HTTP {status})"
                    record["status"] = "blocked"
                    return record
            parsed = extract_klarna_mediamarkt_price(html)
            if parsed.get("price") is not None:
                record.update(
                    {
                        "merchant": parsed.get("merchant") or "",
                        "price_eur": parsed.get("price"),
                        "currency": parsed.get("currency") or "EUR",
                        "availability": parsed.get("availability") or "",
                        "title": parsed.get("title") or name,
                        "status": "ok",
                        "error": "",
                    }
                )
            else:
                # Klarna 页能打开，但当前没有 MDS 商家报价 → 视为“未上架/未挂价”
                record.update(
                    {
                        "merchant": "",
                        "price_eur": None,
                        "currency": "EUR",
                        "availability": "not_listed_on_mds",
                        "title": parsed.get("title") or name,
                        "status": "not_listed",
                        "error": "Klarna 比价页当前无 MediaMarkt/Saturn 报价（可能未上架或暂无挂价）",
                    }
                )
        except Exception as exc:
            record["error"] = f"Klarna 抓取失败: {exc}"
        return record

    if source == "idealo":
        url = product.get("idealo_url") or ""
        record["url"] = url
        if not url:
            record["error"] = "缺少 idealo_url"
            return record
        try:
            status, html = await http_get(url)
            if status >= 400 or looks_like_captcha(html):
                status, html, title = await browser_get(url, headed=headed)
                if looks_like_captcha(html, title) or status >= 400:
                    record["error"] = f"Idealo 访问失败 (HTTP {status})"
                    record["status"] = "blocked"
                    return record
            parsed = extract_idealo_mds_price(html)
            record.update(
                {
                    "merchant": parsed.get("merchant") or "",
                    "price_eur": parsed.get("price"),
                    "currency": "EUR",
                    "availability": parsed.get("availability") or "",
                    "title": parsed.get("title") or name,
                    "status": "ok" if parsed.get("price") is not None else "no_price",
                    "error": ""
                    if parsed.get("price") is not None
                    else "Idealo 页未见 MediaMarkt/Saturn 报价",
                }
            )
        except Exception as exc:
            record["error"] = f"Idealo 抓取失败: {exc}"
        return record

    record["error"] = f"未知数据源: {source}"
    return record


async def fetch_with_fallback(
    product: dict,
    preferred: str,
    headed: bool = False,
) -> dict:
    """按优先级尝试多个数据源。"""
    if preferred == "auto":
        order = ["klarna", "idealo", "mediamarkt"]
    else:
        order = [preferred]
        for alt in ("klarna", "idealo", "mediamarkt"):
            if alt not in order:
                order.append(alt)

    last: dict = {}
    for source in order:
        # 没有对应 URL 就跳过
        if source == "mediamarkt" and not (product.get("mediamarkt_url") or product.get("saturn_url")):
            continue
        if source == "klarna" and not product.get("klarna_url"):
            continue
        if source == "idealo" and not product.get("idealo_url"):
            continue

        logger.info(f"[{product.get('sku')}] 尝试数据源: {source}")
        record = await fetch_one(product, source=source, headed=headed)
        last = record
        if record.get("status") == "ok" and record.get("price_eur") is not None:
            return record
        # Klarna/Idealo 明确确认 MDS 未挂价时，不必再撞 MediaMarkt 验证码
        if record.get("status") == "not_listed" and source in ("klarna", "idealo"):
            logger.info(f"[{product.get('sku')}] {source} 确认 MDS 当前未挂价，停止降级")
            return record
        logger.warning(
            f"[{product.get('sku')}] {source} 未成功: {record.get('status')} {record.get('error')}"
        )
        await asyncio.sleep(1.2)
    return last


def append_history(records: list[dict], path: Path = HISTORY_JSONL) -> None:
    """追加写入历史 JSONL，便于做价格曲线。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for row in records:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def export_reports(
    records: list[dict],
    stamp: str,
    desktop_xlsx: Optional[str] = None,
    write_desktop: bool = False,
) -> dict[str, Path]:
    """导出 CSV / Excel / 最新快照 JSON；可选写回桌面原表。"""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    fields = [
        "scraped_at",
        "sku",
        "name",
        "mm_article_id",
        "merchant",
        "price_eur",
        "strike_price_eur",
        "currency",
        "availability",
        "source",
        "status",
        "url",
        "title",
        "error",
    ]

    csv_path = REPORT_DIR / f"cosori_mds_prices_{stamp}.csv"
    xlsx_path = REPORT_DIR / f"cosori_mds_prices_{stamp}.xlsx"
    latest_json = DATA_DIR / "cosori_mds_latest.json"
    latest_csv = REPORT_DIR / "cosori_mds_prices_latest.csv"

    exporter = DataExporter()
    exporter.records_to_xlsx(records, output_path=xlsx_path, fields=fields, sheet_name="MDS_Prices")

    import csv as csv_mod

    for out in (csv_path, latest_csv):
        with out.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv_mod.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)

    latest_json.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    append_history(records)

    outputs: dict[str, Path] = {
        "csv": csv_path,
        "xlsx": xlsx_path,
        "latest_json": latest_json,
        "latest_csv": latest_csv,
    }

    if write_desktop or desktop_xlsx:
        # scripts/ 与当前文件同目录，直接按路径导入，避免包名问题
        import importlib.util

        updater_path = Path(__file__).resolve().parent / "desktop_xlsx_updater.py"
        spec = importlib.util.spec_from_file_location("desktop_xlsx_updater", updater_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"无法加载桌面更新模块: {updater_path}")
        updater = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(updater)

        target = updater.resolve_or_create_desktop_xlsx(desktop_xlsx or None)
        updater.update_desktop_xlsx(records, target)
        outputs["desktop_xlsx"] = target
        logger.info(f"已同步桌面价格表: {target}")

    logger.info(f"已导出: {csv_path.name}, {xlsx_path.name}, {latest_json.name}")
    return outputs


async def run_once(args: argparse.Namespace) -> list[dict]:
    """执行一轮价格采集。"""
    products = load_products(Path(args.products_file))
    logger.info(f"本轮追踪 {len(products)} 个 COSORI 产品，source={args.source}")

    records: list[dict] = []
    for i, product in enumerate(products, start=1):
        logger.info(f"({i}/{len(products)}) {product.get('sku')} {product.get('name')}")
        record = await fetch_with_fallback(product, preferred=args.source, headed=args.headed)
        records.append(record)
        price = record.get("price_eur")
        logger.info(
            f"  -> {record.get('status')} | {record.get('merchant')} | "
            f"{price if price is not None else '-'} EUR | via {record.get('source')}"
        )
        await asyncio.sleep(args.delay)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    export_reports(
        records,
        stamp,
        desktop_xlsx=args.desktop_xlsx_path,
        write_desktop=args.desktop_xlsx,
    )

    ok = sum(1 for r in records if r.get("status") == "ok")
    listed = sum(1 for r in records if r.get("status") == "not_listed")
    logger.info(f"本轮完成: 有价 {ok}/{len(records)}，MDS未挂价 {listed}/{len(records)}")
    return records


def build_parser() -> argparse.ArgumentParser:
    """命令行参数。"""
    p = argparse.ArgumentParser(description="COSORI MDS (MediaMarkt/Saturn) 价格循环追踪")
    p.add_argument(
        "--source",
        default="auto",
        choices=["auto", "klarna", "idealo", "mediamarkt"],
        help="数据源；auto=Klarna→Idealo→MediaMarkt 自动降级",
    )
    p.add_argument(
        "--products-file",
        default=str(PRODUCTS_FILE),
        help="产品清单 JSON 路径",
    )
    p.add_argument("--interval-minutes", type=float, default=0, help=">0 时按分钟循环")
    p.add_argument("--max-runs", type=int, default=0, help="循环最大次数，0=不限")
    p.add_argument("--delay", type=float, default=1.5, help="产品之间间隔秒数")
    p.add_argument("--headed", action="store_true", help="有头浏览器（方便人工过验证码）")
    p.add_argument(
        "--desktop-xlsx",
        action="store_true",
        help="把本轮结果写回 Windows 桌面的 COSORI MDS xlsx（按原表格式）",
    )
    p.add_argument(
        "--desktop-xlsx-path",
        default="",
        help="显式指定桌面/任意路径的目标 xlsx；可与 --desktop-xlsx 联用",
    )
    return p


async def async_main(args: argparse.Namespace) -> None:
    """异步入口。"""
    if args.interval_minutes and args.interval_minutes > 0:
        scheduler = IntervalScheduler(
            ScheduleConfig(
                interval_minutes=args.interval_minutes,
                run_immediately=True,
                max_runs=args.max_runs or None,
            )
        )

        async def job():
            await run_once(args)

        await scheduler.run(job)
    else:
        await run_once(args)


def main() -> None:
    """CLI 入口。"""
    args = build_parser().parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
