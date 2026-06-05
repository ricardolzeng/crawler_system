# -*- coding: utf-8 -*-
"""
浏览器指纹管理
===============
提供 Canvas、WebGL、Audio 等浏览器指纹的伪装与一致性校验。
用于在 nodriver 环境下注入 JS 修改指纹特征，规避设备指纹追踪。
"""

import hashlib
import random
from typing import Optional


# ── Canvas 指纹干扰 JS ──────────────────────────────────────────────
CANVAS_STEALTH_JS = """
(function() {
    const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
    const originalToBlob = HTMLCanvasElement.prototype.toBlob;
    const originalGetImageData = CanvasRenderingContext2D.prototype.getImageData;

    const noise = function(canvas, context) {
        if (context.getImageData) {
            const imageData = originalGetImageData.call(context, 0, 0, canvas.width, canvas.height);
            for (let i = 0; i < imageData.data.length; i += 4) {
                imageData.data[i] += Math.floor(Math.random() * 2);
            }
        }
    };

    HTMLCanvasElement.prototype.toDataURL = function() {
        const ctx = this.getContext('2d');
        if (ctx) noise(this, ctx);
        return originalToDataURL.apply(this, arguments);
    };
    HTMLCanvasElement.prototype.toBlob = function() {
        const ctx = this.getContext('2d');
        if (ctx) noise(this, ctx);
        return originalToBlob.apply(this, arguments);
    };
})();
"""

# ── WebGL 指纹伪装 JS ──────────────────────────────────────────────
WEBGL_STEALTH_JS = """
(function() {
    const vendorMap = {
        37445: 'Intel Open Source Technology Center',
        7936: 'Intel',
        7937: 'Intel(R) HD Graphics 620',
        37446: 'Mesa DRI Intel(R) HD Graphics 620 (Kaby Lake GT2)'
    };

    const getParameterProto = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {
        if (vendorMap[parameter]) {
            return vendorMap[parameter];
        }
        return getParameterProto.apply(this, arguments);
    };

    if (typeof WebGL2RenderingContext !== 'undefined') {
        const getParameterProto2 = WebGL2RenderingContext.prototype.getParameter;
        WebGL2RenderingContext.prototype.getParameter = function(parameter) {
            if (vendorMap[parameter]) {
                return vendorMap[parameter];
            }
            return getParameterProto2.apply(this, arguments);
        };
    }
})();
"""

# ── AudioContext 指纹伪装 JS ────────────────────────────────────────
AUDIO_STEALTH_JS = """
(function() {
    const originalGetChannelData = AudioBuffer.prototype.getChannelData;
    AudioBuffer.prototype.getChannelData = function() {
        const data = originalGetChannelData.apply(this, arguments);
        for (let i = 0; i < data.length; i++) {
            data[i] += Math.random() * 1e-10;
        }
        return data;
    };
})();
"""

# ── 屏幕分辨率一致性脚本 ───────────────────────────────────────────
SCREEN_CONSISTENCY_JS = """
Object.defineProperty(screen, 'availWidth', {get: () => screen.width});
Object.defineProperty(screen, 'availHeight', {get: () => screen.height});
Object.defineProperty(screen, 'colorDepth', {get: () => 24});
Object.defineProperty(screen, 'pixelDepth', {get: () => 24});
"""

# 汇总所有指纹伪装脚本
FINGERPRINT_SCRIPTS = [
    CANVAS_STEALTH_JS,
    WEBGL_STEALTH_JS,
    AUDIO_STEALTH_JS,
    SCREEN_CONSISTENCY_JS,
]


class FingerprintManager:
    """浏览器指纹管理器。

    提供指纹伪装脚本和指纹一致性校验功能。
    可在 nodriver 或 DrissionPage 环境中注入使用。
    """

    def __init__(self):
        """初始化指纹管理器，生成唯一会话 ID 用于一致性校验。"""
        self._session_id = hashlib.sha256(
            str(random.getrandbits(256)).encode()
        ).hexdigest()[:16]

    @property
    def stealth_scripts(self) -> list[str]:
        """获取所有指纹伪装 JS 脚本列表。

        Returns:
            包含 Canvas/WebGL/Audio/屏幕 伪装脚本的列表。
        """
        return FINGERPRINT_SCRIPTS

    @staticmethod
    def verify_fingerprint_consistency(
        tls_ua: str,
        http_ua: str,
        js_ua: Optional[str] = None,
    ) -> bool:
        """校验 TLS 层、HTTP 头和 JS 层的 UA 指纹一致性。

        三层 UA 不一致会被高级反爬系统识别为异常。

        Args:
            tls_ua: TLS 层的 UA 字符串（curl_cffi 返回）。
            http_ua: HTTP 请求头中的 UA。
            js_ua: navigator.userAgent 的 UA，可选。

        Returns:
            True 表示三层指纹一致。
        """
        if tls_ua != http_ua:
            return False
        if js_ua and js_ua != http_ua:
            return False
        return True

    @property
    def session_id(self) -> str:
        """获取当前会话的唯一 ID。

        Returns:
            16 字符的十六进制会话标识。
        """
        return self._session_id