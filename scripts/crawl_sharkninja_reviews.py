# -*- coding: utf-8 -*-
"""
采集 SharkNinja 德国站产品评论
==============================

评论区由 Bazaarvoice JS 组件延迟加载。脚本使用 Playwright 打开页面，
滚动到评论区域，并按固定间隔轮询评论数量，适合网络较慢的本地环境。

示例:
    python scripts/crawl_sharkninja_reviews.py --url "https://www.sharkninja.de/..."
    python scripts/crawl_sharkninja_reviews.py --url "https://www.sharkninja.de/..." --review-wait-seconds 300 --headed
"""

import argparse
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger
from playwright.async_api import Page, async_playwright

from config import DATA_DIR, REPORT_DIR
from storage.exporters import DataExporter


DEFAULT_URL = (
    "https://www.sharkninja.de/"
    "ninja-max-6-in-1-dual-zone-heissluftfritteuse-95-l/"
    "DZ400EU.html?dwvar_DZ400EU_color=515558"
)

REVIEW_EXTRACT_JS = r"""
() => {
  const norm = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const pickText = (root, selectors) => {
    for (const selector of selectors) {
      const node = root.querySelector(selector);
      const text = norm(node && node.innerText);
      if (text) return text;
    }
    return '';
  };
  const pickAttr = (root, selectors, attrs) => {
    for (const selector of selectors) {
      const node = root.querySelector(selector);
      if (!node) continue;
      for (const attr of attrs) {
        const value = norm(node.getAttribute(attr));
        if (value) return value;
      }
    }
    return '';
  };
  const parseRating = (text) => {
    const match = String(text || '').match(/([0-5](?:[.,]\d)?)/);
    return match ? match[1].replace(',', '.') : '';
  };

  const selectors = [
    '[data-bv-review-id]',
    '.bv-content-item',
    '.bv-review',
    '[itemprop="review"]',
    '[data-testid*="review"]'
  ];
  const nodes = Array.from(document.querySelectorAll(selectors.join(',')));
  const seen = new Set();

  return nodes.map((node, index) => {
    const reviewId = norm(node.getAttribute('data-bv-review-id')) || `dom-${index}`;
    if (seen.has(reviewId)) return null;
    seen.add(reviewId);

    const ratingText = pickAttr(
      node,
      [
        '.bv-rating-stars-container',
        '.bv-rating',
        '[aria-label*="Stern"]',
        '[aria-label*="star"]',
        '[title*="Stern"]',
        '[title*="star"]'
      ],
      ['aria-label', 'title']
    ) || pickText(
      node,
      ['.bv-rating', '.bv-rating-stars-container', '[itemprop="reviewRating"]']
    );

    const reviewTitle = pickText(
      node,
      [
        '.bv-content-title',
        '.bv-review-title',
        '[data-bv-content-title]',
        '[itemprop="name"]',
        'h3',
        'h4'
      ]
    );
    const reviewText = pickText(
      node,
      [
        '.bv-content-summary-body-text',
        '.bv-content-details',
        '.bv-review-content',
        '[itemprop="reviewBody"]',
        'p'
      ]
    );

    return {
      review_id: reviewId,
      review_title: reviewTitle,
      review_text: reviewText,
      rating: parseRating(ratingText),
      rating_raw: ratingText,
      author: pickText(
        node,
        [
          '.bv-author',
          '.bv-content-author-name',
          '.bv-author-usernickname',
          '[itemprop="author"]'
        ]
      ),
      review_date: pickAttr(node, ['time', '.bv-content-datetime'], ['datetime'])
        || pickText(node, ['time', '.bv-content-datetime', '.bv-review-date']),
      verified: pickText(node, ['.bv-content-badge', '.bv-verified-buyer', '[class*="verified"]'])
    };
  }).filter((item) => item && (item.review_text || item.review_title));
}
"""


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数。"""
    parser = argparse.ArgumentParser(description="采集 SharkNinja 德国站 Bazaarvoice 产品评论")
    parser.add_argument("--url", default=DEFAULT_URL, help="产品详情页 URL")
    parser.add_argument("--review-wait-seconds", type=int, default=180, help="等待评论加载的最长秒数")
    parser.add_argument("--stable-rounds", type=int, default=4, help="评论数量稳定多少轮后结束")
    parser.add_argument("--poll-seconds", type=float, default=3.0, help="评论加载轮询间隔")
    parser.add_argument("--max-reviews", type=int, default=200, help="最多采集多少条评论")
    parser.add_argument("--headed", action="store_true", help="显示浏览器窗口，便于本地观察")
    parser.add_argument("--slow-mo", type=int, default=0, help="Playwright 操作延迟毫秒")
    parser.add_argument("--output-prefix", default="sharkninja_reviews", help="输出文件名前缀")
    return parser


async def accept_cookies(page: Page):
    """尝试接受 Cookie 弹窗。"""
    patterns = [
        "Alle akzeptieren",
        "Akzeptieren",
        "Ich stimme zu",
        "Accept all",
        "Accept",
    ]
    for text in patterns:
        try:
            button = page.get_by_role("button", name=re.compile(text, re.I))
            if await button.count() > 0:
                await button.first.click(timeout=3000)
                logger.info(f"已点击 Cookie 按钮: {text}")
                await page.wait_for_timeout(1000)
                return
        except Exception:
            continue


async def prepare_reviews_area(page: Page):
    """滚动并尝试激活评论区域。"""
    try:
        await page.locator("#reviews").scroll_into_view_if_needed(timeout=10000)
    except Exception:
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    await page.wait_for_timeout(1500)
    await page.mouse.wheel(0, 900)
    await page.wait_for_timeout(1000)


async def click_more_reviews(page: Page) -> bool:
    """尝试点击更多评论按钮。"""
    clicked = await page.evaluate(
        r"""
        () => {
          const visible = (el) => {
            const style = window.getComputedStyle(el);
            const rect = el.getBoundingClientRect();
            return style.visibility !== 'hidden' && style.display !== 'none'
              && rect.width > 0 && rect.height > 0;
          };
          const pattern = /(mehr|weitere|anzeigen|load more|show more|more reviews)/i;
          const candidates = Array.from(document.querySelectorAll('button,a'))
            .filter((el) => visible(el) && pattern.test((el.innerText || el.textContent || '').trim()));
          if (!candidates.length) return false;
          candidates[candidates.length - 1].click();
          return true;
        }
        """
    )
    if clicked:
        logger.info("已点击更多评论按钮")
        await page.wait_for_timeout(2500)
    return bool(clicked)


async def extract_reviews_from_page(page: Page) -> list[dict[str, Any]]:
    """从主页面和 iframe 中提取评论。"""
    all_reviews = []
    for frame in page.frames:
        try:
            frame_reviews = await frame.evaluate(REVIEW_EXTRACT_JS)
        except Exception:
            continue
        if frame_reviews:
            all_reviews.extend(frame_reviews)

    deduped = []
    seen = set()
    for review in all_reviews:
        key = review.get("review_id") or (
            review.get("review_title", ""),
            review.get("review_text", "")[:80],
            review.get("author", ""),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(review)
    return deduped


async def collect_reviews(page: Page, args: argparse.Namespace) -> list[dict[str, Any]]:
    """等待并采集评论，适配慢网络下的延迟加载。"""
    deadline = asyncio.get_running_loop().time() + args.review_wait_seconds
    best_reviews: list[dict[str, Any]] = []
    stable_rounds = 0

    while asyncio.get_running_loop().time() < deadline:
        await prepare_reviews_area(page)
        reviews = await extract_reviews_from_page(page)

        if len(reviews) > len(best_reviews):
            best_reviews = reviews
            stable_rounds = 0
            logger.info(f"当前已加载评论数: {len(best_reviews)}")
        else:
            stable_rounds += 1
            logger.info(
                f"评论数暂未增长: {len(best_reviews)} "
                f"(稳定 {stable_rounds}/{args.stable_rounds})"
            )

        if len(best_reviews) >= args.max_reviews:
            return best_reviews[: args.max_reviews]

        clicked = await click_more_reviews(page)
        if clicked:
            stable_rounds = 0

        if best_reviews and stable_rounds >= args.stable_rounds:
            return best_reviews

        await page.wait_for_timeout(int(args.poll_seconds * 1000))

    return best_reviews[: args.max_reviews]


async def crawl(args: argparse.Namespace) -> list[dict[str, Any]]:
    """执行评论采集。"""
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            headless=not args.headed,
            slow_mo=args.slow_mo,
        )
        context = await browser.new_context(
            locale="de-DE",
            timezone_id="Europe/Berlin",
            viewport={"width": 1440, "height": 1200},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()
        page.set_default_timeout(max(30000, args.review_wait_seconds * 1000))

        logger.info(f"打开页面: {args.url}")
        await page.goto(args.url, wait_until="domcontentloaded", timeout=90000)
        await accept_cookies(page)

        product_title = ""
        try:
            product_title = (await page.locator("h1").first.inner_text(timeout=10000)).strip()
        except Exception:
            pass

        product_id = ""
        product_id_match = re.search(r"/([A-Z0-9]+)\.html", args.url)
        if product_id_match:
            product_id = product_id_match.group(1)

        reviews = await collect_reviews(page, args)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for review in reviews:
            review.update(
                {
                    "type": "product_review",
                    "site_profile": "sharkninja_de",
                    "product_id": product_id,
                    "product_title": product_title,
                    "source_url": args.url,
                    "fetched_at": now,
                }
            )

        if not reviews:
            debug_html = DATA_DIR / "sharkninja_reviews_debug.html"
            debug_png = DATA_DIR / "sharkninja_reviews_debug.png"
            debug_html.write_text(await page.content(), encoding="utf-8")
            await page.screenshot(path=str(debug_png), full_page=True)
            logger.warning(f"未提取到评论，已保存调试文件: {debug_html}, {debug_png}")

        await context.close()
        await browser.close()
        return reviews


def write_jsonl(records: list[dict[str, Any]], path: Path):
    """写出 JSON Lines 调试文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


async def async_main(args: argparse.Namespace):
    """异步入口。"""
    records = await crawl(args)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    prefix = f"{args.output_prefix}_{stamp}"
    jsonl_path = REPORT_DIR / f"{prefix}.jsonl"
    xlsx_path = REPORT_DIR / f"{prefix}.xlsx"
    docx_path = REPORT_DIR / f"{prefix}.docx"

    fields = [
        "product_id",
        "product_title",
        "rating",
        "review_title",
        "review_text",
        "author",
        "review_date",
        "verified",
        "source_url",
        "fetched_at",
    ]
    write_jsonl(records, jsonl_path)
    exporter = DataExporter()
    exporter.records_to_xlsx(records, output_path=xlsx_path, fields=fields, sheet_name="reviews")
    exporter.records_to_docx(
        records,
        output_path=docx_path,
        title="SharkNinja 产品评论采集报告",
        fields=fields,
    )
    logger.info(f"完成，评论数: {len(records)}")
    logger.info(f"JSONL: {jsonl_path}")
    logger.info(f"Excel: {xlsx_path}")
    logger.info(f"Word: {docx_path}")


def main():
    """命令行入口。"""
    args = build_parser().parse_args()
    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
