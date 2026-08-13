# -*- coding: utf-8 -*-
# Created by Ricardo
"""
轻量定时调度器
==============
适合 Windows 本地运行：既可以由 Windows 任务计划程序定时启动，
也可以让 Python 进程按固定分钟间隔循环执行采集任务。
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Awaitable, Callable, Optional

from loguru import logger


@dataclass(frozen=True)
class ScheduleConfig:
    """定时任务配置。"""

    interval_minutes: float
    run_immediately: bool = True
    max_runs: Optional[int] = None


class IntervalScheduler:
    """固定间隔异步调度器。"""

    def __init__(self, config: ScheduleConfig):
        if config.interval_minutes <= 0:
            raise ValueError("interval_minutes 必须大于 0")
        self._config = config
        self._stopped = False

    async def run(self, job: Callable[[], Awaitable[None]]):
        """按配置循环执行异步任务。"""
        run_count = 0

        if not self._config.run_immediately:
            await self._sleep_interval()

        while not self._stopped:
            run_count += 1
            logger.info(f"开始定时任务第 {run_count} 次: {datetime.now():%Y-%m-%d %H:%M:%S}")
            try:
                await job()
            except Exception as exc:
                logger.exception(f"定时任务执行失败: {exc}")

            if self._config.max_runs and run_count >= self._config.max_runs:
                logger.info("达到最大运行次数，定时调度结束")
                break

            await self._sleep_interval()

    def stop(self):
        """请求停止调度。"""
        self._stopped = True

    async def _sleep_interval(self):
        seconds = self._config.interval_minutes * 60
        logger.info(f"等待 {self._config.interval_minutes:g} 分钟后执行下一轮")
        await asyncio.sleep(seconds)
