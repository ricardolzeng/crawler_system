# -*- coding: utf-8 -*-
"""测试自适应解析器。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def test_parser_init():
    """测试解析器初始化。"""
    from parser.adaptive_parser import AdaptiveParser

    html = '<html><body><h1>Hello</h1></body></html>'
    parser = AdaptiveParser(html)
    assert parser.html == html


def test_extract_text_by_tag():
    """测试按标签提取文本。"""
    from parser.adaptive_parser import AdaptiveParser

    html = '<html><body><h1>Title</h1><p>Content</p></body></html>'
    parser = AdaptiveParser(html)
    title = parser.extract_with_fallback(["h1", "//h1"])
    assert title == "Title"


def test_extract_text_by_class():
    """测试按 class 提取文本。"""
    from parser.adaptive_parser import AdaptiveParser

    html = '<html><body><span class="price">99.99</span></body></html>'
    parser = AdaptiveParser(html)
    price = parser.extract_with_fallback([".price"])
    assert price == "99.99"


def test_extract_attr():
    """测试提取属性值。"""
    from parser.adaptive_parser import AdaptiveParser

    html = '<a href="/page1">Link</a>'
    parser = AdaptiveParser(html)
    href = parser.extract_attr("a", "href")
    assert href == "/page1"


def test_extract_list():
    """测试提取列表。"""
    from parser.adaptive_parser import AdaptiveParser

    html = "<ul><li>A</li><li>B</li><li>C</li></ul>"
    parser = AdaptiveParser(html)
    items = parser.extract_with_fallback(["li"], extract_type="list")
    assert len(items) == 3


def test_empty_html():
    """测试空 HTML 返回默认值。"""
    from parser.adaptive_parser import AdaptiveParser

    parser = AdaptiveParser("")
    result = parser.extract_with_fallback(["h1"], default="N/A")
    assert result == "N/A"