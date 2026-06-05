# -*- coding: utf-8 -*-
"""
验证码解决器基类
================
定义验证码解决器的统一接口，
所有验证码实现（本地 OCR、云端打码、滑块破解等）必须继承此基类。
"""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Optional


class CaptchaType(Enum):
    """验证码类型枚举。"""

    TEXT = "text"
    """文本验证码（数字/字母组合）。"""
    SLIDER = "slider"
    """滑块验证码。"""
    CLICK = "click"
    """点选验证码（按顺序点击图片中的目标）。"""
    RECAPTCHA_V2 = "recaptcha_v2"
    """Google reCAPTCHA v2。"""
    RECAPTCHA_V3 = "recaptcha_v3"
    """Google reCAPTCHA v3（无感验证）。"""
    TURNSTILE = "turnstile"
    """Cloudflare Turnstile。"""
    HCAPTCHA = "hcaptcha"
    """hCaptcha。"""
    FUNCAPTCHA = "funcaptcha"
    """Arkose Labs Funcaptcha。"""


class BaseCaptchaSolver(ABC):
    """验证码解决器抽象基类。

    所有验证码解决器必须实现 solve 方法，
    并声明自己支持的验证码类型。
    """

    def __init__(self, solver_name: str = "base"):
        """初始化验证码解决器。

        Args:
            solver_name: 解决器名称，用于日志标识。
        """
        self._name = solver_name

    @property
    @abstractmethod
    def supported_types(self) -> list[CaptchaType]:
        """返回支持的验证码类型列表。

        Returns:
            支持的 CaptchaType 列表。
        """
        ...

    @abstractmethod
    async def solve(self, captcha_type: CaptchaType, **kwargs) -> Optional[str]:
        """解决验证码。

        Args:
            captcha_type: 验证码类型。
            **kwargs: 解决器特定的参数，如图片字节、sitekey、page_url 等。

        Returns:
            验证码解决结果（token/答案），失败时返回 None。
        """
        ...

    async def validate_result(self, result: Optional[str]) -> bool:
        """验证解决结果是否有效。

        Args:
            result: 解决结果。

        Returns:
            True 表示结果有效。
        """
        return result is not None and len(result) > 0

    @property
    def name(self) -> str:
        """获取解决器名称。

        Returns:
            解决器名称。
        """
        return self._name