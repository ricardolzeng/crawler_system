# -*- coding: utf-8 -*-
"""
Chimera Ant — 压力测试模式
==========================
爬取 CNN Underscored 家电频道前 8 篇测评文章的全部文字内容和图片，
输出带图片嵌入的 Word 文档到桌面。
"""

import asyncio
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from lxml import etree
from loguru import logger

from core.http_client import TLSClient
from parser.adaptive_parser import AdaptiveParser
from config import LOG_FILE, LOG_FORMAT, LOG_ROTATION, LOG_RETENTION

logger.remove()
logger.add(LOG_FILE, format=LOG_FORMAT, rotation=LOG_ROTATION, retention=LOG_RETENTION, level="DEBUG", encoding="utf-8")
logger.add(sys.stderr, format=LOG_FORMAT, level="INFO")

TARGET_URL = "https://edition.cnn.com/cnn-underscored/home/appliances"
OUTPUT_DESKTOP = Path.home() / "Desktop"
OUTPUT_DOCX = OUTPUT_DESKTOP / f"Chimera_Ant_FullReport_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
IMAGE_DIR = OUTPUT_DESKTOP / "chimera_ant_images"


async def fetch_page(url: str) -> str:
    """使用 TLSClient 获取页面 HTML。"""
    client = TLSClient(profile="chrome124")
    try:
        resp = await client.get(url)
        logger.info(f"HTTP {resp.status_code}: {url}")
        return resp.text
    except Exception as e:
        logger.error(f"页面获取失败: {e}")
        return ""


def extract_article_cards(html: str) -> list[dict]:
    """从 CNN Underscored 列表页提取测评文章卡片。"""
    try:
        tree = etree.HTML(html)
    except Exception:
        return []

    articles = []

    headline_spans = tree.xpath(
        '//span[contains(@class, "container__headline-text")]'
    )
    if headline_spans:
        seen_urls = set()
        for span in headline_spans[:30]:
            title = " ".join(span.itertext()).strip()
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
                            "content": "",
                            "images": [],
                        })

    logger.info(f"提取到 {len(articles)} 篇文章链接")
    return articles


def extract_full_content_and_images(html: str, base_url: str) -> tuple:
    """提取文章全部文字内容和图片 URL 列表。

    Args:
        html: 文章页面 HTML。
        base_url: 文章 URL（用于补全相对路径）。

    Returns:
        (full_text_content, list_of_image_urls)
    """
    try:
        tree = etree.HTML(html)
    except Exception:
        return "", []

    # ── 提取全文文字 ──
    content_parts = []

    # CNN 文章正文容器
    article_body = tree.xpath(
        '//div[contains(@class, "article__content")]'
        '| //div[contains(@class, "article-body")]'
        '| //article'
    )

    if article_body:
        container = article_body[0]
    else:
        container = tree

    # 提取所有段落文字
    paragraphs = container.xpath('.//p')
    for p in paragraphs:
        text = " ".join(p.itertext()).strip()
        if text and len(text) > 20:  # 过滤短句
            content_parts.append(text)

    # 提取标题
    headings = container.xpath('.//h1|.//h2|.//h3')
    for h in headings:
        text = " ".join(h.itertext()).strip()
        if text and len(text) > 5:
            content_parts.insert(0, f"[H] {text}")

    full_text = "\n\n".join(content_parts)

    # ── 提取所有图片 URL ──
    image_urls = []
    img_elements = container.xpath('.//img')

    # 排除小图标和 logo
    for img in img_elements:
        src = img.get("src", "") or img.get("data-src", "") or img.get("data-original", "")
        if not src:
            # 尝试 srcset 中最大的
            srcset = img.get("srcset", "")
            if srcset:
                candidates = [s.strip().split(" ")[0] for s in srcset.split(",") if s.strip()]
                if candidates:
                    src = candidates[-1]  # 取最大分辨率

        if not src:
            continue

        # 补全 URL
        if src.startswith("//"):
            src = f"https:{src}"
        elif src.startswith("/"):
            src = f"https://edition.cnn.com{src}"

        # 过滤无意义的图片
        skip_keywords = [
            "pixel", "tracking", "1x1", "spacer", "icon", "logo",
            "avatar", "badge", "placeholder", "transparent",
        ]
        if any(s in src.lower() for s in skip_keywords):
            continue

        if src.startswith("http") and src not in image_urls:
            image_urls.append(src)

    logger.info(f"全文: {len(full_text)} 字符, 图片: {len(image_urls)} 张")
    return full_text, image_urls


