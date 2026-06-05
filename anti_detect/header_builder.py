# -*- coding: utf-8 -*-
"""
请求头智能构建器
================
根据目标网站类型、TLS Profile 和浏览器环境，
自动构建一致且合理的 HTTP 请求头，消除 Header 指纹异常。
"""

import random
from typing import Optional
from urllib.parse import urlparse

from anti_detect.tls_profiles import TLSProfile, get_profile

# ── 常见 Accept-Language 组合（中文用户）───────────────────────────
ACCEPT_LANGUAGES = [
    "zh-CN,zh;q=0.9,en;q=0.8,en-US;q=0.7",
    "zh-CN,zh;q=0.9,en;q=0.8",
    "zh-CN,zh-Hans;q=0.9,en;q=0.8,en-US;q=0.7",
]

# ── 常见 Referrer Policy ────────────────────────────────────────────
REFERRER_POLICIES = [
    "strict-origin-when-cross-origin",
    "no-referrer-when-downgrade",
]

# ── 常见 Cache-Control ──────────────────────────────────────────────
CACHE_CONTROLS = [
    "max-age=0",
    "no-cache",
]


class HeaderBuilder:
    """请求头智能构建器。

    根据 TLS 指纹 profile 构建完全一致的 HTTP 请求头，
    确保 TLS 层指纹与 HTTP 层头部匹配，消除指纹不一致异常。
    """

    def __init__(self, profile_name: str = "chrome124"):
        """初始化请求头构建器。

        Args:
            profile_name: TLS 指纹 profile 名称。
        """
        self._profile: TLSProfile = get_profile(profile_name) or get_profile("chrome124")
        self._accept_language = random.choice(ACCEPT_LANGUAGES)

    def build(
        self,
        url: Optional[str] = None,
        extra_headers: Optional[dict] = None,
        include_referer: bool = True,
    ) -> dict:
        """构建完整的 HTTP 请求头。

        Args:
            url: 目标 URL，用于生成 Referer。
            extra_headers: 额外的自定义请求头。
            include_referer: 是否包含 Referer 头。

        Returns:
            完整的请求头字典。
        """
        headers = {
            "User-Agent": self._profile.user_agent,
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;"
                "q=0.9,image/avif,image/webp,image/apng,*/*;"
                "q=0.8,application/signed-exchange;v=b3;q=0.7"
            ),
            "Accept-Language": self._accept_language,
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": random.choice(CACHE_CONTROLS),
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }

        # Chrome 系列添加 sec-ch-ua 头
        if self._profile.sec_ch_ua:
            headers["sec-ch-ua"] = self._profile.sec_ch_ua
        if self._profile.sec_ch_ua_platform:
            headers["sec-ch-ua-platform"] = self._profile.sec_ch_ua_platform
        headers["sec-ch-ua-mobile"] = "?0"

        # 根据 URL 调整 Sec-Fetch-Site 和 Referer
        if url:
            parsed = urlparse(url)
            headers["Host"] = parsed.netloc
            if include_referer:
                headers["Referer"] = f"{parsed.scheme}://{parsed.netloc}/"

        if extra_headers:
            headers.update(extra_headers)

        return headers

    def build_api_headers(
        self,
        url: Optional[str] = None,
        content_type: str = "application/json",
        extra_headers: Optional[dict] = None,
    ) -> dict:
        """构建 API 请求头（XMLHttpRequest/fetch 风格）。

        Args:
            url: 目标 URL。
            content_type: Content-Type 值。
            extra_headers: 额外的自定义请求头。

        Returns:
            API 请求头字典。
        """
        headers = self.build(url=url, extra_headers=extra_headers)
        headers.update({
            "Accept": "application/json, text/plain, */*",
            "Content-Type": content_type,
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "X-Requested-With": "XMLHttpRequest",
        })
        return headers

    def rotate_accept_language(self):
        """随机轮换 Accept-Language 头，增加多样性。"""
        self._accept_language = random.choice(ACCEPT_LANGUAGES)

    @property
    def profile(self) -> TLSProfile:
        """获取当前使用的 TLS 指纹 profile。

        Returns:
            TLSProfile 对象。
        """
        return self._profile