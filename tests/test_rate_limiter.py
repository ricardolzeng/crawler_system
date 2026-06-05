# -*- coding: utf-8 -*-
"""测试频率限制器。"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


def test_rate_limiter_init():
    """测试频率限制器初始化。"""
    from scheduler.rate_limiter import RateLimiter

    limiter = RateLimiter(rate=10.0, burst=5)
    assert limiter.rate == 10.0
    assert limiter.available_tokens > 0


@pytest.mark.asyncio
async def test_rate_limiter_acquire():
    """测试令牌获取不阻塞（高 burst 时）。"""
    from scheduler.rate_limiter import RateLimiter

    limiter = RateLimiter(rate=100.0, burst=100)
    start = time.monotonic()
    await limiter.acquire()
    elapsed = time.monotonic() - start
    assert elapsed < 0.1


def test_rate_limiter_set_rate():
    """测试动态调整速率。"""
    from scheduler.rate_limiter import RateLimiter

    limiter = RateLimiter(rate=1.0)
    limiter.rate = 5.0
    assert limiter.rate == 5.0