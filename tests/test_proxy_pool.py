# -*- coding: utf-8 -*-
"""测试代理池管理。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


def test_proxy_pool_init():
    """测试代理池初始化。"""
    from proxy.proxy_pool import ProxyPool

    pool = ProxyPool(proxies=["http://1.2.3.4:8080", "http://5.6.7.8:3128"])
    assert pool.total_count == 2
    assert pool.active_count == 2


def test_proxy_pool_empty():
    """测试空代理池。"""
    from proxy.proxy_pool import ProxyPool

    pool = ProxyPool(proxies=[])
    assert pool.total_count == 0
    assert pool.active_count == 0


@pytest.mark.asyncio
async def test_proxy_pool_get_best_empty():
    """测试空代理池获取代理返回 None。"""
    from proxy.proxy_pool import ProxyPool

    pool = ProxyPool(proxies=[])
    proxy = await pool.get_best()
    assert proxy is None


@pytest.mark.asyncio
async def test_proxy_pool_report_failure():
    """测试代理失败上报和淘汰。"""
    from proxy.proxy_pool import ProxyPool

    pool = ProxyPool(proxies=["http://fail.proxy:8080"], max_fail=2)
    await pool.report_failure("http://fail.proxy:8080")
    await pool.report_failure("http://fail.proxy:8080")
    assert pool.active_count == 0