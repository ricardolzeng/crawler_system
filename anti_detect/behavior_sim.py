# -*- coding: utf-8 -*-
"""
人类行为模拟器
===============
模拟真实用户的鼠标轨迹、滚动行为、点击模式、随机延迟等。
使用贝塞尔曲线生成自然鼠标轨迹，指数分布模拟人类等待时间。
"""

import asyncio
import random
import math
from typing import Optional


class HumanBehaviorSimulator:
    """人类行为模拟器。

    提供鼠标移动（贝塞尔曲线）、滚动、点击、键入模拟等功能。
    所有方法均为异步协程，适用于 nodriver / DrissionPage 环境。
    """

    def __init__(self, seed: Optional[int] = None):
        """初始化行为模拟器。

        Args:
            seed: 随机种子，用于可复现的行为模拟。
        """
        if seed is not None:
            random.seed(seed)

    async def human_scroll(
        self,
        page,
        total_distance: int = 800,
        scroll_interval: tuple = (80, 200),
        pause_chance: float = 0.1,
    ):
        """模拟人类滚动行为 - 分段滚动带随机停顿。

        Args:
            page: 浏览器页面对象（需支持 evaluate 方法）。
            total_distance: 总滚动距离（像素）。
            scroll_interval: 每步滚动距离范围 (min, max)。
            pause_chance: 每次滚动后停顿的概率。
        """
        scrolled = 0
        while scrolled < total_distance:
            step = random.randint(*scroll_interval)
            await page.evaluate(f"window.scrollBy(0, {step})")
            scrolled += step
            await asyncio.sleep(random.uniform(0.05, 0.3))
            if random.random() < pause_chance:
                await asyncio.sleep(random.uniform(0.5, 1.5))

    async def human_mouse_move(
        self,
        page,
        target_x: int,
        target_y: int,
        steps: Optional[int] = None,
    ):
        """使用二次贝塞尔曲线模拟人类鼠标移动轨迹。

        Args:
            page: 浏览器页面对象。
            target_x: 目标 X 坐标。
            target_y: 目标 Y 坐标。
            steps: 轨迹步数，为 None 时随机 20-40 步。
        """
        start_x = random.randint(100, 500)
        start_y = random.randint(100, 400)
        cp1x = start_x + random.randint(-100, 100)
        cp1y = start_y + random.randint(-100, 100)
        steps = steps or random.randint(20, 40)

        for i in range(steps + 1):
            t_var = i / steps
            x_val = ((1 - t_var) ** 2 * start_x
                     + 2 * (1 - t_var) * t_var * cp1x
                     + t_var ** 2 * target_x)
            y_val = ((1 - t_var) ** 2 * start_y
                     + 2 * (1 - t_var) * t_var * cp1y
                     + t_var ** 2 * target_y)
            await page.evaluate(
                "document.dispatchEvent(new MouseEvent('mousemove', "
                "{clientX: %d, clientY: %d, bubbles: true}));"
                % (int(x_val), int(y_val))
            )
            await asyncio.sleep(random.uniform(0.01, 0.03))

    async def human_click(self, page, selector: str):
        """模拟人类点击 - 在元素内部随机位置点击。

        Args:
            page: 浏览器页面对象。
            selector: CSS 选择器。
        """
        element = await page.query_selector(selector)
        if element is None:
            return
        box = await element.bounding_box()
        if box is None:
            return
        x_pos = box["x"] + box["width"] * random.uniform(0.2, 0.8)
        y_pos = box["y"] + box["height"] * random.uniform(0.2, 0.8)
        await self.human_mouse_move(page, int(x_pos), int(y_pos))
        await asyncio.sleep(random.uniform(0.1, 0.3))
        await page.mouse.click(x_pos, y_pos)

    async def human_type(
        self,
        page,
        selector: str,
        text: str,
        min_delay: float = 0.05,
        max_delay: float = 0.2,
    ):
        """模拟人类逐字键入。

        Args:
            page: 浏览器页面对象。
            selector: 输入框 CSS 选择器。
            text: 要键入的文本。
            min_delay: 最小字符间延迟（秒）。
            max_delay: 最大字符间延迟（秒）。
        """
        element = await page.query_selector(selector)
        if element is None:
            return
        await element.click()
        for char in text:
            await page.keyboard.press(char)
            await asyncio.sleep(random.uniform(min_delay, max_delay))
            # 模拟偶尔的停顿（思考时间）
            if random.random() < 0.05:
                await asyncio.sleep(random.uniform(0.3, 0.8))

    async def random_delay(self, min_s: float = 0.5, max_s: float = 3.0):
        """使用指数分布生成随机延迟，模拟人类等待时间。

        指数分布更接近真实人类的等待模式（多数短等待 + 偶尔长等待）。

        Args:
            min_s: 最小延迟（秒）。
            max_s: 最大延迟（秒）。
        """
        mean = (min_s + max_s) / 2
        delay = random.expovariate(1.0 / mean)
        delay = max(min_s, min(max_s, delay))
        await asyncio.sleep(delay)

    async def simulate_page_browsing(
        self,
        page,
        scroll_depth: int = 1200,
        hover_selectors: Optional[list[str]] = None,
    ):
        """模拟完整的页面浏览行为。

        组合滚动 + 随机悬停 + 停顿，产生逼真的浏览模式。

        Args:
            page: 浏览器页面对象。
            scroll_depth: 浏览滚动深度。
            hover_selectors: 需要假装悬停查看的元素选择器列表。
        """
        await self.random_delay(1, 3)
        await self.human_scroll(page, total_distance=scroll_depth)
        if hover_selectors:
            for selector in random.sample(
                hover_selectors,
                min(len(hover_selectors), 3),
            ):
                try:
                    await self.human_click(page, selector)
                    await self.random_delay(2, 5)
                except Exception:
                    continue
        await self.human_scroll(
            page,
            total_distance=random.randint(300, 600),
        )
        await self.random_delay(0.5, 1.5)