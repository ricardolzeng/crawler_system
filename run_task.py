# -*- coding: utf-8 -*-
"""
业务任务入口
============
面向非技术同事的命令行入口：选择站点画像、提供 URL/关键词，
程序自动采集、去重，并生成 .docx 与 .xlsx 报告。

示例:
    python run_task.py --profile cnn --url https://edition.cnn.com/world
    python run_task.py --profile amazon_us --keyword "air fryer" --zipcode 10001
    python run_task.py --profile bild --urls-file urls.txt --interval-minutes 60
"""

import argparse
import asyncio
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

from loguru import logger

from main import CrawlerOrchestrator
from parser.site_extractors import (
    extract_amazon_product,
    extract_amazon_search_results,
    extract_news_article,
)
from scheduler.interval_scheduler import IntervalScheduler, ScheduleConfig
from site_profiles import get_site_profile, list_site_profiles
from storage.exporters import DataExporter
from config import REPORT_DIR


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器。"""
    parser = argparse.ArgumentParser(description="Crawler System 业务采集入口")
    parser.add_argument("--profile", required=True, choices=list_site_profiles(), help="站点画像")
    parser.add_argument("--url", action="append", default=[], help="待采集 URL，可多次传入")
    parser.add_argument("--urls-file", help="URL 文本文件，每行一个 URL")
    parser.add_argument("--keyword", action="append", default=[], help="Amazon 搜索关键词，可多次传入")
    parser.add_argument("--zipcode", default="", help="Amazon 地区邮编，仅记录在任务元数据中")
    parser.add_argument("--strategy", default="auto", choices=["auto", "light", "medium", "heavy", "ultra"])
    parser.add_argument("--proxy", action="append", default=[], help="代理地址，可多次传入")
    parser.add_argument("--proxies-file", help="代理文本文件，每行一个代理")
    parser.add_argument("--limit", type=int, default=0, help="本轮最大记录数，0 表示使用站点默认值")
    parser.add_argument("--interval-minutes", type=float, default=0, help="大于 0 时按分钟循环运行")
    parser.add_argument("--max-runs", type=int, default=0, help="定时模式最大运行次数，0 表示不限")
    parser.add_argument("--report-title", default="", help="报告标题")
    return parser


def load_lines(path: str) -> list[str]:
    """读取非空文本行。"""
    if not path:
        return []
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")
    return [line.strip() for line in file_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_urls(args: argparse.Namespace) -> list[str]:
    """根据 URL 文件、URL 参数和关键词生成任务 URL。"""
    profile = get_site_profile(args.profile)
    if profile is None:
        raise ValueError(f"未知站点画像: {args.profile}")

    urls = list(args.url)
    urls.extend(load_lines(args.urls_file))

    if profile.name == "amazon_us":
        urls.extend(f"https://www.amazon.com/s?k={quote_plus(keyword)}" for keyword in args.keyword)
    elif profile.name == "amazon_de":
        urls.extend(f"https://www.amazon.de/s?k={quote_plus(keyword)}" for keyword in args.keyword)
    elif args.keyword:
        logger.warning("非 Amazon profile 暂不支持 keyword 自动生成 URL，已忽略 keyword")

    seen = set()
    unique_urls = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique_urls.append(url)
    return unique_urls


def build_proxies(args: argparse.Namespace) -> list[str]:
    """读取代理参数。"""
    proxies = list(args.proxy)
    proxies.extend(load_lines(args.proxies_file))
    return proxies


def extract_records(profile_name: str, html: str, url: str, zipcode: str = "") -> list[dict]:
    """按站点画像提取记录。"""
    profile = get_site_profile(profile_name)
    if profile is None:
        return []

    if profile.category == "amazon":
        records = extract_amazon_search_results(html, url)
        if not records:
            product = extract_amazon_product(html, url=url)
            records = [product] if product else []
        for record in records:
            record["site_profile"] = profile.name
            record["country"] = profile.country
            if zipcode:
                record["zipcode"] = zipcode
        return records

    article = extract_news_article(html, url=url)
    if article:
        article["site_profile"] = profile.name
        article["country"] = profile.country
        return [article]
    return []


async def run_once(args: argparse.Namespace) -> list[dict]:
    """执行一轮采集并生成报告。"""
    profile = get_site_profile(args.profile)
    if profile is None:
        raise ValueError(f"未知站点画像: {args.profile}")

    urls = build_urls(args)
    if not urls:
        raise ValueError("没有可采集的 URL，请传入 --url、--urls-file 或 Amazon --keyword")

    limit = args.limit or profile.max_items_per_run
    orchestrator = CrawlerOrchestrator(
        strategy=args.strategy,
        proxies=build_proxies(args),
        site_profile=profile,
    )

    new_records = []
    for url in urls:
        if len(new_records) >= limit:
            break
        try:
            html = await orchestrator.fetch_page(url)
        except Exception as exc:
            logger.error(f"URL 采集失败: {url} ({exc})")
            continue

        records = extract_records(profile.name, html, url, zipcode=args.zipcode)
        for record in records:
            if len(new_records) >= limit:
                break
            stored = await orchestrator.pipeline.process(record, source=profile.name)
            if stored:
                new_records.append(record)

    exporter = DataExporter()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    title = args.report_title or f"{profile.name} 采集报告"
    fields = list(profile.report_fields) if profile.report_fields else None
    exporter.records_to_xlsx(
        new_records,
        output_path=REPORT_DIR / f"{profile.name}_{stamp}.xlsx",
        fields=fields,
        sheet_name=profile.name,
    )
    exporter.records_to_docx(
        new_records,
        output_path=REPORT_DIR / f"{profile.name}_{stamp}.docx",
        title=title,
        fields=fields,
    )
    logger.info(f"本轮新增 {len(new_records)} 条记录")
    return new_records


async def async_main(args: argparse.Namespace):
    """异步入口。"""
    if args.interval_minutes > 0:
        scheduler = IntervalScheduler(
            ScheduleConfig(
                interval_minutes=args.interval_minutes,
                run_immediately=True,
                max_runs=args.max_runs or None,
            )
        )
        await scheduler.run(lambda: run_once(args))
    else:
        await run_once(args)


def main():
    """命令行入口。"""
    args = build_parser().parse_args()
    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
