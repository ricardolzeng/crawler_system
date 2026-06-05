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
import time
from typing import Callable, Optional

from loguru import logger

from core.http_client import TLSClient
from core.response_classifier import (
    ResponseCategory,
    ResponseSignal,
    classify_response,
)
from anti_detect.behavior_sim import HumanBehaviorSimulator
from proxy.proxy_pool import ProxyPool
from scheduler.rate_limiter import RateLimiter
from scheduler.retry_manager import smart_retry
from parser.adaptive_parser import AdaptiveParser
from storage.pipeline import DataPipeline
from monitor.health_checker import HealthChecker
from monitor.alert import AlertManager, AlertLevel
from site_profiles import SiteProfile, get_site_profile, match_site_profile
from config import LOG_FILE, LOG_FORMAT, LOG_ROTATION, LOG_RETENTION, MAX_CONCURRENCY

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
    STRATEGY_AUTO = "auto"

    def __init__(
        self,
        strategy: str = STRATEGY_MEDIUM,
        proxies: Optional[list[str]] = None,
        site_profile: Optional[SiteProfile | str] = None,
        max_concurrency: int = MAX_CONCURRENCY,
    ):
        """初始化爬虫编排器。

        Args:
            strategy: 反爬策略级别。
            proxies: 初始代理列表。
        """
        if isinstance(site_profile, str):
            site_profile = get_site_profile(site_profile)
        self.site_profile = site_profile
        self.strategy = strategy
        self.http_client = TLSClient()
        self.browser_engine = None
        self.behavior = HumanBehaviorSimulator()
        self.proxy_pool = ProxyPool(proxies=proxies or [])
        rate = site_profile.default_rate_rps if site_profile else None
        self.rate_limiter = RateLimiter(rate=rate) if rate else RateLimiter()
        self._semaphore = asyncio.Semaphore(
            site_profile.default_concurrency if site_profile else max_concurrency
        )
        self.pipeline = DataPipeline()
        self.health = HealthChecker()
        self.alert = AlertManager()
        profile_name = site_profile.name if site_profile else "generic"
        logger.info(f"爬虫编排器初始化完成，策略: {strategy}, 站点画像: {profile_name}")

    @smart_retry(max_retries=3, base_delay=2.0)
    async def fetch_page(self, url: str) -> str:
        """获取页面 HTML — 根据策略自动选择获取方式。

        Args:
            url: 目标 URL。

        Returns:
            页面 HTML 字符串。
        """
        await self.rate_limiter.acquire()

        strategy = self._strategy_for_url(url)
        if strategy == self.STRATEGY_AUTO:
            try:
                return await self._fetch_http(url, use_proxy=self.proxy_pool.active_count > 0)
            except RuntimeError as exc:
                if "escalate_browser" not in str(exc):
                    raise
                logger.info(f"HTTP 模式触发升级浏览器: {url}")
                return await self._fetch_browser(url)

        if strategy in (self.STRATEGY_LIGHT, self.STRATEGY_MEDIUM):
            return await self._fetch_http(url, use_proxy=strategy == self.STRATEGY_MEDIUM)

        return await self._fetch_browser(url)

    async def _fetch_http(self, url: str, use_proxy: bool = False) -> str:
        """使用 curl_cffi 获取页面，并将响应分类信号反馈到调度器。"""
        proxy = None
        if use_proxy:
            proxy = await self.proxy_pool.get_best()
            if proxy is None and self.proxy_pool.total_count > 0:
                self.alert.alert_proxy_exhausted()
        start = time.monotonic()
        signal_handled = False
        try:
            resp = await self.http_client.get(url, proxy=proxy)
            elapsed = time.monotonic() - start
            html = resp.text
            signal = classify_response(
                html,
                status_code=getattr(resp, "status_code", 0) or 0,
                url=url,
            )
            await self._handle_signal(url, signal, proxy=proxy, response_time=elapsed)
            signal_handled = True
            if signal.is_success:
                return html
            raise RuntimeError(
                f"{signal.category.value}:{signal.reason}:"
                f"{'escalate_browser' if signal.should_escalate_browser else 'retry'}"
            )
        except Exception:
            if proxy and not signal_handled:
                await self.proxy_pool.report_failure(proxy)
            raise

    async def _fetch_browser(self, url: str) -> str:
        """使用浏览器模式获取页面，并做行为模拟和响应分类。"""
        proxy = await self.proxy_pool.get_best() if self.proxy_pool.active_count > 0 else None
        start = time.monotonic()
        browser_engine = self._get_browser_engine()
        browser = await browser_engine.create(proxy=proxy)
        signal_handled = False
        try:
            page = await browser_engine.new_stealth_page(browser)
            await page.get(url)
            await self.behavior.human_scroll(page)
            await self.behavior.random_delay(1, 3)
            html = await page.content()
            elapsed = time.monotonic() - start
            signal = classify_response(html, status_code=200, url=url)
            await self._handle_signal(url, signal, proxy=proxy, response_time=elapsed)
            signal_handled = True
            if signal.is_success:
                return html
            raise RuntimeError(f"{signal.category.value}:{signal.reason}")
        except Exception:
            if proxy and not signal_handled:
                await self.proxy_pool.report_failure(proxy)
            raise
        finally:
            await browser.stop()

    def _get_browser_engine(self):
        """惰性加载浏览器引擎，避免 HTTP-only 任务依赖浏览器库。"""
        if self.browser_engine is None:
            from core.browser_engine import StealthBrowser

            self.browser_engine = StealthBrowser()
        return self.browser_engine

    async def _handle_signal(
        self,
        url: str,
        signal: ResponseSignal,
        proxy: Optional[str] = None,
        response_time: float = 0.0,
    ):
        """将响应分类信号反馈给健康监控、代理池、告警和限速器。"""
        if signal.is_success:
            self.health.record_success(response_time=response_time)
            if proxy:
                await self.proxy_pool.report_success(proxy, response_time=response_time)
            return

        is_ban = signal.category in (
            ResponseCategory.BLOCKED,
            ResponseCategory.RATE_LIMITED,
            ResponseCategory.CHALLENGE,
        )
        is_captcha = signal.category == ResponseCategory.CAPTCHA
        self.health.record_failure(is_ban=is_ban, is_captcha=is_captcha)

        if proxy and signal.should_rotate_proxy:
            await self.proxy_pool.report_failure(proxy)

        if signal.should_slow_down:
            self.rate_limiter.rate = max(0.1, self.rate_limiter.rate * 0.5)
            logger.warning(f"已降速至 {self.rate_limiter.rate:.2f} RPS: {signal.reason}")

        if is_captcha:
            self.alert.alert_captcha(url, captcha_type=signal.category.value)
        elif is_ban:
            self.alert.alert_ban(url, signal.status_code)
        elif signal.category == ResponseCategory.EMPTY:
            self.alert.alert(
                f"页面为空或过短: {url}",
                level=AlertLevel.WARNING,
                dedup_key=f"empty:{url[:50]}",
            )

    def _strategy_for_url(self, url: str) -> str:
        """按显式策略或站点画像选择策略。"""
        if self.strategy != self.STRATEGY_AUTO:
            return self.strategy
        profile = self.site_profile or match_site_profile(url)
        return profile.default_strategy if profile else self.STRATEGY_LIGHT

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
        tasks = [self._crawl_one_limited(url, parse_func) for url in urls]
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

    async def _crawl_one_limited(
        self,
        url: str,
        parse_func: Callable[[AdaptiveParser], dict],
    ) -> Optional[dict]:
        """带并发限制的单 URL 任务包装。"""
        async with self._semaphore:
            return await self._crawl_one(url, parse_func)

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