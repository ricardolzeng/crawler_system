# -*- coding: utf-8 -*-
"""
爬虫系统入口 — Windows 适配版
===============================
CrawlerOrchestrator 根据目标网站反爬强度自动选择策略组合。
L1 基础: TLS 指纹伪装 (curl_cffi)
L2 中等: TLS + 代理轮换
L3 强:   完整浏览器 + stealth JS
L4 极强: 浏览器 + 行为模拟 + 验证码解决
"""

import asyncio
import sys
from typing import Callable, Optional

from loguru import logger

from core.http_client import TLSClient
from core.browser_engine import StealthBrowser
from anti_detect.behavior_sim import HumanBehaviorSimulator
from proxy.proxy_pool import ProxyPool
from scheduler.rate_limiter import RateLimiter
from scheduler.retry_manager import smart_retry
from parser.adaptive_parser import AdaptiveParser
from storage.pipeline import DataPipeline
from monitor.health_checker import HealthChecker
from monitor.alert import AlertManager, AlertLevel
from config import LOG_FILE, LOG_FORMAT, LOG_ROTATION, LOG_RETENTION

# ── Loguru 日志配置 ──────────────────────────────────────────────────
logger.remove()
logger.add(
    LOG_FILE,
    format=LOG_FORMAT,
    rotation=LOG_ROTATION,
    retention=LOG_RETENTION,
    level="DEBUG",
    encoding="utf-8",
)
logger.add(sys.stderr, format=LOG_FORMAT, level="INFO")


class CrawlerOrchestrator:
    """爬虫编排器 — 根据反爬强度自动选择策略。

    策略级别:
        LIGHT  — TLS 指纹伪装 (curl_cffi)
        MEDIUM — TLS + 代理轮换
        HEAVY  — 完整浏览器 + stealth + 行为模拟
        ULTRA  — HEAVY + 验证码解决
    """

    STRATEGY_LIGHT = "light"
    STRATEGY_MEDIUM = "medium"
    STRATEGY_HEAVY = "heavy"
    STRATEGY_ULTRA = "ultra"

    def __init__(
        self,
        strategy: str = STRATEGY_MEDIUM,
        proxies: Optional[list[str]] = None,
    ):
        """初始化爬虫编排器。

        Args:
            strategy: 反爬策略级别。
            proxies: 初始代理列表。
        """
        self.strategy = strategy
        self.http_client = TLSClient()
        self.browser_engine = StealthBrowser()
        self.behavior = HumanBehaviorSimulator()
        self.proxy_pool = ProxyPool(proxies=proxies or [])
        self.rate_limiter = RateLimiter()
        self.pipeline = DataPipeline()
        self.health = HealthChecker()
        self.alert = AlertManager()
        logger.info(f"爬虫编排器初始化完成，策略: {strategy}")

    @smart_retry(max_retries=3, base_delay=2.0)
    async def fetch_page(self, url: str) -> str:
        """获取页面 HTML — 根据策略自动选择获取方式。

        Args:
            url: 目标 URL。

        Returns:
            页面 HTML 字符串。
        """
        await self.rate_limiter.acquire()

        if self.strategy in (self.STRATEGY_LIGHT, self.STRATEGY_MEDIUM):
            proxy = None
            if self.strategy == self.STRATEGY_MEDIUM:
                proxy = await self.proxy_pool.get_best()
            try:
                resp = await self.http_client.get(url, proxy=proxy)
                self.health.record_success()
                return resp.text
            except Exception as e:
                self.health.record_failure()
                if proxy:
                    await self.proxy_pool.report_failure(proxy)
                raise

        else:  # HEAVY / ULTRA
            proxy = await self.proxy_pool.get_best() if self.proxy_pool.active_count > 0 else None
            browser = await self.browser_engine.create(proxy=proxy)
            try:
                page = await self.browser_engine.new_stealth_page(browser)
                await page.get(url)
                await self.behavior.human_scroll(page)
                await self.behavior.random_delay(1, 3)
                html = await page.content()
                self.health.record_success()
                return html
            except Exception as e:
                self.health.record_failure()
                if proxy:
                    await self.proxy_pool.report_failure(proxy)
                raise
            finally:
                await browser.stop()

    async def run(
        self,
        urls: list[str],
        parse_func: Callable[[AdaptiveParser], dict],
    ) -> list[dict]:
        """并发爬取多个 URL。

        Args:
            urls: 目标 URL 列表。
            parse_func: 解析函数，接收 AdaptiveParser 实例返回数据字典。

        Returns:
            成功爬取的数据列表。
        """
        logger.info(f"开始爬取 {len(urls)} 个 URL，策略: {self.strategy}")
        tasks = [self._crawl_one(url, parse_func) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        valid = []
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                logger.error(f"URL {urls[i]} 爬取失败: {r}")
            elif r is not None:
                valid.append(r)

        logger.info(f"爬取完成，成功 {len(valid)}/{len(urls)} 条")
        logger.info(f"健康状态: {self.health.summary()}")
        return valid

    async def _crawl_one(
        self,
        url: str,
        parse_func: Callable[[AdaptiveParser], dict],
    ) -> Optional[dict]:
        """爬取单个 URL 并解析。

        Args:
            url: 目标 URL。
            parse_func: 解析函数。

        Returns:
            解析后的数据字典，失败返回 None。
        """
        html = await self.fetch_page(url)
        parser = AdaptiveParser(html)
        data = parse_func(parser)
        if data:
            await self.pipeline.process(data, source=url)
        return data


async def main():
    """主入口 — 示例：使用 HEAVY 策略爬取产品列表。"""

    orchestrator = CrawlerOrchestrator(
        strategy=CrawlerOrchestrator.STRATEGY_HEAVY,
    )

    urls = ["https://httpbin.org/html"]

    def parse(parser: AdaptiveParser) -> dict:
        """示例解析函数 — 提取页面标题和文本。

        Args:
            parser: 自适应解析器实例。

        Returns:
            包含 title 和 content 的字典。
        """
        return {
            "title": parser.extract_with_fallback(
                [".title", "//h1", "//title"],
                default="No Title",
            ),
            "content": parser.extract_with_fallback(
                [".content", "//body//p"],
                default="",
            ),
        }

    results = await orchestrator.run(urls, parse)
    print(f"\n采集完成，共 {len(results)} 条数据")
    for item in results:
        print(f"  - {item.get('title', 'N/A')[:50]}")


if __name__ == "__main__":
    # ⚠️ Windows 必须: nodriver 和 aiohttp 需要 SelectorEventLoop
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())