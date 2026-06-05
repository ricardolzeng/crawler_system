# -*- coding: utf-8 -*-
"""
住宅代理适配接口
=================
为第三方住宅代理服务（如 Bright Data、Oxylabs、Smartproxy 等）
提供统一的适配接口，支持 HTTP/HTTPS/SOCKS5 协议。
"""

from abc import ABC, abstractmethod
from typing import Optional


class BaseResidentialProvider(ABC):
    """住宅代理服务商抽象基类。

    所有住宅代理实现必须继承此类，并实现 get_proxy 方法。
    """

    @abstractmethod
    async def get_proxy(self) -> Optional[str]:
        """获取一个住宅代理地址。

        Returns:
            代理地址，格式如 'http://user:pass@host:port'。
        """
        ...

    @abstractmethod
    async def report_usage(self, proxy: str, success: bool):
        """上报代理使用结果。

        Args:
            proxy: 代理地址。
            success: 是否使用成功。
        """
        ...


class StaticProxyProvider(BaseResidentialProvider):
    """静态代理提供者 — 适用于固定 IP 白名单场景。

    从一个预定义列表中获取代理，不做动态获取。
    """

    def __init__(self, proxies: list[str]):
        """初始化静态代理提供者。

        Args:
            proxies: 静态代理地址列表。
        """
        self._proxies = proxies
        self._index = 0

    async def get_proxy(self) -> Optional[str]:
        """轮询返回下一个代理。

        Returns:
            代理地址，无代理时返回 None。
        """
        if not self._proxies:
            return None
        proxy = self._proxies[self._index]
        self._index = (self._index + 1) % len(self._proxies)
        return proxy

    async def report_usage(self, proxy: str, success: bool):
        """静态代理无需上报（无操作）。"""
        pass


class BrightDataProvider(BaseResidentialProvider):
    """Bright Data（原 Luminati）住宅代理适配器。

    通过 Bright Data API 动态获取住宅 IP。
    """

    def __init__(
        self,
        api_key: str,
        zone: str = "residential",
        country: Optional[str] = None,
    ):
        """初始化 Bright Data 适配器。

        Args:
            api_key: Bright Data API 密钥。
            zone: 代理区域名称。
            country: 目标国家代码（如 'us', 'de'）。
        """
        self._api_key = api_key
        self._zone = zone
        self._country = country

    async def get_proxy(self) -> Optional[str]:
        """获取 Bright Data 住宅代理。

        Bright Data 使用固定端口 + session 参数模式。

        Returns:
            代理地址字符串。
        """
        session_id = "crawler_system_session"
        country_param = f"-country-{self._country}" if self._country else ""
        proxy = (
            f"http://brd-customer-{self._api_key}-zone-{self._zone}"
            f"{country_param}:password@brd.superproxy.io:33335"
        )
        return proxy

    async def report_usage(self, proxy: str, success: bool):
        """上报使用结果（Bright Data 通过 API 自动统计）。"""
        pass


class OxylabsProvider(BaseResidentialProvider):
    """Oxylabs 住宅代理适配器。

    通过 Oxylabs API 获取住宅 IP。
    """

    def __init__(self, username: str, password: str):
        """初始化 Oxylabs 适配器。

        Args:
            username: Oxylabs 用户名。
            password: Oxylabs 密码。
        """
        self._username = username
        self._password = password

    async def get_proxy(self) -> Optional[str]:
        """获取 Oxylabs 住宅代理。

        Returns:
            代理地址字符串。
        """
        return (
            f"http://customer-{self._username}:{self._password}"
            f"@pr.oxylabs.io:7777"
        )

    async def report_usage(self, proxy: str, success: bool):
        """Oxylabs 自动统计使用量，无需上报。"""
        pass