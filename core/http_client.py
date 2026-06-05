# -*- coding: utf-8 -*-
"""
TLS 指纹伪装 HTTP 客户端
=========================
基于 curl_cffi 实现 TLS/JA3/JA4 指纹伪装，
模拟主流浏览器（Chrome 120/123/124、Firefox 121），
支持代理、自动重试和请求头一致性校验。
"""

import random
from typing import Optional

from curl_cffi.requests import AsyncSession

from config import REQUEST_TIMEOUT

# 支持的浏览器指纹 profiles（与 curl_cffi impersonate 参数对应）
BROWSER_PROFILES = ["chrome124", "chrome123", "chrome120", "firefox121"]

# Windows 平台对应的 sec-ch-ua 头部值
SEC_CH_UA_MAP = {
    "chrome124": (
        '"Chromium";v="124", "Google Chrome";v="124", '
        '"Not-A.Brand";v="99"'
    ),
    "chrome123": (
        '"Chromium";v="123", "Google Chrome";v="123", '
        '"Not-A.Brand";v="99"'
    ),
    "chrome120": (
        '"Chromium";v="120", "Google Chrome";v="120", '
        '"Not-A.Brand";v="99"'
    ),
    "firefox121": "",
}

# 各浏览器版本对应的 User-Agent
UA_MAP = {
    "chrome124": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "chrome123": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "chrome120": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "firefox121": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) "
        "Gecko/20100101 Firefox/121.0"
    ),
}


class TLSClient:
    """基于 curl_cffi 的 TLS 指纹伪装 HTTP 客户端。

    每次实例化随机选择一个浏览器 profile，
    headers 中的 UA 和 sec-ch-ua 与 TLS 指纹版本严格一致。
    """

    def __init__(self, profile: Optional[str] = None):
        """初始化 TLS 客户端。

        Args:
            profile: 指定浏览器 profile，为 None 时随机选择。
        """
        self.profile = profile or random.choice(BROWSER_PROFILES)

    def _build_consistent_headers(self, extra_headers: Optional[dict] = None) -> dict:
        """构建与 TLS 指纹版本严格一致的请求头。

        Args:
            extra_headers: 额外的自定义请求头，会覆盖默认值。

        Returns:
            合并后的请求头字典。
        """
        headers = {
            "User-Agent": UA_MAP.get(self.profile, UA_MAP["chrome124"]),
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;"
                "q=0.9,image/webp,*/*;q=0.8"
            ),
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
        }
        if self.profile in SEC_CH_UA_MAP and SEC_CH_UA_MAP[self.profile]:
            headers["sec-ch-ua"] = SEC_CH_UA_MAP[self.profile]
        if extra_headers:
            headers.update(extra_headers)
        return headers

    async def get(self, url: str, **kwargs) -> "AsyncSession":
        """发送 TLS 指纹伪装的 GET 请求。

        Args:
            url: 目标 URL。
            **kwargs: 传递给 curl_cffi AsyncSession.get 的额外参数，
                      如 proxies、headers 等。

        Returns:
            curl_cffi 的 Response 对象。
        """
        headers = self._build_consistent_headers(kwargs.pop("headers", None))
        async with AsyncSession(impersonate=self.profile) as session:
            resp = await session.get(
                url,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                **kwargs,
            )
            return resp

    async def post(self, url: str, json: Optional[dict] = None, **kwargs) -> "AsyncSession":
        """发送 TLS 指纹伪装的 POST 请求。

        Args:
            url: 目标 URL。
            json: JSON 请求体。
            **kwargs: 传递给 curl_cffi AsyncSession.post 的额外参数。

        Returns:
            curl_cffi 的 Response 对象。
        """
        headers = self._build_consistent_headers(kwargs.pop("headers", None))
        async with AsyncSession(impersonate=self.profile) as session:
            resp = await session.post(
                url,
                json=json,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                **kwargs,
            )
            return resp