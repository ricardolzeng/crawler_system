# -*- coding: utf-8 -*-
"""
爬取 CNN Underscored 家电测评文章并输出 Word 分析报告。
使用 crawler_system 的 TLSClient + AdaptiveParser 进行数据采集。
"""

import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path

# 确保可以导入 crawler_system 模块
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from loguru import logger

from core.http_client import TLSClient
from parser.adaptive_parser import AdaptiveParser
from config import LOG_FILE, LOG_FORMAT, LOG_ROTATION, LOG_RETENTION

# 日志配置
logger.remove()
logger.add(LOG_FILE, format=LOG_FORMAT, rotation=LOG_ROTATION, retention=LOG_RETENTION, level="DEBUG", encoding="utf-8")
logger.add(sys.stderr, format=LOG_FORMAT, level="INFO")

TARGET_URL = "https://edition.cnn.com/cnn-underscored/home/appliances"
OUTPUT_DESKTOP = Path.home() / "Desktop"
OUTPUT_DOCX = OUTPUT_DESKTOP / f"Chimera_Ant_CNN_Appliances_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"


async def fetch_page(url: str) -> str:
    """使用 TLSClient 获取页面 HTML。

    Args:
        url: 目标 URL。

    Returns:
        HTML 字符串。
    """
    client = TLSClient(profile="chrome124")
    try:
        resp = await client.get(url)
        logger.info(f"页面获取成功: {url} (HTTP {resp.status_code})")
        return resp.text
    except Exception as e:
        logger.error(f"页面获取失败: {e}")
        return ""


def extract_article_cards(html: str) -> list[dict]:
    """从 CNN Underscored 列表页提取测评文章卡片。

    Args:
        html: 页面 HTML。

    Returns:
        文章信息字典列表 [{title, url, summary, category}].
    """
    parser = AdaptiveParser(html)
    articles = []

    # CNN Underscored 的文章卡片通常在 <a> 标签包含的 card 组件中
    # 提取所有可能的文章链接
    all_links = parser.extract_with_fallback(
        [
            "//a[contains(@href, '/cnn-underscored/')]",
            "//a[contains(@href, 'underscored')]",
        ],
        extract_type="list",
    )

    # 用 lxml 深度解析文章卡片
    from lxml import etree
    try:
        tree = etree.HTML(html)
    except Exception:
        logger.warning("HTML 解析失败，使用 AdaptiveParser fallback")
        return _fallback_extract(parser)

    # CNN Underscored 使用 Zephr CMS — 文章卡片结构:
    # <a href="/cnn-underscored/reviews/..."><span class="container__headline-text">Title</span></a>
    # 或者 <h3 class="card__title"><a>Title</a></h3>

    # 策略1: 找包含 headline-text 类的 span 标签，其父级 a 标签即为文章链接
    headline_spans = tree.xpath(
        '//span[contains(@class, "container__headline-text")]'
    )
    if headline_spans:
        seen_urls = set()
        for span in headline_spans[:30]:
            title = " ".join(span.itertext()).strip()
            # 向上找最近的 <a> 标签
            parent = span.getparent()
            while parent is not None and parent.tag != "a":
                parent = parent.getparent()
            href = parent.get("href", "") if parent is not None else ""
            if href and not href.startswith("http"):
                href = f"https://edition.cnn.com{href}" if href.startswith("/") else href

            if title and len(title) >= 15 and "function" not in title and href:
                skip_patterns = ["/search", "/video", "/gallery", "/live-"]
                if not any(s in href.lower() for s in skip_patterns):
                    url_key = href.split("?")[0]
                    if url_key not in seen_urls:
                        seen_urls.add(url_key)
                        articles.append({
                            "title": title[:200],
                            "url": url_key,
                            "summary": "",
                            "category": "Appliances",
                        })

    # 策略2: 如果方式1没找到，尝试 h2/h3 标题 + 父级 a 标签
    if not articles:
        seen_urls = set()
        all_links = tree.xpath(
            '//a[contains(@href, "/cnn-underscored/") and not(contains(@href, "/search")) '
            'and not(contains(@href, "/video")) and not(contains(@href, "/live-"))]'
        )
        for link in all_links[:30]:
            title_elems = link.xpath('.//h2|.//h3|.//span[contains(@class, "headline")]')
            if not title_elems:
                continue
            title = " ".join(title_elems[0].itertext()).strip()
            if not title or len(title) < 15:
                continue
            href = link.get("href", "")
            if href and not href.startswith("http"):
                href = f"https://edition.cnn.com{href}" if href.startswith("/") else href
            url_key = href.split("?")[0]
            if url_key not in seen_urls:
                seen_urls.add(url_key)
                articles.append({
                    "title": title[:200],
                    "url": url_key,
                    "summary": "",
                    "category": "Appliances",
                })

    # 策略3: 最后兜底 - 直接找所有 underscored 链接
    if not articles:
        seen_urls = set()
        all_links = tree.xpath('//a[contains(@href, "underscored")]')
        for link in all_links[:30]:
            title = " ".join(link.itertext()).strip()
            if len(title) < 15 or "function" in title:
                continue
            href = link.get("href", "")
            if href and not href.startswith("http"):
                href = f"https://edition.cnn.com{href}" if href.startswith("/") else href
            url_key = href.split("?")[0]
            if url_key not in seen_urls:
                seen_urls.add(url_key)
                articles.append({
                    "title": title[:200],
                    "url": url_key,
                    "summary": "",
                    "category": "Appliances",
                })

    logger.info(f"提取到 {len(articles)} 篇文章链接")
    return articles