def download_image(url: str, save_dir: Path, index: int) -> str:
    """下载图片到本地目录。

    Args:
        url: 图片 URL。
        save_dir: 保存目录。
        index: 图片序号。

    Returns:
        本地文件路径，失败返回空字符串。
    """
    save_dir.mkdir(parents=True, exist_ok=True)
    ext = ".jpg"
    if ".png" in url.lower():
        ext = ".png"
    elif ".webp" in url.lower():
        ext = ".webp"

    filename = f"img_{index:03d}{ext}"
    filepath = save_dir / filename

    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        })
        with urllib.request.urlopen(req, timeout=15) as resp:
            filepath.write_bytes(resp.read())
        return str(filepath)
    except Exception as e:
        logger.debug(f"图片下载失败 {url[:60]}: {e}")
        return ""


def generate_full_docx(
    articles: list[dict],
    analysis: dict,
    output_path: Path,
):
    """生成包含全文和嵌入图片的完整 Word 报告。

    Args:
        articles: 文章列表（含 content 和 image_paths）。
        analysis: 分析数据。
        output_path: 输出路径。
    """
    doc = Document()

    # ── 封面标题 ──
    title = doc.add_heading("Chimera Ant 压力测试报告", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = doc.add_heading("CNN Underscored — 家电频道全量采集", level=2)
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph(f"数据来源: {analysis['source_url']}")
    doc.add_paragraph(f"采集时间: {analysis['fetch_time']}")
    doc.add_paragraph(f"文章数量: {analysis['total_articles']} 篇 (含全文+图片)")
    if analysis.get("total_images"):
        doc.add_paragraph(f"图片总数: {analysis['total_images']} 张")
    if analysis.get("total_chars"):
        doc.add_paragraph(f"文字总量: {analysis['total_chars']:,} 字符")

    # ── 概览 ──
    doc.add_heading("一、文章索引", level=1)
    table = doc.add_table(rows=1, cols=3, style="Light Grid Accent 1")
    hdr = table.rows[0].cells
    hdr[0].text = "#"
    hdr[1].text = "标题"
    hdr[2].text = "字符数/图片数"

    for i, art in enumerate(articles, 1):
        row = table.add_row().cells
        row[0].text = str(i)
        row[1].text = art["title"][:80]
        img_count = len(art.get("image_paths", []))
        char_count = len(art.get("content", ""))
        row[2].text = f"{char_count:,} 字 / {img_count} 图"

    # ── 逐篇详情 ──
    doc.add_heading("二、全文内容 + 图片", level=1)

    for i, art in enumerate(articles, 1):
        doc.add_heading(f"第 {i} 篇: {art['title']}", level=2)
        doc.add_paragraph(f"原文链接: {art['url']}")

        # 嵌入图片
        image_paths = art.get("image_paths", [])
        if image_paths:
            doc.add_paragraph(f"[共 {len(image_paths)} 张图片]")
            for img_path in image_paths[:15]:  # 每篇最多 15 张
                try:
                    doc.add_picture(img_path, width=Inches(5.0))
                    last_paragraph = doc.paragraphs[-1]
                    last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                except Exception as e:
                    logger.debug(f"图片嵌入失败 {img_path}: {e}")

        # 全文内容
        content = art.get("content", "")
        if content:
            doc.add_heading("全文内容", level=3)
            # 分段处理
            for para in content.split("\n\n"):
                para = para.strip()
                if para:
                    if para.startswith("[H] "):
                        doc.add_heading(para[4:], level=4)
                    else:
                        doc.add_paragraph(para)

        # 分页
        doc.add_page_break()

    # ── 总结 ──
    doc.add_heading("三、统计摘要", level=1)
    doc.add_paragraph(f"总文章数: {analysis['total_articles']}")
    doc.add_paragraph(f"总字符数: {analysis.get('total_chars', 0):,}")
    doc.add_paragraph(f"总图片数: {analysis.get('total_images', 0)}")
    doc.add_paragraph(f"采集耗时: {analysis.get('elapsed_seconds', 0):.1f} 秒")

    doc.add_paragraph("\n---")
    footer = doc.add_paragraph(f"Chimera Ant 压力测试 | {analysis['fetch_time']}")
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in footer.runs:
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(128, 128, 128)

    doc.save(str(output_path))
    logger.info(f"完整报告已生成: {output_path}")


async def main():
    """压力测试主入口。"""

    start_time = datetime.now()

    logger.info("=" * 60)
    logger.info("Chimera Ant 压力测试启动")
    logger.info("=" * 60)

    # Step 1: 获取列表页
    html = await fetch_page(TARGET_URL)
    if not html:
        logger.error("列表页获取失败")
        return

    # Step 2: 提取文章卡片
    articles = extract_article_cards(html)
    if not articles:
        logger.error("未提取到文章")
        return

    # 只处理前 8 篇
    articles = articles[:8]
    logger.info(f"压力测试目标: {len(articles)} 篇文章")

    # Step 3: 获取每篇文章全文 + 下载图片
    client = TLSClient(profile="chrome124")
    total_chars = 0
    total_images = 0

    for i, art in enumerate(articles):
        logger.info(f"[{i + 1}/{len(articles)}] 抓取: {art['title'][:60]}...")

        # 获取文章 HTML
        article_html = await fetch_page(art["url"])
        if not article_html:
            logger.warning(f"文章 {i + 1} HTML 为空，跳过")
            continue

        # 提取全文和图片 URL
        full_text, image_urls = extract_full_content_and_images(article_html, art["url"])
        art["content"] = full_text
        total_chars += len(full_text)

        # 下载图片
        art["image_paths"] = []
        for j, img_url in enumerate(image_urls):
            local_path = download_image(img_url, IMAGE_DIR, total_images + j)
            if local_path:
                art["image_paths"].append(local_path)
        total_images += len(art["image_paths"])

        logger.info(
            f"  完成: {len(full_text):,} 字符 | "
            f"{len(image_urls)} 张 URL | "
            f"{len(art['image_paths'])} 张已下载"
        )

        # 礼貌延迟
        await asyncio.sleep(2.0)

    # Step 4: 统计
    elapsed = (datetime.now() - start_time).total_seconds()
    analysis = {
        "total_articles": len(articles),
        "total_chars": total_chars,
        "total_images": total_images,
        "elapsed_seconds": elapsed,
        "fetch_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source_url": TARGET_URL,
    }

    # Step 5: 生成 Word
    generate_full_docx(articles, analysis, OUTPUT_DOCX)

    # 摘要
    print(f"\n{'='*60}")
    print("Chimera Ant 压力测试完成")
    print(f"{'='*60}")
    print(f"文章数:   {analysis['total_articles']}")
    print(f"总字符:   {analysis['total_chars']:,}")
    print(f"总图片:   {analysis['total_images']}")
    print(f"耗时:     {analysis['elapsed_seconds']:.1f}s")
    print(f"报告:     {OUTPUT_DOCX}")
    print(f"图片目录: {IMAGE_DIR}")
    print(f"{'='*60}")


if __name__ == "__main__":
    asyncio.run(main())