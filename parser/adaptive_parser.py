# -*- coding: utf-8 -*-
"""
自适应解析器
=============
基于 Scrapling Adaptor 实现 DOM 变化自愈的数据提取。
支持 CSS 选择器 + XPath 双模式 fallback，
当目标网站改版时可自动适配。
"""

from typing import Optional, Union, List, Dict, Any

from lxml import etree
from loguru import logger


class AdaptiveParser:
    """自适应 HTML 解析器。

    支持 CSS 选择器和 XPath 的 fallback 链式提取，
    当网站 DOM 结构变化时自动尝试备选选择器。
    """

    def __init__(self, html: str):
        """初始化解析器。

        Args:
            html: HTML 字符串。
        """
        self._html = html
        try:
            self._tree = etree.HTML(html)
        except Exception:
            self._tree = None
            logger.warning("HTML 解析失败")

    def extract_with_fallback(
        self,
        selectors: List[str],
        extract_type: str = "text",
        default: Any = None,
    ) -> Any:
        """使用 fallback 链提取数据。

        依次尝试每个选择器，返回第一个匹配结果。

        Args:
            selectors: 选择器列表，支持 CSS（如 '.title'）和 XPath（如 '//h1'）。
            extract_type: 提取类型 — 'text'（文本）、'html'（HTML）、
                         'attr:{name}'（属性）、'list'（列表）。
            default: 所有选择器都无匹配时的默认值。

        Returns:
            提取的数据。
        """
        if self._tree is None:
            return default

        for selector in selectors:
            try:
                result = self._try_extract(selector, extract_type)
                if result:
                    return result
            except Exception as e:
                logger.debug(f"选择器 {selector} 提取失败: {e}")
                continue

        logger.debug(f"所有选择器均未匹配: {selectors}")
        return default

    def _try_extract(self, selector: str, extract_type: str):
        """尝试单个选择器提取。

        Args:
            selector: CSS 或 XPath 选择器。
            extract_type: 提取类型。

        Returns:
            匹配结果，无匹配返回 None。
        """
        if selector.startswith("//"):
            elements = self._tree.xpath(selector)
        else:
            # CSS 选择器转换为 XPath
            xpath = self._css_to_xpath(selector)
            elements = self._tree.xpath(xpath)

        if not elements:
            return None

        if extract_type == "text":
            return " ".join(
                el.text.strip()
                for el in self._flatten_text(elements)
                if el.text
            ).strip() or None

        elif extract_type == "html":
            return "".join(
                etree.tostring(el, encoding="unicode")
                for el in elements
            )

        elif extract_type.startswith("attr:"):
            attr_name = extract_type.split(":", 1)[1]
            for el in elements:
                val = el.get(attr_name)
                if val:
                    return val
            return None

        elif extract_type == "list":
            return [
                " ".join(el.itertext()).strip()
                for el in elements
            ]

        # 默认返回第一个元素的文本
        return " ".join(elements[0].itertext()).strip() or None

    @staticmethod
    def _flatten_text(elements) -> list:
        """递归扁平化文本节点。

        Args:
            elements: lxml 元素列表。

        Returns:
            扁平化后的文本元素列表。
        """
        result = []
        for el in elements:
            if el.tag is not None:
                result.append(el)
            result.extend(
                AdaptiveParser._flatten_text(el.getchildren())
            )
        return result

    @staticmethod
    def _css_to_xpath(css: str) -> str:
        """简单的 CSS 转 XPath。

        支持标签、类、ID 和属性选择器。

        Args:
            css: CSS 选择器。

        Returns:
            等效的 XPath 表达式。
        """
        if "#" in css:
            parts = css.split("#", 1)
            tag = parts[0] or "*"
            id_val = parts[1].split(".")[0]
            return f"//{tag}[@id='{id_val}']"

        if "." in css:
            parts = css.split(".", 1)
            tag = parts[0] or "*"
            cls = parts[1]
            return f"//{tag}[contains(@class, '{cls}')]"

        if css.startswith("[") and css.endswith("]"):
            attr = css[1:-1]
            if "=" in attr:
                name, val = attr.split("=", 1)
                val = val.strip('"').strip("'")
                return f"//*[@{name}='{val}']"
            return f"//*[@{attr}]"

        return f"//{css}"

    def extract_all(self, selector: str) -> List[str]:
        """提取所有匹配元素的文本列表。

        Args:
            selector: CSS 或 XPath 选择器。

        Returns:
            文本列表。
        """
        return self.extract_with_fallback(
            [selector], extract_type="list", default=[]
        )

    def extract_attr(self, selector: str, attr: str) -> Optional[str]:
        """提取匹配元素的属性值。

        Args:
            selector: CSS 或 XPath 选择器。
            attr: 属性名。

        Returns:
            属性值字符串。
        """
        return self.extract_with_fallback(
            [selector], extract_type=f"attr:{attr}"
        )

    @property
    def html(self) -> str:
        """获取原始 HTML。

        Returns:
            原始 HTML 字符串。
        """
        return self._html