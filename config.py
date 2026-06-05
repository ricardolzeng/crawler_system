# -*- coding: utf-8 -*-
"""
全局配置模块 — Windows 适配版
=============================
提供项目根路径、Chrome 自动查找、爬虫参数、存储路径等全局配置。
所有路径使用 pathlib.Path，兼容 Windows 反斜杠分隔符。
"""

import sys
from pathlib import Path

# ── 项目根目录（兼容 Windows 路径）──────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# ── Chrome 路径（Windows 优先查找常见安装位置）──────────────────────
CHROME_PATHS_WINDOWS = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe",
]


def get_chrome_path() -> str:
    """在 Windows 上自动查找 Chrome 可执行文件路径。

    Returns:
        str: Chrome 可执行文件的绝对路径。

    Raises:
        FileNotFoundError: 当所有已知位置都找不到 Chrome 时抛出。
    """
    for path in CHROME_PATHS_WINDOWS:
        if path.exists():
            return str(path)
    raise FileNotFoundError(
        "未找到 Chrome，请确认已安装 Google Chrome，"
        "或在 config.py 中手动指定 CHROME_EXECUTABLE_PATH"
    )


CHROME_EXECUTABLE_PATH = get_chrome_path()

# ── 爬虫参数 ────────────────────────────────────────────────────────
REQUEST_TIMEOUT = 30       # 请求超时（秒）
MAX_CONCURRENCY = 5        # 最大并发数（Windows 上建议 ≤ 10）
RATE_LIMIT_RPS = 1.5       # 每秒请求数
RETRY_MAX = 3              # 最大重试次数
RETRY_BASE_DELAY = 2.0     # 重试基础延迟（秒）

# ── User-Agent 池（Windows Chrome）──────────────────────────────────
USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
]

# ── 存储（无需 Redis/MongoDB，默认本地文件）─────────────────────────
OUTPUT_JSON = DATA_DIR / "output.json"
OUTPUT_CSV = DATA_DIR / "output.csv"
SQLITE_DB = DATA_DIR / "crawler.db"

# ── 日志 ────────────────────────────────────────────────────────────
LOG_FILE = LOG_DIR / "crawler.log"
LOG_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
    "{name}:{function}:{line} | {message}"
)
LOG_ROTATION = "10 MB"
LOG_RETENTION = "7 days"

# ── 平台标识 ────────────────────────────────────────────────────────
IS_WINDOWS = sys.platform == "win32"