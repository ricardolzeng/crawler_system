# -*- coding: utf-8 -*-
"""
爬虫健康状态监控
=================
监控爬虫运行状态：请求成功率、代理可用率、
响应时间趋势、异常计数等关键指标。
"""

import time
from dataclasses import dataclass, field
from typing import Optional

from loguru import logger


@dataclass
class CrawlerStats:
    """爬虫运行统计数据。"""

    total_requests: int = 0
    """总请求次数。"""
    success_count: int = 0
    """成功次数。"""
    failure_count: int = 0
    """失败次数。"""
    captcha_count: int = 0
    """触发验证码次数。"""
    ban_count: int = 0
    """被封锁次数。"""
    total_response_time: float = 0.0
    """累计响应时间（秒）。"""
    proxy_switches: int = 0
    """代理切换次数。"""
    start_time: float = field(default_factory=time.time)
    """监控开始时间。"""


class HealthChecker:
    """爬虫健康状态监控器。

    实时统计请求成败、计算成功率、平均响应时间等指标，
    当指标恶化时发出警告。
    """

    def __init__(self, ban_threshold: float = 0.3):
        """初始化健康监控器。

        Args:
            ban_threshold: 被封率阈值，超过此值发出警报。
        """
        self._stats = CrawlerStats()
        self._ban_threshold = ban_threshold

    def record_success(self, response_time: float = 0.0):
        """记录一次成功请求。

        Args:
            response_time: 本次请求响应时间（秒）。
        """
        self._stats.total_requests += 1
        self._stats.success_count += 1
        self._stats.total_response_time += response_time

    def record_failure(self, is_ban: bool = False, is_captcha: bool = False):
        """记录一次失败请求。

        Args:
            is_ban: 是否被封锁（HTTP 403/503 等）。
            is_captcha: 是否触发验证码。
        """
        self._stats.total_requests += 1
        self._stats.failure_count += 1
        if is_ban:
            self._stats.ban_count += 1
        if is_captcha:
            self._stats.captcha_count += 1
        self._check_alerts()

    def record_proxy_switch(self):
        """记录一次代理切换。"""
        self._stats.proxy_switches += 1

    def _check_alerts(self):
        """检查是否需要发出警报。"""
        failure_rate = self.failure_rate
        if failure_rate > self._ban_threshold:
            logger.warning(
                f"⚠️ 失败率过高: {failure_rate:.1%} "
                f"({self._stats.failure_count}/{self._stats.total_requests})"
            )

        ban_rate = self.ban_rate
        if ban_rate > 0.1:
            logger.error(
                f"🚫 被封率异常: {ban_rate:.1%} "
                f"({self._stats.ban_count}/{self._stats.total_requests})"
            )

    @property
    def success_rate(self) -> float:
        """请求成功率。

        Returns:
            0~1 的小数。
        """
        if self._stats.total_requests == 0:
            return 1.0
        return self._stats.success_count / self._stats.total_requests

    @property
    def failure_rate(self) -> float:
        """请求失败率。

        Returns:
            0~1 的小数。
        """
        return 1.0 - self.success_rate

    @property
    def ban_rate(self) -> float:
        """被封率。

        Returns:
            0~1 的小数。
        """
        if self._stats.total_requests == 0:
            return 0.0
        return self._stats.ban_count / self._stats.total_requests

    @property
    def avg_response_time(self) -> float:
        """平均响应时间（秒）。

        Returns:
            平均响应时间。
        """
        if self._stats.success_count == 0:
            return 0.0
        return self._stats.total_response_time / self._stats.success_count

    @property
    def runtime_seconds(self) -> float:
        """运行时长（秒）。

        Returns:
            已运行秒数。
        """
        return time.time() - self._stats.start_time

    @property
    def stats(self) -> CrawlerStats:
        """获取当前统计快照。

        Returns:
            CrawlerStats 实例。
        """
        return self._stats

    def summary(self) -> dict:
        """生成健康状态摘要。

        Returns:
            包含所有关键指标的字典。
        """
        return {
            "total_requests": self._stats.total_requests,
            "success_count": self._stats.success_count,
            "failure_count": self._stats.failure_count,
            "captcha_count": self._stats.captcha_count,
            "ban_count": self._stats.ban_count,
            "success_rate": f"{self.success_rate:.1%}",
            "avg_response_time": f"{self.avg_response_time:.2f}s",
            "runtime": f"{self.runtime_seconds:.0f}s",
            "proxy_switches": self._stats.proxy_switches,
        }

    def reset(self):
        """重置统计数据。"""
        self._stats = CrawlerStats()
        logger.info("健康监控统计已重置")