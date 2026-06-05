# -*- coding: utf-8 -*-
"""测试 TLS HTTP 客户端。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def test_tls_client_init():
    """测试 TLSClient 初始化随机选择 profile。"""
    from core.http_client import TLSClient, BROWSER_PROFILES

    client = TLSClient()
    assert client.profile in BROWSER_PROFILES


def test_tls_client_specific_profile():
    """测试指定 profile 创建 TLSClient。"""
    from core.http_client import TLSClient

    client = TLSClient(profile="chrome124")
    assert client.profile == "chrome124"
    headers = client._build_consistent_headers()
    assert "User-Agent" in headers
    assert "sec-ch-ua" in headers


def test_build_headers_consistency():
    """测试 headers 与 profile 一致性。"""
    from core.http_client import TLSClient, UA_MAP

    client = TLSClient(profile="chrome120")
    headers = client._build_consistent_headers()
    assert headers["User-Agent"] == UA_MAP["chrome120"]
    assert headers["sec-ch-ua-mobile"] == "?0"