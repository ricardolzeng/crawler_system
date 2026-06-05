# -*- coding: utf-8 -*-
"""
自定义字体反爬破解
===================
基于 fontTools 破解网站自定义字体混淆（如点评/电商价格字体加密）。
提取字体文件中的字符映射关系，将乱码还原为真实字符。
"""

import io
from typing import Optional

from fontTools.ttLib import TTFont
from loguru import logger


class FontDecoder:
    """自定义字体解码器。

    针对使用自定义字体（woff/ttf）混淆数据的网站，
    通过解析字体文件的 cmap 表还原真实字符。
    """

    def __init__(self, font_bytes: bytes):
        """初始化字体解码器。

        Args:
            font_bytes: 字体文件的二进制数据。
        """
        self._font = None
        self._mapping: dict = {}
        try:
            self._font = TTFont(io.BytesIO(font_bytes))
            self._mapping = self._build_mapping()
        except Exception as e:
            logger.warning(f"字体文件解析失败: {e}")

    def _build_mapping(self) -> dict:
        """从字体 cmap 表构建字符映射。

        解析 Unicode cmap 表，提取 glyph name 到真实字符的映射。

        Returns:
            glyph name → 真实字符 的映射字典。
        """
        mapping = {}
        cmap = self._font.getBestCmap()
        if not cmap:
            logger.warning("字体文件中未找到 cmap 表")
            return mapping

        for code_point, glyph_name in cmap.items():
            char = chr(code_point)
            if glyph_name.startswith("uni"):
                try:
                    uni_val = int(glyph_name[3:], 16)
                    mapping[char] = chr(uni_val)
                except (ValueError, OverflowError):
                    mapping[char] = char
            else:
                mapping[char] = char

        logger.info(f"构建字体映射 {len(mapping)} 条")
        return mapping

    def decode_text(self, encoded_text: str) -> str:
        """解码混淆的文本。

        将字体混淆后的乱码字符还原为真实字符。

        Args:
            encoded_text: 使用混淆字体渲染的原始文本。

        Returns:
            解码后的真实文本。
        """
        if not self._mapping:
            return encoded_text
        return "".join(
            self._mapping.get(char, char) for char in encoded_text
        )

    def decode_char(self, char: str) -> str:
        """解码单个字符。

        Args:
            char: 混淆字符。

        Returns:
            真实字符，未找到映射时返回原字符。
        """
        return self._mapping.get(char, char)

    def get_glyph_info(self, glyph_name: str) -> Optional[dict]:
        """获取指定 glyph 的详细信息。

        Args:
            glyph_name: glyph 名称。

        Returns:
            glyph 信息字典，包含坐标、轮廓数等。
        """
        if not self._font:
            return None
        glyph_table = self._font.get("glyf")
        if not glyph_table:
            return None
        glyph = glyph_table.get(glyph_name)
        if glyph:
            return {
                "name": glyph_name,
                "numberOfContours": glyph.numberOfContours,
                "xMin": glyph.xMin,
                "yMin": glyph.yMin,
                "xMax": glyph.xMax,
                "yMax": glyph.yMax,
            }
        return None

    @property
    def mapping(self) -> dict:
        """获取字符映射表。

        Returns:
            混淆字符 → 真实字符 映射。
        """
        return dict(self._mapping)

    @property
    def glyph_count(self) -> int:
        """获取字体中 glyph 数量。

        Returns:
            glyph 数量。
        """
        if self._font:
            return len(self._font.getGlyphOrder())
        return 0