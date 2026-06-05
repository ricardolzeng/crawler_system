# -*- coding: utf-8 -*-
"""
响应分类器
==========
将 HTTP 状态码和页面内容归类为可调度信号，供编排器决定是否降速、
换代理、切浏览器模式、告警或暂停。
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class ResponseCategory(Enum):
    """页面获取结果分类。"""

    OK = "ok"
    BLOCKED = "blocked"
    RATE_LIMITED = "rate_limited"
    CAPTCHA = "captcha"
    CHALLENGE = "challenge"
    EMPTY = "empty"
    ERROR = "error"


@dataclass(frozen=True)
class ResponseSignal:
    """编排器可消费的响应信号。"""

    category: ResponseCategory
    status_code: int = 0
    reason: str = ""
    should_retry: bool = False
    should_rotate_proxy: bool = False
    should_slow_down: bool = False
    should_escalate_browser: bool = False
    should_pause: bool = False

    @property
    def is_success(self) -> bool:
        """是否可视为成功页面。"""
        return self.category == ResponseCategory.OK


CAPTCHA_MARKERS = (
    "captcha",
    "g-recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "enter the characters you see",
    "type the characters",
    "robot check",
    "are you a robot",
    "sorry, we just need to make sure you're not a robot",
)

CHALLENGE_MARKERS = (
    "checking your browser",
    "just a moment",
    "cloudflare",
    "akamai",
    "perimeterx",
    "_pxvid",
    "datadome",
)

BLOCK_MARKERS = (
    "access denied",
    "forbidden",
    "unusual traffic",
    "automated access",
    "temporarily blocked",
    "not authorized",
)


def classify_response(
    html: str,
    status_code: int = 200,
    url: Optional[str] = None,
) -> ResponseSignal:
    """根据状态码和 HTML 内容判断抓取结果。

    Args:
        html: 页面 HTML。
        status_code: HTTP 状态码；浏览器模式没有状态码时可传 200。
        url: URL，仅用于未来扩展和日志定位。

    Returns:
        ResponseSignal。
    """
    del url
    body = (html or "").strip()
    lowered = body[:20000].lower()

    if status_code in (401, 403):
        return ResponseSignal(
            category=ResponseCategory.BLOCKED,
            status_code=status_code,
            reason=f"HTTP {status_code}",
            should_retry=True,
            should_rotate_proxy=True,
            should_slow_down=True,
            should_escalate_browser=True,
        )

    if status_code == 429:
        return ResponseSignal(
            category=ResponseCategory.RATE_LIMITED,
            status_code=status_code,
            reason="HTTP 429 rate limited",
            should_retry=True,
            should_rotate_proxy=True,
            should_slow_down=True,
        )

    if status_code in (500, 502, 503, 504):
        return ResponseSignal(
            category=ResponseCategory.ERROR,
            status_code=status_code,
            reason=f"HTTP {status_code}",
            should_retry=True,
            should_slow_down=True,
        )

    if not body or len(body) < 200:
        return ResponseSignal(
            category=ResponseCategory.EMPTY,
            status_code=status_code,
            reason="empty or too short response",
            should_retry=True,
            should_escalate_browser=True,
        )

    if any(marker in lowered for marker in CAPTCHA_MARKERS):
        return ResponseSignal(
            category=ResponseCategory.CAPTCHA,
            status_code=status_code,
            reason="captcha marker detected",
            should_rotate_proxy=True,
            should_slow_down=True,
            should_pause=True,
        )

    if any(marker in lowered for marker in CHALLENGE_MARKERS):
        return ResponseSignal(
            category=ResponseCategory.CHALLENGE,
            status_code=status_code,
            reason="bot challenge marker detected",
            should_retry=True,
            should_rotate_proxy=True,
            should_slow_down=True,
            should_escalate_browser=True,
        )

    if any(marker in lowered for marker in BLOCK_MARKERS):
        return ResponseSignal(
            category=ResponseCategory.BLOCKED,
            status_code=status_code,
            reason="block marker detected",
            should_retry=True,
            should_rotate_proxy=True,
            should_slow_down=True,
            should_escalate_browser=True,
        )

    return ResponseSignal(
        category=ResponseCategory.OK,
        status_code=status_code,
        reason="ok",
    )
