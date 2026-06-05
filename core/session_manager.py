# -*- coding: utf-8 -*-
"""
Session 池与 Cookie 持久化
===========================
管理多个 curl_cffi Session 实例，实现 Cookie 持久化存储、
Session 复用与自动过期清理。
使用本地 JSON 文件存储 Cookie，无需外部数据库。
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Optional

from curl_cffi.requests import AsyncSession
from loguru import logger

from config import DATA_DIR

# Cookie 存储文件
COOKIE_FILE = DATA_DIR / "sessions.json"


class SessionManager:
    """Session 池管理器。

    负责 Session 的创建、复用、Cookie 持久化和过期清理。
    使用 JSON 文件本地存储 Session 状态，Windows 开箱即用。
    """

    def __init__(self, pool_size: int = 5):
        """初始化 Session 管理器。

        Args:
            pool_size: Session 池最大容量。
        """
        self._pool_size = pool_size
        self._sessions: dict[str, dict] = {}
        self._lock = asyncio.Lock()
        self._load_cookies()

    def _load_cookies(self):
        """从本地 JSON 文件加载持久化的 Cookie 数据。"""
        if not COOKIE_FILE.exists():
            return
        try:
            with open(COOKIE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                self._sessions = data.get("sessions", {})
                logger.info(f"已加载 {len(self._sessions)} 个持久化 Session")
        except (json.JSONDecodeError, OSError) as e:
            logger.warning(f"Session 文件加载失败: {e}")

    def _save_cookies(self):
        """将当前 Session 状态持久化到本地 JSON 文件。"""
        data = {
            "sessions": self._sessions,
            "updated_at": time.time(),
        }
        with open(COOKIE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    async def get_session(self, domain: str, profile: str = "chrome124") -> AsyncSession:
        """获取或创建指定域名的 Session。

        优先复用已有 Session，未命中时创建新 Session。
        超过池容量时自动淘汰最旧的 Session。

        Args:
            domain: 目标域名，用于 Session 隔离。
            profile: TLS 指纹 profile。

        Returns:
            curl_cffi 的 AsyncSession 实例。
        """
        async with self._lock:
            key = f"{domain}:{profile}"
            if key in self._sessions:
                self._sessions[key]["last_access"] = time.time()
                return self._sessions[key]["session"]

            # 淘汰最旧 Session
            if len(self._sessions) >= self._pool_size:
                oldest_key = min(
                    self._sessions,
                    key=lambda k: self._sessions[k]["last_access"],
                )
                del self._sessions[oldest_key]
                logger.debug(f"淘汰过期 Session: {oldest_key}")

            session = AsyncSession(impersonate=profile)
            self._sessions[key] = {
                "session": session,
                "created_at": time.time(),
                "last_access": time.time(),
            }
            self._save_cookies()
            logger.debug(f"创建新 Session: {key}")
            return session

    async def update_cookies(self, domain: str, new_cookies: dict, profile: str = "chrome124"):
        """更新指定域名的 Cookie。

        Args:
            domain: 域名。
            new_cookies: 新的 Cookie 字典。
            profile: TLS 指纹 profile。
        """
        async with self._lock:
            key = f"{domain}:{profile}"
            if key in self._sessions:
                session = self._sessions[key]["session"]
                if session.cookies:
                    session.cookies.update(new_cookies)
            self._save_cookies()

    async def clear_session(self, domain: Optional[str] = None):
        """清除指定域名或全部 Session。

        Args:
            domain: 域名，为 None 时清除全部。
        """
        async with self._lock:
            if domain:
                keys_to_remove = [
                    k for k in self._sessions if k.startswith(domain)
                ]
                for key in keys_to_remove:
                    del self._sessions[key]
                logger.info(f"已清除域名 {domain} 的 {len(keys_to_remove)} 个 Session")
            else:
                self._sessions.clear()
                logger.info("已清除全部 Session")
            self._save_cookies()

    @property
    def active_sessions(self) -> int:
        """当前活跃的 Session 数量。

        Returns:
            Session 数量。
        """
        return len(self._sessions)