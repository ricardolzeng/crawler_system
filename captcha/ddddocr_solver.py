# -*- coding: utf-8 -*-
"""
本地 OCR 验证码解决器
======================
基于 ddddocr 实现本地验证码识别，
无需联网，支持文本验证码和滑块验证码。
"""

from typing import Optional

import ddddocr
from loguru import logger

from captcha.solver_base import BaseCaptchaSolver, CaptchaType


class LocalOCRSolver(BaseCaptchaSolver):
    """本地 OCR 验证码解决器。

    基于 ddddocr 库，支持文本验证码识别和滑块匹配。
    完全离线运行，无需网络连接。
    """

    def __init__(self):
        """初始化 ddddocr 识别器（OCR + 目标检测）。"""
        super().__init__(solver_name="ddddocr")
        self._ocr = ddddocr.DdddOcr(show_ad=False)
        self._det = ddddocr.DdddOcr(det=True, show_ad=False)

    @property
    def supported_types(self) -> list[CaptchaType]:
        """返回支持的验证码类型：文本和滑块。

        Returns:
            [CaptchaType.TEXT, CaptchaType.SLIDER]
        """
        return [CaptchaType.TEXT, CaptchaType.SLIDER]

    async def solve(self, captcha_type: CaptchaType, **kwargs) -> Optional[str]:
        """解决验证码。

        Args:
            captcha_type: 验证码类型。
            **kwargs:
                - image_bytes (bytes): 文本验证码图片字节（TEXT 模式）。
                - bg_bytes (bytes): 背景图字节（SLIDER 模式）。
                - slide_bytes (bytes): 滑块图字节（SLIDER 模式）。

        Returns:
            文本验证码：识别结果字符串（如 'AB3D'）。
            滑块验证码：目标 X 坐标字符串（如 '120'）。
        """
        if captcha_type == CaptchaType.TEXT:
            return await self._solve_text(kwargs.get("image_bytes"))
        elif captcha_type == CaptchaType.SLIDER:
            return await self._solve_slider(
                kwargs.get("bg_bytes"),
                kwargs.get("slide_bytes"),
            )
        else:
            logger.error(f"不支持的验证码类型: {captcha_type}")
            return None

    async def _solve_text(self, image_bytes: Optional[bytes]) -> Optional[str]:
        """识别文本验证码。

        Args:
            image_bytes: 验证码图片的字节数据。

        Returns:
            识别结果字符串，失败返回 None。
        """
        if not image_bytes:
            logger.error("文本验证码缺少 image_bytes 参数")
            return None
        try:
            result = self._ocr.classification(image_bytes)
            logger.info(f"OCR 识别结果: {result}")
            return result
        except Exception as e:
            logger.error(f"OCR 识别失败: {e}")
            return None

    async def _solve_slider(
        self,
        bg_bytes: Optional[bytes],
        slide_bytes: Optional[bytes],
    ) -> Optional[str]:
        """滑块验证码缺口匹配。

        Args:
            bg_bytes: 背景图字节数据。
            slide_bytes: 滑块图字节数据。

        Returns:
            缺口 X 坐标（字符串），失败返回 None。
        """
        if not bg_bytes or not slide_bytes:
            logger.error("滑块验证码缺少 bg_bytes 或 slide_bytes 参数")
            return None
        try:
            result = self._det.slide_match(slide_bytes, bg_bytes)
            x_pos = result["target"][0]
            logger.info(f"滑块匹配结果 X: {x_pos}")
            return str(x_pos)
        except Exception as e:
            logger.error(f"滑块匹配失败: {e}")
            return None