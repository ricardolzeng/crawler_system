# -*- coding: utf-8 -*-
"""
站点解析器
==========
面向当前业务场景的轻量解析函数：
- Amazon 搜索结果/商品详情公开字段
- 新闻主站文章正文（CNN、bild.de 等）
"""

import re
from urllib.parse import urljoin

from lxml import etree


def _tree(html: str):
    return etree.HTML(html or "")


def _first_text(tree, xpaths: list[str], default: str = "") -> str:
    for xpath in xpaths:
        values = tree.xpath(xpath)
        for value in values:
            if isinstance(value, str):
                text = value.strip()
            else:
                text = " ".join(value.itertext()).strip()
            if text:
                return re.sub(r"\s+", " ", text)
    return default


def _first_attr(tree, xpaths: list[str], default: str = "") -> str:
    for xpath in xpaths:
        values = tree.xpath(xpath)
        for value in values:
            if value:
                return str(value).strip()
    return default


def extract_amazon_product(html: str, url: str = "") -> dict:
    """提取 Amazon 商品详情公开字段。"""
    tree = _tree(html)
    if tree is None:
        return {}

    asin = ""
    asin_match = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", url)
    if asin_match:
        asin = asin_match.group(1)
    if not asin:
        asin = _first_attr(tree, ["//@data-asin"])

    price_whole = _first_text(tree, ["//*[@class='a-price-whole']"])
    price_fraction = _first_text(tree, ["//*[@class='a-price-fraction']"])
    price = _first_text(
        tree,
        [
            "//*[@id='priceblock_ourprice']",
            "//*[@id='priceblock_dealprice']",
            "//*[@id='corePriceDisplay_desktop_feature_div']//span[contains(@class, 'a-offscreen')]",
            "//*[contains(@class, 'a-price')]//span[contains(@class, 'a-offscreen')]",
        ],
    )
    if not price and price_whole:
        price = f"{price_whole}.{price_fraction}" if price_fraction else price_whole

    return {
        "type": "amazon_product",
        "asin": asin,
        "title": _first_text(tree, ["//*[@id='productTitle']", "//h1"]),
        "price": price,
        "rating": _first_text(
            tree,
            [
                "//*[@id='acrPopover']//span[contains(@class, 'a-icon-alt')]",
                "//*[@data-hook='rating-out-of-text']",
            ],
        ),
        "review_count": _first_text(tree, ["//*[@id='acrCustomerReviewText']"]),
        "availability": _first_text(tree, ["//*[@id='availability']"]),
        "seller": _first_text(
            tree,
            [
                "//*[@id='sellerProfileTriggerId']",
                "//*[@tabular-attribute-name='Sold by']//span",
            ],
        ),
        "url": url,
    }


def extract_amazon_search_results(html: str, base_url: str) -> list[dict]:
    """从 Amazon 搜索结果页提取商品卡片。"""
    tree = _tree(html)
    if tree is None:
        return []

    items = []
    seen = set()
    cards = tree.xpath("//*[@data-asin and string-length(@data-asin)=10]")
    for card in cards:
        asin = card.get("data-asin", "").strip()
        if not asin or asin in seen:
            continue
        seen.add(asin)
        title = _first_text(card, [".//h2", ".//span[contains(@class, 'a-size-medium')]"])
        href = _first_attr(card, [".//h2//a/@href", ".//a[contains(@class, 'a-link-normal')]/@href"])
        price = _first_text(card, [".//*[contains(@class, 'a-price')]//span[contains(@class, 'a-offscreen')]"])
        rating = _first_text(card, [".//span[contains(@class, 'a-icon-alt')]"])
        review_count = _first_text(card, [".//span[contains(@class, 'a-size-base') and contains(@class, 's-underline-text')]"])
        if title or href:
            items.append(
                {
                    "type": "amazon_search_item",
                    "asin": asin,
                    "title": title,
                    "price": price,
                    "rating": rating,
                    "review_count": review_count,
                    "url": urljoin(base_url, href) if href else "",
                }
            )
    return items


def extract_news_article(html: str, url: str = "") -> dict:
    """提取新闻文章标题、作者、发布时间和正文。"""
    tree = _tree(html)
    if tree is None:
        return {}

    title = _first_attr(
        tree,
        [
            "//meta[@property='og:title']/@content",
            "//meta[@name='twitter:title']/@content",
        ],
    ) or _first_text(tree, ["//h1", "//title"])

    author = _first_attr(
        tree,
        [
            "//meta[@name='author']/@content",
            "//meta[@property='article:author']/@content",
        ],
    ) or _first_text(
        tree,
        [
            "//*[contains(@class, 'author')]",
            "//*[contains(@class, 'byline')]",
        ],
    )

    published_at = _first_attr(
        tree,
        [
            "//meta[@property='article:published_time']/@content",
            "//meta[@name='pubdate']/@content",
            "//time/@datetime",
        ],
    )

    paragraphs = []
    paragraph_nodes = tree.xpath(
        "//article//p"
        "|//*[contains(@class, 'article')]//p"
        "|//*[contains(@class, 'content')]//p"
        "|//*[contains(@class, 'body')]//p"
    )
    for paragraph in paragraph_nodes:
        text = " ".join(paragraph.itertext()).strip()
        text = re.sub(r"\s+", " ", text)
        if len(text) >= 40 and text not in paragraphs:
            paragraphs.append(text)

    return {
        "type": "news_article",
        "title": title,
        "author": author,
        "published_at": published_at,
        "content": "\n\n".join(paragraphs),
        "url": url,
    }
