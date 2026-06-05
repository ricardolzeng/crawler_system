# -*- coding: utf-8 -*-
"""
智能重试管理器
===============
实现指数退避 + 随机抖动（Jitter）的重试策略，
支持可配置的重试次数、基础延迟和异常类型。
"""

import asyncio
import random
from functools import wraps
from typing import Optional, Type, Union

from loguru import logger

from config import RETRY_MAX, RETRY_BASE_DELAY


def smart_retry(
    max_retries: int = RETRY_MAX,
    base_delay: float = RETRY_BASE_DELAY,
    exceptions: Union[Type[Exception], tuple] = (Exception,),
    jitter: bool = True,
):
    """智能重试装饰器 — 指数退避 + 随机抖动。

    每次重试延迟 = base_delay * (2 ^ attempt) + random_jitter。
    抖动可防止惊群效应（thundering herd）。

    Args:
        max_retries: 最大重试次数。
        base_delay: 基础延迟（秒）。
        exceptions: 需要重试的异常类型。
        jitter: 是否启用随机抖动。

    Returns:
        装饰后的异步函数。
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        delay = base_delay * (2 ** attempt)
                        if jitter:
                            delay += random.uniform(0, delay * 0.5)
                        logger.warning(
                            f"[{func.__name__}] 第 {attempt + 1}/{max_retries + 1} 次失败: "
                            f"{e}, {delay:.1f}s 后重试"
                        )
                        await asyncio.sleep(delay)
                    else:
                        logger.error(
                            f"[{func.__name__}] 重试 {max_retries} 次后仍失败: {e}"
                        )
            raise last_exception

        return wrapper
    return decorator


class RetryManager:
    """显式调用的重试管理器。

    适用于不方便使用装饰器的场景（如动态参数、条件重试）。
    """

    def __init__(
        self,
        max_retries: int = RETRY_MAX,
        base_delay: float = RETRY_BASE_DELAY,
    ):
        """初始化重试管理器。

        Args:
            max_retries: 最大重试次数。
            base_delay: 基础延迟（秒）。
        """
        self._max_retries = max_retries
        self._base_delay = base_delay

    async def execute(
        self,
        coro_func,
        *args,
        exceptions: Union[Type[Exception], tuple] = (Exception,),
        on_retry: Optional[callable] = None,
        **kwargs,
    ):
        """执行协程并自动重试。

        Args:
            coro_func: 异步函数。
            *args: 函数位置参数。
            exceptions: 需要重试的异常类型。
            on_retry: 重试时的回调函数，接收 (attempt, exception, delay)。
            **kwargs: 函数关键字参数。

        Returns:
            函数执行结果。

        Raises:
            最后一次重试的异常。
        """
        last_exception = None
        for attempt in range(self._max_retries + 1):
            try:
                return await coro_func(*args, **kwargs)
            except exceptions as e:
                last_exception = e
                if attempt < self._max_retries:
                    delay = self._base_delay * (2 ** attempt) + random.uniform(0, 1)
                    logger.warning(
                        f"重试 {attempt + 1}/{self._max_retries + 1}: {e}, "
                        f"延迟 {delay:.1f}s"
                    )
                    if on_retry:
                        on_retry(attempt, e, delay)
                    await asyncio.sleep(delay)
                else:
                    logger.error(f"重试耗尽 ({self._max_retries}次): {e}")
        raise last_exception