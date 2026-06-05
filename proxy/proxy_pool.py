# -*- coding: utf-8 -*-
"""
代理池管理
==========
提供代理的获取、验证、轮换和评分机制。
基于评分算法自动选择最优代理，支持失败计数和自动淘汰。
"""

import asyncio
import random
import time
from dataclasses import dataclass, field
from typing import Optional

import aiohttp
from loguru import logger


@dataclass
class ProxyItem:
    """代理条目数据类。

    包含代理地址、失败计数、响应时间和最后使用时间等信息。
    """

    proxy: str
    """代理地址，格式如 'http://127.0.0.1:8080'。"""
    fail_count: int = 0
    """失败计数，达到阈值后自动淘汰。"""
    last_used: float = 0.0
    """最后使用时间（Unix 时间戳）。"""
    response_time: float = 999.0
    """平均响应时间（秒）。"""
    success_count: int = 0
    """成功次数。"""


class ProxyPool:
    """代理池管理器。

    提供代理获取（最优选择）、成功/失败上报、代理验证和自动淘汰功能。
    线程安全，支持异步并发访问。
    """

    def __init__(self, proxies: list[str], max_fail: int = 3):
        """初始化代理池。

        Args:
            proxies: 初始代理列表。
            max_fail: 最大失败次数阈值，超过后自动淘汰。
        """
        self._pool = [ProxyItem(proxy=p) for p in proxies]
        self._max_fail = max_fail
        self._lock = asyncio.Lock()

    async def get_best(self) -> Optional[str]:
        """获取当前最优代理。

        选择失败次数最少、响应时间最短的代理。

        Returns:
            代理地址字符串，无可用代理时返回 None。
        """
        async with self._lock:
            available = [p for p in self._pool if p.fail_count < self._max_fail]
            if not available:
                logger.error("无可用代理")
                return None
            available.sort(key=lambda p: (p.fail_count, p.response_time))
            best = available[0]
            best.last_used = time.time()
            return best.proxy

    async def get_random(self) -> Optional[str]:
        """随机获取一个可用代理。

        增加代理使用的多样性，降低单代理被封风险。

        Returns:
            代理地址字符串，无可用代理时返回 None。
        """
        async with self._lock:
            available = [p for p in self._pool if p.fail_count < self._max_fail]
            if not available:
                return None
            chosen = random.choice(available)
            chosen.last_used = time.time()
            return chosen.proxy

    async def report_success(self, proxy: str, response_time: float = 0.0):
        """上报代理使用成功。

        降低失败计数，更新响应时间。

        Args:
            proxy: 代理地址。
            response_time: 本次请求响应时间。
        """
        async with self._lock:
            for item in self._pool:
                if item.proxy == proxy:
                    item.fail_count = max(0, item.fail_count - 1)
                    item.success_count += 1
                    if response_time > 0:
                        item.response_time = (
                            item.response_time * 0.7 + response_time * 0.3
                        )
                    return

    async def report_failure(self, proxy: str):
        """上报代理使用失败。

        增加失败计数，达到阈值后自动标记为不可用。

        Args:
            proxy: 代理地址。
        """
        async with self._lock:
            for item in self._pool:
                if item.proxy == proxy:
                    item.fail_count += 1
                    logger.warning(
                        f"代理失败 ({item.fail_count}/{self._max_fail}): {proxy}"
                    )
                    return

    async def add_proxy(self, proxy: str):
        """添加新代理到池中。

        Args:
            proxy: 代理地址。
        """
        async with self._lock:
            if not any(p.proxy == proxy for p in self._pool):
                self._pool.append(ProxyItem(proxy=proxy))
                logger.info(f"新增代理: {proxy}")

    async def remove_proxy(self, proxy: str):
        """从代理池中移除指定代理。

        Args:
            proxy: 代理地址。
        """
        async with self._lock:
            self._pool = [p for p in self._pool if p.proxy != proxy]
            logger.info(f"移除代理: {proxy}")

    async def validate_proxy(
        self,
        proxy: str,
        test_url: str = "https://httpbin.org/ip",
        timeout: int = 10,
    ) -> bool:
        """验证代理是否可用。

        通过请求测试 URL 验证代理连通性。

        Args:
            proxy: 代理地址。
            test_url: 验证用的测试 URL。
            timeout: 超时时间（秒）。

        Returns:
            True 表示代理可用。
        """
        try:
            start = time.time()
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    test_url,
                    proxy=proxy,
                    timeout=aiohttp.ClientTimeout(total=timeout),
                ) as resp:
                    if resp.status == 200:
                        elapsed = time.time() - start
                        await self.report_success(proxy, elapsed)
                        return True
        except Exception:
            pass
        await self.report_failure(proxy)
        return False

    @property
    def active_count(self) -> int:
        """当前可用代理数量。

        Returns:
            可用代理数。
        """
        return len([p for p in self._pool if p.fail_count < self._max_fail])

    @property
    def total_count(self) -> int:
        """代理池中代理总数。

        Returns:
            代理总数。
        """
        return len(self._pool)