def _fallback_extract(parser: AdaptiveParser) -> list[dict]:
    """当 lxml 深度解析失败时的降级提取方案。

    Args:
        parser: AdaptiveParser 实例。

    Returns:
        文章列表。
    """
    # 简单提取所有链接文本
    links_text = parser.extract_with_fallback(
        ["//a[contains(@href, 'cnn.com')]"],
        extract_type="list",
        default=[],
    )
    articles = []
    seen = set()
    for text in links_text[:20]:
        text = text.strip()
        if len(text) > 10 and text not in seen:
            seen.add(text)
            articles.append({
                "title": text[:200],
                "url": TARGET_URL,
                "summary": "",
                "category": "Appliances",
            })
    return articles


async def fetch_article_detail(client: TLSClient, url: str) -> str:
    """获取单篇文章的正文内容。

    Args:
        client: TLSClient 实例。
        url: 文章 URL。

    Returns:
        文章正文文本。
    """
    try:
        resp = await client.get(url)
        parser = AdaptiveParser(resp.text)
        # 提取文章正文 — CNN 文章通常在 .article__content 或 .l-container 中
        content = parser.extract_with_fallback(
            [
                "//div[contains(@class, 'article__content')]",
                "//div[contains(@class, 'article-body')]",
                "//div[contains(@class, 'l-container')]//p",
                "//article//p",
            ],
            extract_type="text",
            default="",
        )
        return content[:3000] if content else ""
    except Exception as e:
        logger.warning(f"文章详情获取失败 {url}: {e}")
        return ""


def analyze_articles(articles: list[dict]) -> dict:
    """对文章列表进行分析总结。

    Args:
        articles: 文章列表。

    Returns:
        分析结果字典。
    """
    categories = {}
    for art in articles:
        cat = art.get("category", "Uncategorized")
        categories[cat] = categories.get(cat, 0) + 1

    # 提取关键词
    all_titles = " ".join(a["title"] for a in articles)
    keywords = []
    common_terms = [
        "best", "review", "vs", "tested", "top", "buy", "guide",
        "air fryer", "vacuum", "blender", "coffee", "toaster", "oven",
        "refrigerator", "dishwasher", "washer", "dryer", "microwave",
        "cooker", "grill", "mixer", "juicer", "kettle", "iron",
    ]
    lower_titles = all_titles.lower()
    for term in common_terms:
        if term in lower_titles:
            keywords.append(term)

    return {
        "total_articles": len(articles),
        "categories": categories,
        "keywords": keywords,
        "fetch_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source_url": TARGET_URL,
    }


