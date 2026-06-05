# -*- coding: utf-8 -*-
"""
目标站点画像
============
集中管理 Amazon、CNN、bild.de 等站点的地区、速率、默认策略和报告字段。
非技术同事只需要选择 profile 名称并填写关键词/URL/邮编等任务参数。
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class SiteProfile:
    """单个目标站点的采集画像。"""

    name: str
    domains: tuple[str, ...]
    category: str
    country: str
    default_strategy: str = "auto"
    preferred_language: str = "en-US,en;q=0.9"
    default_rate_rps: float = 0.5
    default_concurrency: int = 2
    max_items_per_run: int = 100
    report_fields: tuple[str, ...] = field(default_factory=tuple)
    notes: str = ""


SITE_PROFILES: dict[str, SiteProfile] = {
    "amazon_us": SiteProfile(
        name="amazon_us",
        domains=("amazon.com", "www.amazon.com"),
        category="amazon",
        country="US",
        default_strategy="auto",
        preferred_language="en-US,en;q=0.9",
        default_rate_rps=0.25,
        default_concurrency=1,
        max_items_per_run=200,
        report_fields=(
            "asin",
            "title",
            "price",
            "rating",
            "review_count",
            "availability",
            "seller",
            "url",
        ),
        notes="公开商品数据采集；建议绑定美国商用 IP 和用户自定义 ZIP code。",
    ),
    "amazon_de": SiteProfile(
        name="amazon_de",
        domains=("amazon.de", "www.amazon.de"),
        category="amazon",
        country="DE",
        default_strategy="auto",
        preferred_language="de-DE,de;q=0.9,en;q=0.7",
        default_rate_rps=0.25,
        default_concurrency=1,
        max_items_per_run=200,
        report_fields=(
            "asin",
            "title",
            "price",
            "rating",
            "review_count",
            "availability",
            "seller",
            "url",
        ),
        notes="公开商品数据采集；建议绑定德国商用 IP 和用户自定义邮编。",
    ),
    "cnn": SiteProfile(
        name="cnn",
        domains=("cnn.com", "edition.cnn.com", "www.cnn.com"),
        category="news",
        country="US",
        default_strategy="light",
        preferred_language="en-US,en;q=0.9",
        default_rate_rps=0.7,
        default_concurrency=3,
        max_items_per_run=100,
        report_fields=("title", "author", "published_at", "content", "url"),
        notes="主站新闻文字内容采集，优先抽取文章正文和结构化元数据。",
    ),
    "bild": SiteProfile(
        name="bild",
        domains=("bild.de", "www.bild.de"),
        category="news",
        country="DE",
        default_strategy="auto",
        preferred_language="de-DE,de;q=0.9,en;q=0.7",
        default_rate_rps=0.5,
        default_concurrency=2,
        max_items_per_run=100,
        report_fields=("title", "author", "published_at", "content", "url"),
        notes="德国主站新闻文字内容采集，需识别付费墙/限制页并告警。",
    ),
    "sharkninja_de": SiteProfile(
        name="sharkninja_de",
        domains=("sharkninja.de", "www.sharkninja.de"),
        category="product_reviews",
        country="DE",
        default_strategy="heavy",
        preferred_language="de-DE,de;q=0.9,en;q=0.7",
        default_rate_rps=0.2,
        default_concurrency=1,
        max_items_per_run=200,
        report_fields=(
            "product_id",
            "product_title",
            "review_title",
            "review_text",
            "rating",
            "author",
            "review_date",
            "source_url",
        ),
        notes="SharkNinja 德国站产品评论采集，评论由 Bazaarvoice 组件延迟加载。",
    ),
}


def get_site_profile(name: str) -> Optional[SiteProfile]:
    """按名称获取站点画像。"""
    return SITE_PROFILES.get(name)


def match_site_profile(url: str) -> Optional[SiteProfile]:
    """根据 URL 匹配站点画像。"""
    lowered = url.lower()
    for profile in SITE_PROFILES.values():
        if any(domain in lowered for domain in profile.domains):
            return profile
    return None


def list_site_profiles() -> list[str]:
    """列出可用站点画像名称。"""
    return sorted(SITE_PROFILES)
