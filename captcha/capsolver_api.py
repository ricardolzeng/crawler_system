# -*- coding: utf-8 -*-
"""
CapSolver 云端打码接口
=======================
封装 CapSolver API，支持 Turnstile、reCAPTCHA、hCaptcha 等主流验证码。
需要有效的 CapSolver API Key。
"""

import asyncio
from typing import Optional

import aiohttp
from loguru import logger

from captcha.solver_base import BaseCaptchaSolver, CaptchaType

# CapSolver API 基础地址
CAPSOLVER_BASE_URL = "https://api.capsolver.com"

# 最大轮询次数和间隔
MAX_POLL_ATTEMPTS = 30
POLL_INTERVAL_SECONDS = 2


class CapsolverClient(BaseCaptchaSolver):
    """CapSolver 云端验证码解决器。

    通过 CapSolver API 解决 Turnstile、reCAPTCHA、hCaptcha 等验证码。
    支持 task 创建和结果轮询。
    """

    def __init__(self, api_key: str):
        """初始化 CapSolver 客户端。

        Args:
            api_key: CapSolver API 密钥。
        """
        super().__init__(solver_name="capsolver")
        self._api_key = api_key

    @property
    def supported_types(self) -> list[CaptchaType]:
        """返回支持的验证码类型。

        Returns:
            [TURNSTILE, RECAPTCHA_V2, RECAPTCHA_V3, HCAPTCHA]
        """
        return [
            CaptchaType.TURNSTILE,
            CaptchaType.RECAPTCHA_V2,
            CaptchaType.RECAPTCHA_V3,
            CaptchaType.HCAPTCHA,
        ]

    async def solve(self, captcha_type: CaptchaType, **kwargs) -> Optional[str]:
        """解决验证码。

        Args:
            captcha_type: 验证码类型。
            **kwargs:
                - site_url (str): 目标页面 URL（必需）。
                - site_key (str): 验证码 sitekey（必需）。
                - action (str): reCAPTCHA v3 的 action 参数。

        Returns:
            验证码 token，失败返回 None。
        """
        site_url = kwargs.get("site_url", "")
        site_key = kwargs.get("site_key", "")
        action = kwargs.get("action", "")

        if captcha_type == CaptchaType.TURNSTILE:
            return await self._solve_turnstile(site_url, site_key)
        elif captcha_type in (CaptchaType.RECAPTCHA_V2, CaptchaType.RECAPTCHA_V3):
            return await self._solve_recaptcha(site_url, site_key, action)
        elif captcha_type == CaptchaType.HCAPTCHA:
            return await self._solve_hcaptcha(site_url, site_key)
        else:
            logger.error(f"不支持的验证码类型: {captcha_type}")
            return None

    async def _create_task(self, task_payload: dict) -> Optional[str]:
        """向 CapSolver 提交验证码任务。

        Args:
            task_payload: 任务参数，包含 type、websiteURL、websiteKey 等。

        Returns:
            任务 ID，提交失败返回 None。
        """
        payload = {
            "clientKey": self._api_key,
            "task": task_payload,
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{CAPSOLVER_BASE_URL}/createTask",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    data = await resp.json()
                    if data.get("errorId") != 0:
                        logger.error(
                            f"创建任务失败: {data.get('errorDescription', '未知错误')}"
                        )
                        return None
                    task_id = data.get("taskId")
                    logger.info(f"CapSolver 任务创建成功: {task_id}")
                    return task_id
        except Exception as e:
            logger.error(f"CapSolver API 请求异常: {e}")
            return None

    async def _poll_result(self, task_id: str) -> Optional[str]:
        """轮询获取验证码解决结果。

        Args:
            task_id: CapSolver 任务 ID。

        Returns:
            验证码 token，超时或失败返回 None。
        """
        payload = {
            "clientKey": self._api_key,
            "taskId": task_id,
        }
        for attempt in range(MAX_POLL_ATTEMPTS):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        f"{CAPSOLVER_BASE_URL}/getTaskResult",
                        json=payload,
                        timeout=aiohttp.ClientTimeout(total=10),
                    ) as resp:
                        data = await resp.json()
                        status = data.get("status")
                        if status == "ready":
                            token = data.get("solution", {}).get("token") or data.get(
                                "solution", {}
                            ).get("gRecaptchaResponse")
                            logger.info(f"验证码解决成功 (尝试 {attempt + 1} 次)")
                            return token
                        elif status == "processing":
                            logger.debug(
                                f"验证码处理中... ({attempt + 1}/{MAX_POLL_ATTEMPTS})"
                            )
                        else:
                            logger.error(
                                f"未知状态: {status}, error: {data.get('errorDescription', '')}"
                            )
                            return None
            except Exception as e:
                logger.warning(f"轮询异常: {e}")
            await asyncio.sleep(POLL_INTERVAL_SECONDS)

        logger.error("验证码解决超时")
        return None

    async def _solve_turnstile(
        self, site_url: str, site_key: str
    ) -> Optional[str]:
        """解决 Cloudflare Turnstile 验证码。

        Args:
            site_url: 目标页面 URL。
            site_key: Turnstile sitekey。

        Returns:
            Turnstile token。
        """
        task_payload = {
            "type": "AntiTurnstileTaskProxyLess",
            "websiteURL": site_url,
            "websiteKey": site_key,
        }
        task_id = await self._create_task(task_payload)
        if not task_id:
            return None
        return await self._poll_result(task_id)

    async def _solve_recaptcha(
        self, site_url: str, site_key: str, action: str = ""
    ) -> Optional[str]:
        """解决 Google reCAPTCHA v2/v3。

        Args:
            site_url: 目标页面 URL。
            site_key: reCAPTCHA sitekey。
            action: v3 的 action 参数。

        Returns:
            reCAPTCHA token。
        """
        task_payload = {
            "type": "ReCaptchaV2TaskProxyLess",
            "websiteURL": site_url,
            "websiteKey": site_key,
        }
        if action:
            task_payload["type"] = "ReCaptchaV3TaskProxyLess"
            task_payload["pageAction"] = action

        task_id = await self._create_task(task_payload)
        if not task_id:
            return None
        return await self._poll_result(task_id)

    async def _solve_hcaptcha(
        self, site_url: str, site_key: str
    ) -> Optional[str]:
        """解决 hCaptcha 验证码。

        Args:
            site_url: 目标页面 URL。
            site_key: hCaptcha sitekey。

        Returns:
            hCaptcha token。
        """
        task_payload = {
            "type": "HCaptchaTaskProxyLess",
            "websiteURL": site_url,
            "websiteKey": site_key,
        }
        task_id = await self._create_task(task_payload)
        if not task_id:
            return None
        return await self._poll_result(task_id)