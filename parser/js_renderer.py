# -*- coding: utf-8 -*-
"""
动态页面渲染器
===============
对依赖 JavaScript 渲染的动态页面（SPA、Ajax 加载等），
提供基于 nodriver 的 JS 渲染与数据提取能力。
"""

import asyncio
import json
from typing import Optional, Any

from loguru import logger

from core.browser_engine import StealthBrowser


class JSRenderer:
    """动态 JS 页面渲染器。

    使用 nodriver 浏览器引擎加载需要 JS 渲染的页面，
    等待关键元素出现后提取 HTML 或结构化数据。
    """

    def __init__(self, headless: bool = False):
        """初始化 JS 渲染器。

        Args:
            headless: 是否使用无头模式。
        """
        self._headless = headless
        self._browser_engine = StealthBrowser(headless=headless)

    async def render_html(
        self,
        url: str,
        wait_selector: Optional[str] = None,
        wait_timeout: int = 30,
        scroll: bool = True,
    ) -> str:
        """渲染动态页面并返回完整 HTML。

        Args:
            url: 目标 URL。
            wait_selector: 等待出现的 CSS 选择器。
            wait_timeout: 等待超时（秒）。
            scroll: 是否执行滚动触发懒加载。

        Returns:
            页面渲染后的完整 HTML 字符串。
        """
        browser = await self._browser_engine.create()
        try:
            page = await self._browser_engine.new_stealth_page(browser)
            await page.get(url)

            if wait_selector:
                try:
                    await page.wait_for_selector(
                        wait_selector, timeout=wait_timeout * 1000
                    )
                except Exception:
                    logger.warning(
                        f"等待选择器 '{wait_selector}' 超时"
                    )

            if scroll:
                await self._auto_scroll(page)

            # 等待网络空闲
            await asyncio.sleep(2)

            html = await page.content()
            return html
        finally:
            await browser.stop()

    async def extract_json(
        self,
        url: str,
        extract_script: str,
        wait_selector: Optional[str] = None,
    ) -> Optional[dict]:
        """渲染页面后执行 JS 脚本提取 JSON 数据。

        Args:
            url: 目标 URL。
            extract_script: 用于提取数据的 JS 脚本（返回 JSON 字符串）。
            wait_selector: 等待出现的 CSS 选择器。

        Returns:
            解析后的 JSON 字典，失败返回 None。
        """
        browser = await self._browser_engine.create()
        try:
            page = await self._browser_engine.new_stealth_page(browser)
            await page.get(url)

            if wait_selector:
                try:
                    await page.wait_for_selector(wait_selector, timeout=15000)
                except Exception:
                    logger.warning(
                        f"等待选择器 '{wait_selector}' 超时"
                    )

            await asyncio.sleep(2)

            result = await page.evaluate(extract_script)
            if isinstance(result, str):
                return json.loads(result)
            return result
        except (json.JSONDecodeError, Exception) as e:
            logger.error(f"JS 数据提取失败: {e}")
            return None
        finally:
            await browser.stop()

    async def _auto_scroll(self, page):
        """自动滚动页面触发懒加载。

        Args:
            page: 浏览器页面对象。
        """
        for _ in range(3):
            await page.evaluate("window.scrollBy(0, window.innerHeight)")
            await asyncio.sleep(1)

    async def close(self):
        """关闭渲染器释放资源。"""
        await self._browser_engine.close()