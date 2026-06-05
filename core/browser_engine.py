# -*- coding: utf-8 -*-
"""
反检测浏览器引擎
=================
基于 nodriver (undetected-chromedriver 下一代)
实现 Chrome 反检测浏览器控制。
Windows 下必须显式指定 Chrome 可执行文件路径。
"""

import asyncio
from typing import Optional

import nodriver as uc

from config import CHROME_EXECUTABLE_PATH, get_chrome_path
from anti_detect.stealth_js import STEALTH_SCRIPTS

# 默认浏览器启动参数 — 消除自动化特征
DEFAULT_BROWSER_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-infobars",
    "--disable-extensions",
    "--lang=zh-CN",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--window-size=1920,1080",
]


class StealthBrowser:
    """基于 nodriver 的反检测浏览器控制器。

    封装浏览器启动、stealth 页面创建、代理配置等核心操作。
    所有方法均为异步协程。
    """

    def __init__(self, headless: bool = False):
        """初始化浏览器引擎。

        Args:
            headless: 是否使用无头模式。注意无头模式容易被检测，
                      生产环境建议使用有头模式。
        """
        self.headless = headless
        self._browser: Optional[uc.Browser] = None

    async def create(self, proxy: Optional[str] = None) -> uc.Browser:
        """创建并启动反检测浏览器实例。

        Args:
            proxy: 代理服务器地址，格式如 'http://127.0.0.1:8080'。

        Returns:
            nodriver Browser 实例。
        """
        browser_args = list(DEFAULT_BROWSER_ARGS)
        if self.headless:
            browser_args.append("--headless=new")
        if proxy:
            browser_args.append(f"--proxy-server={proxy}")

        chrome_path = CHROME_EXECUTABLE_PATH or get_chrome_path()
        self._browser = await uc.start(
            browser_executable_path=chrome_path,
            headless=self.headless,
            browser_args=browser_args,
        )
        return self._browser

    async def new_stealth_page(self, browser: Optional[uc.Browser] = None) -> uc.Tab:
        """创建注入 stealth JS 的隐形标签页。

        通过执行 stealth JS 脚本消除 webdriver 特征、伪造插件、
        修复权限 API、修改 WebGL 指纹等。

        Args:
            browser: 浏览器实例，默认使用 self._browser。

        Returns:
            已注入 stealth 脚本的 Tab 对象。
        """
        target = browser or self._browser
        page = await target.get("about:blank")
        for script in STEALTH_SCRIPTS:
            await page.evaluate(script)
        return page

    async def navigate(
        self,
        url: str,
        page: Optional[uc.Tab] = None,
        wait_load: bool = True,
    ) -> uc.Tab:
        """导航到指定 URL。

        Args:
            url: 目标 URL。
            page: 现有标签页，为 None 时创建新 stealth 页面。
            wait_load: 是否等待页面完全加载。

        Returns:
            导航后的 Tab 对象。
        """
        if page is None:
            page = await self.new_stealth_page()
        await page.get(url)
        if wait_load:
            await asyncio.sleep(2)
        return page

    async def close(self):
        """关闭浏览器并释放资源。"""
        if self._browser:
            try:
                await self._browser.stop()
            except Exception:
                pass
            self._browser = None

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        await self.create()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口，自动关闭浏览器。"""
        await self.close()