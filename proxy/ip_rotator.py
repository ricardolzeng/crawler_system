# -*- coding: utf-8 -*-
"""
IP 轮换调度策略
================
实现多种 IP 轮换策略：固定间隔轮换、按请求数轮换、按时间窗口轮换。
配合 ProxyPool 使用，自动切换代理以规避 IP 封禁。
"""

import asyncio
import time
from enum import Enum
from typing import Optional

from loguru import logger

from proxy.proxy_pool import ProxyPool


class RotationStrategy(Enum):
    """IP 轮换策略枚举。"""

    ROUND_ROBIN = "round_robin"
    """轮询模式 — 依次使用每个代理。"""
    REQUEST_BASED = "request_based"
    """按请求数轮换 — 单个代理使用 N 次后切换。"""
    TIME_BASED = "time_based"
    """按时间轮换 — 单个代理使用 N 秒后切换。"""
    RANDOM = "random"
    """随机轮换 — 每次随机选择一个可用代理。"""


class IPRotator:
    """IP 轮换调度器。

    支持轮询、按请求数、按时间和随机四种轮换策略。
    与 ProxyPool 配合使用，提供透明的 IP 切换能力。
    """

    def __init__(
        self,
        proxy_pool: ProxyPool,
        strategy: RotationStrategy = RotationStrategy.ROUND_ROBIN,
        max_requests_per_ip: int = 10,
        max_time_per_ip: float = 60.0,
    ):
        """初始化 IP 轮换器。

        Args:
            proxy_pool: 代理池实例。
            strategy: 轮换策略。
            max_requests_per_ip: 单 IP 最大请求数（REQUEST_BASED 模式）。
            max_time_per_ip: 单 IP 最大使用时间秒（TIME_BASED 模式）。
        """
        self._pool = proxy_pool
        self._strategy = strategy
        self._max_requests = max_requests_per_ip
        self._max_time = max_time_per_ip
        self._current_proxy: Optional[str] = None
        self._request_count: int = 0
        self._proxy_start_time: float = 0.0
        self._index: int = 0
        self._lock = asyncio.Lock()

    async def get_proxy(self) -> Optional[str]:
        """根据当前策略获取下一个代理。

        Returns:
            代理地址字符串，无可用代理时返回 None。
        """
        async with self._lock:
            if self._strategy == RotationStrategy.ROUND_ROBIN:
                return await self._round_robin()
            elif self._strategy == RotationStrategy.REQUEST_BASED:
                return await self._request_based()
            elif self._strategy == RotationStrategy.TIME_BASED:
                return await self._time_based()
            else:
                return await self._pool.get_random()

    async def _round_robin(self) -> Optional[str]:
        """轮询策略 — 依次返回下一个可用代理。"""
        available = [
            p for p in self._pool._pool
            if p.fail_count < self._pool._max_fail
        ]
        if not available:
            return None
        self._index = (self._index + 1) % len(available)
        proxy = available[self._index].proxy
        available[self._index].last_used = time.time()
        return proxy

    async def _request_based(self) -> Optional[str]:
        """按请求数轮换 — 达到阈值后切换代理。"""
        if (
            self._current_proxy is None
            or self._request_count >= self._max_requests
        ):
            self._current_proxy = await self._pool.get_best()
            self._request_count = 0
            if self._current_proxy:
                logger.debug(f"轮换代理（请求数）: {self._current_proxy}")
        self._request_count += 1
        return self._current_proxy

    async def _time_based(self) -> Optional[str]:
        """按时间轮换 — 超过时间窗口后切换代理。"""
        now = time.time()
        if (
            self._current_proxy is None
            or (now - self._proxy_start_time) >= self._max_time
        ):
            self._current_proxy = await self._pool.get_best()
            self._proxy_start_time = now
            if self._current_proxy:
                logger.debug(f"轮换代理（时间）: {self._current_proxy}")
        return self._current_proxy

    async def report_success(self, proxy: str, response_time: float = 0.0):
        """上报代理使用成功。

        Args:
            proxy: 代理地址。
            response_time: 响应时间。
        """
        await self._pool.report_success(proxy, response_time)

    async def report_failure(self, proxy: str):
        """上报代理使用失败，触发立即轮换。

        Args:
            proxy: 代理地址。
        """
        await self._pool.report_failure(proxy)
        self._current_proxy = None

    @property
    def strategy(self) -> RotationStrategy:
        """获取当前轮换策略。"""
        return self._strategy

    @strategy.setter
    def strategy(self, value: RotationStrategy):
        """修改轮换策略。

        Args:
            value: 新的轮换策略。
        """
        self._strategy = value
        logger.info(f"轮换策略切换为: {value.value}")