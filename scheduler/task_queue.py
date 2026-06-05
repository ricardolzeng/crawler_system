# -*- coding: utf-8 -*-
"""
任务队列
========
基于 asyncio.Queue 的内存任务队列，
Windows 开箱即用，无需 Redis 等外部服务。
支持并发控制、任务优先级和优雅关闭。
"""

import asyncio
from typing import Any, Callable, Coroutine

from loguru import logger

from config import MAX_CONCURRENCY


class TaskQueue:
    """基于 asyncio.Queue 的内存任务队列。

    纯 Python 实现，无需 Redis 或任何外部依赖。
    支持并发数控制（信号量）和优雅关闭。
    """

    def __init__(self, concurrency: int = MAX_CONCURRENCY):
        """初始化任务队列。

        Args:
            concurrency: 最大并发任务数。
        """
        self._queue: asyncio.Queue = asyncio.Queue()
        self._concurrency = concurrency
        self._semaphore = asyncio.Semaphore(concurrency)
        self._results: list = []
        self._running = False

    async def put(self, item: Any):
        """向队列添加任务项。

        Args:
            item: 任务项，会传递给 worker 函数。
        """
        await self._queue.put(item)

    async def put_batch(self, items: list[Any]):
        """批量添加任务项。

        Args:
            items: 任务项列表。
        """
        for item in items:
            await self._queue.put(item)

    async def run(
        self,
        worker: Callable[[Any], Coroutine],
        collect_results: bool = True,
    ) -> list:
        """运行队列中的所有任务。

        创建 worker 协程处理每个队列项，使用信号量控制并发。

        Args:
            worker: 异步 worker 函数，接收队列项作为参数。
            collect_results: 是否收集并返回任务结果。

        Returns:
            任务结果列表（如果 collect_results 为 True）。
        """
        self._running = True
        self._results = []
        pending_tasks = []

        async def _wrapped(item):
            async with self._semaphore:
                try:
                    result = await worker(item)
                    if collect_results:
                        self._results.append(result)
                except Exception as e:
                    logger.error(f"任务执行失败: {e}, item={item}")
                    raise

        while not self._queue.empty():
            item = await self._queue.get()
            task = asyncio.create_task(_wrapped(item))
            pending_tasks.append(task)
            self._queue.task_done()

        if pending_tasks:
            await asyncio.gather(*pending_tasks, return_exceptions=True)

        self._running = False
        return self._results

    async def run_forever(self, worker: Callable[[Any], Coroutine]):
        """持续从队列消费任务，直到显式停止。

        Args:
            worker: 异步 worker 函数。
        """
        self._running = True
        tasks = set()

        while self._running:
            try:
                item = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue

            task = asyncio.create_task(self._safe_worker(worker, item))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
            self._queue.task_done()

    async def _safe_worker(self, worker: Callable, item: Any):
        """带异常保护的 worker 包装器。

        Args:
            worker: worker 函数。
            item: 任务项。
        """
        async with self._semaphore:
            try:
                await worker(item)
            except Exception as e:
                logger.error(f"Worker 异常: {e}")

    async def stop(self):
        """停止任务队列运行。"""
        self._running = False
        logger.info("任务队列已停止")

    @property
    def size(self) -> int:
        """当前队列中待处理任务数。

        Returns:
            队列大小。
        """
        return self._queue.qsize()

    @property
    def is_running(self) -> bool:
        """队列是否正在运行。

        Returns:
            True 表示正在运行。
        """
        return self._running