# -*- coding: utf-8 -*-
"""
频率控制与退避算法
===================
基于令牌桶算法实现请求频率控制，
支持突发流量、动态调整速率。
"""

import asyncio
import time

from config import RATE_LIMIT_RPS


class RateLimiter:
    """基于令牌桶算法的频率控制器。

    令牌以固定速率填充，每次请求消耗一个令牌。
    令牌不足时自动等待，支持突发流量（burst）。
    """

    def __init__(self, rate: float = RATE_LIMIT_RPS, burst: int = 5):
        """初始化频率限制器。

        Args:
            rate: 令牌填充速率（令牌/秒），即每秒允许的请求数。
            burst: 突发容量，允许短时超过 rate 的请求数。
        """
        self._rate = rate
        self._burst = burst
        self._tokens = float(burst)
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self):
        """获取一个令牌，无令牌时自动等待。

        每次请求前调用此方法，确保不超过频率限制。
        """
        async with self._lock:
            self._refill()
            if self._tokens < 1.0:
                wait_time = (1.0 - self._tokens) / self._rate
                await asyncio.sleep(wait_time)
                self._refill()
            self._tokens -= 1.0

    def _refill(self):
        """填充令牌桶。

        根据时间差计算应补充的令牌数，不超过 burst 上限。
        """
        now = time.monotonic()
        elapsed = now - self._last_refill
        refill_amount = elapsed * self._rate
        self._tokens = min(self._burst, self._tokens + refill_amount)
        self._last_refill = now

    @property
    def rate(self) -> float:
        """获取当前速率。

        Returns:
            令牌填充速率。
        """
        return self._rate

    @rate.setter
    def rate(self, value: float):
        """动态调整速率。

        Args:
            value: 新的速率值。
        """
        if value <= 0:
            raise ValueError("速率必须大于 0")
        self._rate = value

    @property
    def available_tokens(self) -> float:
        """获取当前可用令牌数。

        Returns:
            可用令牌数。
        """
        self._refill()
        return self._tokens