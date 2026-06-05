# -*- coding: utf-8 -*-
"""测试 config 模块 — Chrome 路径查找和配置值校验。"""

import sys
from pathlib import Path


# 确保 crawler_system 在 sys.path 中
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def test_get_chrome_path_exists():
    """测试 get_chrome_path 能找到 Chrome 可执行文件。"""
    from config import get_chrome_path

    path = get_chrome_path()
    assert path is not None
    assert len(path) > 0


def test_config_constants():
    """测试配置常量是否有效。"""
    from config import (
        REQUEST_TIMEOUT,
        MAX_CONCURRENCY,
        RATE_LIMIT_RPS,
        RETRY_MAX,
        RETRY_BASE_DELAY,
        DATA_DIR,
        LOG_DIR,
        SQLITE_DB,
        OUTPUT_JSON,
        OUTPUT_CSV,
    )

    assert REQUEST_TIMEOUT > 0
    assert MAX_CONCURRENCY > 0
    assert RATE_LIMIT_RPS > 0
    assert RETRY_MAX >= 0
    assert RETRY_BASE_DELAY > 0
    assert DATA_DIR.exists()
    assert LOG_DIR.exists()
    assert isinstance(SQLITE_DB, Path)
    assert isinstance(OUTPUT_JSON, Path)
    assert isinstance(OUTPUT_CSV, Path)


def test_is_windows():
    """测试平台检测。"""
    from config import IS_WINDOWS

    assert isinstance(IS_WINDOWS, bool)
    assert IS_WINDOWS is True  # 当前环境为 Windows


def test_user_agents():
    """测试 UA 列表非空且均包含 Windows。"""
    from config import USER_AGENTS

    assert len(USER_AGENTS) > 0
    for ua in USER_AGENTS:
        assert "Windows" in ua