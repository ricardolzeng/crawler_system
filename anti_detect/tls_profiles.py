# -*- coding: utf-8 -*-
"""
TLS/JA3/JA4 指纹配置档案
========================
管理 curl_cffi 兼容的 TLS 指纹配置，
对应主流浏览器版本的 JA3/JA4 指纹参数。
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class TLSProfile:
    """TLS 指纹配置文件。

    包含 curl_cffi 所需的浏览器版本、加密套件、HTTP/2 设置等信息。
    """

    name: str
    """配置名称，如 chrome124。"""
    browser_version: str
    """浏览器版本字符串。"""
    user_agent: str
    """对应的 User-Agent 字符串。"""
    sec_ch_ua: str
    """Sec-CH-UA 请求头值。"""
    sec_ch_ua_platform: str = '"Windows"'
    """平台标识，Windows 下固定为 "Windows"。"""
    http2_settings: Optional[dict] = None
    """自定义 HTTP/2 SETTINGS 帧参数。"""


# ── 预设 TLS 指纹配置 ───────────────────────────────────────────────
TLS_PROFILES: dict[str, TLSProfile] = {
    "chrome124": TLSProfile(
        name="chrome124",
        browser_version="124.0.6367.91",
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        sec_ch_ua=(
            '"Chromium";v="124", "Google Chrome";v="124", '
            '"Not-A.Brand";v="99"'
        ),
    ),
    "chrome123": TLSProfile(
        name="chrome123",
        browser_version="123.0.6312.86",
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/123.0.0.0 Safari/537.36"
        ),
        sec_ch_ua=(
            '"Chromium";v="123", "Google Chrome";v="123", '
            '"Not-A.Brand";v="99"'
        ),
    ),
    "chrome120": TLSProfile(
        name="chrome120",
        browser_version="120.0.6099.109",
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        sec_ch_ua=(
            '"Chromium";v="120", "Google Chrome";v="120", '
            '"Not-A.Brand";v="99"'
        ),
    ),
    "chrome110": TLSProfile(
        name="chrome110",
        browser_version="110.0.5481.77",
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/110.0.0.0 Safari/537.36"
        ),
        sec_ch_ua=(
            '"Chromium";v="110", "Google Chrome";v="110", '
            '"Not-A.Brand";v="99"'
        ),
    ),
    "firefox121": TLSProfile(
        name="firefox121",
        browser_version="121.0",
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) "
            "Gecko/20100101 Firefox/121.0"
        ),
        sec_ch_ua="",
        sec_ch_ua_platform="",
    ),
    "edge110": TLSProfile(
        name="edge110",
        browser_version="110.0.1587.41",
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/110.0.0.0 Safari/537.36 Edg/110.0.1587.41"
        ),
        sec_ch_ua=(
            '"Chromium";v="110", "Microsoft Edge";v="110", '
            '"Not-A.Brand";v="99"'
        ),
    ),
}


def get_profile(name: str) -> Optional[TLSProfile]:
    """获取指定名称的 TLS 指纹配置。

    Args:
        name: 配置名称，如 'chrome124'、'firefox121'。

    Returns:
        TLSProfile 对象，未找到时返回 None。
    """
    return TLS_PROFILES.get(name)


def list_profiles() -> list[str]:
    """列出所有可用的 TLS 指纹配置名称。

    Returns:
        配置名称列表。
    """
    return list(TLS_PROFILES.keys())


def get_chrome_profiles() -> list[str]:
    """获取所有 Chrome 系列的 TLS 指纹配置名称。

    Returns:
        Chrome 系列配置名称列表。
    """
    return [k for k in TLS_PROFILES if k.startswith("chrome")]


def get_firefox_profiles() -> list[str]:
    """获取所有 Firefox 系列的 TLS 指纹配置名称。

    Returns:
        Firefox 系列配置名称列表。
    """
    return [k for k in TLS_PROFILES if k.startswith("firefox")]