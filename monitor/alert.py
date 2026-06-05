# -*- coding: utf-8 -*-
"""
异常告警模块
============
当爬虫被封锁、代理耗尽、连续失败等异常发生时，
通过日志文件记录告警信息，支持自定义告警回调。
"""

import time
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

from loguru import logger

from config import LOG_DIR


class AlertLevel(Enum):
    """告警等级枚举。"""

    INFO = "info"
    """信息级别 — 普通通知。"""
    WARNING = "warning"
    """警告级别 — 需要关注。"""
    ERROR = "error"
    """错误级别 — 需要立即处理。"""
    CRITICAL = "critical"
    """严重级别 — 系统级故障。"""


class AlertManager:
    """异常告警管理器。

    将告警信息写入日志文件，支持自定义回调函数。
    Windows 环境下不使用外部通知渠道，纯文件告警。
    """

    def __init__(self, alert_log_path: Optional[Path] = None):
        """初始化告警管理器。

        Args:
            alert_log_path: 告警日志文件路径，默认 LOG_DIR/alert.log。
        """
        self._alert_log = alert_log_path or (LOG_DIR / "alert.log")
        self._callbacks: list[Callable] = []
        self._alert_count: dict[str, int] = {}

    def register_callback(self, callback: Callable):
        """注册告警回调函数。

        当告警触发时，回调函数会收到 (alert_level, message, timestamp) 参数。

        Args:
            callback: 告警回调函数。
        """
        self._callbacks.append(callback)

    def alert(
        self,
        message: str,
        level: AlertLevel = AlertLevel.WARNING,
        dedup_key: Optional[str] = None,
    ):
        """触发告警。

        写入日志文件 + 触发所有注册的回调函数。

        Args:
            message: 告警消息。
            level: 告警等级。
            dedup_key: 去重键，相同 key 的告警在 60 秒内不会重复触发。
        """
        # 去重检查
        if dedup_key:
            now = time.time()
            last_time = self._alert_count.get(dedup_key)
            if last_time and (now - last_time) < 60:
                return
            self._alert_count[dedup_key] = now

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"[{timestamp}] [{level.value.upper()}] {message}"

        # 写入告警日志文件
        with open(self._alert_log, "a", encoding="utf-8") as f:
            f.write(log_line + "\n")

        # 根据等级输出到 loguru
        if level == AlertLevel.INFO:
            logger.info(message)
        elif level == AlertLevel.WARNING:
            logger.warning(message)
        elif level == AlertLevel.ERROR:
            logger.error(message)
        elif level == AlertLevel.CRITICAL:
            logger.critical(message)

        # 触发回调
        for cb in self._callbacks:
            try:
                cb(level.value, message, timestamp)
            except Exception as e:
                logger.error(f"告警回调异常: {e}")

    def alert_ban(self, url: str, status_code: int):
        """记录被封告警。

        Args:
            url: 被封锁的 URL。
            status_code: HTTP 状态码。
        """
        self.alert(
            f"🚫 疑似被封: {url} (HTTP {status_code})",
            level=AlertLevel.ERROR,
            dedup_key=f"ban:{url[:50]}",
        )

    def alert_captcha(self, url: str, captcha_type: str = ""):
        """记录验证码告警。

        Args:
            url: 触发验证码的 URL。
            captcha_type: 验证码类型。
        """
        self.alert(
            f"🤖 触发验证码 {captcha_type}: {url}",
            level=AlertLevel.WARNING,
            dedup_key=f"captcha:{url[:50]}",
        )

    def alert_proxy_exhausted(self):
        """记录代理耗尽告警。"""
        self.alert(
            "⚠️ 代理池已耗尽，无可用代理",
            level=AlertLevel.CRITICAL,
            dedup_key="proxy_exhausted",
        )

    def alert_high_failure_rate(self, rate: float):
        """记录高失败率告警。

        Args:
            rate: 当前失败率（0~1）。
        """
        self.alert(
            f"⚠️ 请求失败率过高: {rate:.1%}",
            level=AlertLevel.CRITICAL if rate > 0.5 else AlertLevel.ERROR,
            dedup_key="high_failure",
        )

    @property
    def alert_log_path(self) -> Path:
        """告警日志文件路径。

        Returns:
            Path 对象。
        """
        return self._alert_log

    def get_recent_alerts(self, count: int = 20) -> list[str]:
        """获取最近的告警记录。

        Args:
            count: 返回的条数。

        Returns:
            最近的告警日志行列表。
        """
        if not self._alert_log.exists():
            return []
        lines = []
        with open(self._alert_log, "r", encoding="utf-8") as f:
            for line in f:
                lines.append(line.strip())
        return lines[-count:]