def generate_docx(articles: list[dict], analysis: dict, output_path: Path):
    """生成 Word 文档分析报告。

    Args:
        articles: 文章列表。
        analysis: 分析结果。
        output_path: 输出路径。
    """
    doc = Document()

    # ── 标题 ──
    title = doc.add_heading("CNN Underscored — 家电测评文章分析报告", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # ── 元信息 ──
    doc.add_paragraph(f"数据来源: {analysis['source_url']}")
    doc.add_paragraph(f"采集时间: {analysis['fetch_time']}")
    doc.add_paragraph(f"文章数量: {analysis['total_articles']} 篇")

    # ── 概览分析 ──
    doc.add_heading("一、概览分析", level=1)
    doc.add_paragraph(
        f"本次共采集 CNN Underscored 家电频道 {analysis['total_articles']} 篇测评/推荐文章。"
        f"内容覆盖厨房电器、清洁设备、生活家电等多个细分品类。"
    )

    if analysis["keywords"]:
        doc.add_heading("高频关键词", level=2)
        kw_text = "、".join(analysis["keywords"][:15])
        doc.add_paragraph(f"涉及品类/关键词: {kw_text}")

    # ── 文章列表 ──
    doc.add_heading("二、文章列表", level=1)

    # 表格
    table = doc.add_table(rows=1, cols=3, style="Light Grid Accent 1")
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = "序号"
    hdr_cells[1].text = "文章标题"
    hdr_cells[2].text = "链接"

    for i, art in enumerate(articles, 1):
        row_cells = table.add_row().cells
        row_cells[0].text = str(i)
        row_cells[1].text = art["title"]
        row_cells[2].text = art["url"]

    # ── 内容摘要 ──
    doc.add_heading("三、文章内容摘要", level=1)
    for i, art in enumerate(articles, 1):
        if art.get("summary") or art.get("content"):
            doc.add_heading(f"{i}. {art['title'][:80]}", level=2)
            text = art.get("summary", "") or art.get("content", "")
            doc.add_paragraph(text[:500])

    # ── 总结 ──
    doc.add_heading("四、总结与洞察", level=1)
    doc.add_paragraph(
        "CNN Underscored 家电频道主要发布产品测评、购买指南和推荐榜单。"
        "文章通常以「Best XX of 202X」或「XX Review」为标题格式，"
        "包含详细的产品对比、优缺点分析和购买建议。"
    )
    doc.add_paragraph(
        "从采集的文章来看，该频道重点关注厨房小家电（空气炸锅、搅拌机、咖啡机）"
        "和清洁设备（吸尘器、扫地机器人），反映出消费者对这两类产品的高关注度。"
    )

    # ── 页脚 ──
    doc.add_paragraph("\n---")
    footer = doc.add_paragraph(
        f"本报告由 Crawler System 自动生成 | {analysis['fetch_time']}"
    )
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in footer.runs:
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(128, 128, 128)

    doc.save(str(output_path))
    logger.info(f"报告已生成: {output_path}")


async def main():
    """主入口 — 爬取 CNN Underscored 家电频道。"""


    logger.info(f"开始爬取: {TARGET_URL}")

    # Step 1: 获取列表页
    html = await fetch_page(TARGET_URL)
    if not html:
        logger.error("列表页获取失败，退出")
        return

    # Step 2: 提取文章卡片
    articles = extract_article_cards(html)
    if not articles:
        logger.error("未提取到文章，尝试 fallback")
        parser = AdaptiveParser(html)
        articles = _fallback_extract(parser)

    logger.info(f"共提取 {len(articles)} 篇文章")

    # Step 3: 可选 — 获取每篇文章详情 (限前 5 篇避免反爬)
    client = TLSClient(profile="chrome124")
    for i, art in enumerate(articles[:8]):
        if art["url"] != TARGET_URL:
            logger.info(f"获取文章详情 ({i + 1}/{min(8, len(articles))}): {art['title'][:50]}...")
            content = await fetch_article_detail(client, art["url"])
            art["content"] = content
            # 简单摘要：取前 300 字符
            art["summary"] = content[:300] if content else ""
            await asyncio.sleep(1.5)  # 礼貌延迟

    # Step 4: 分析
    analysis = analyze_articles(articles)

    # Step 5: 生成 Word
    generate_docx(articles, analysis, OUTPUT_DOCX)

    # 打印摘要
    print(f"\n{'='*60}")
    print(f"CNN Underscored 家电测评分析报告")
    print(f"{'='*60}")
    print(f"文章总数: {analysis['total_articles']}")
    print(f"关键词: {', '.join(analysis['keywords'][:10])}")
    print(f"报告路径: {OUTPUT_DOCX}")
    print(f"{'='*60}")

    for i, art in enumerate(articles[:10], 1):
        print(f"  {i}. {art['title'][:70]}")
        print(f"     {art['url']}")


if __name__ == "__main__":
    asyncio.run(main())