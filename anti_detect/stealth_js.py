# -*- coding: utf-8 -*-
"""
Stealth JS 注入脚本集
======================
用于消除浏览器自动化特征（webdriver、插件、权限 API、WebGL 等）。
参考 playwright-stealth 和 puppeteer-extra-plugin-stealth 原理，
针对 2024 年主流反爬检测点进行适配。
"""

# ── 所有 stealth 脚本列表 ───────────────────────────────────────────
STEALTH_SCRIPTS = [
    # 1. 删除 navigator.webdriver 标志
    (
        "Object.defineProperty(navigator, 'webdriver', "
        "{get: () => undefined});"
    ),

    # 2. 模拟真实 Chrome runtime 对象
    (
        "window.chrome = {"
        "runtime: {}, "
        "loadTimes: function(){}, "
        "csi: function(){}, "
        "app: {}"
        "};"
    ),

    # 3. 伪造插件列表（无头模式插件列表为空，极易被检测）
    (
        "Object.defineProperty(navigator, 'plugins', {"
        "get: () => ["
        "{name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer'},"
        "{name: 'Chrome PDF Viewer', "
        "filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai'},"
        "{name: 'Native Client', filename: 'internal-nacl-plugin'}"
        "]});"
    ),

    # 4. 修复 permissions API（防止通知权限查询被抓取）
    (
        "const originalQuery = window.navigator.permissions.query;"
        "window.navigator.permissions.query = (parameters) => ("
        "parameters.name === 'notifications' ?"
        "Promise.resolve({ state: Notification.permission }) :"
        "originalQuery(parameters)"
        ");"
    ),

    # 5. 伪造 WebGL 渲染器（防 Canvas 指纹追踪）
    (
        "const getParameter = "
        "WebGLRenderingContext.prototype.getParameter;"
        "WebGLRenderingContext.prototype.getParameter = function(parameter) {"
        "if (parameter === 37445) "
        "return 'Intel Open Source Technology Center';"
        "if (parameter === 37446) "
        "return 'Mesa DRI Intel(R) HD Graphics 620 (Kaby Lake GT2)';"
        "return getParameter.apply(this, arguments);"
        "};"
    ),

    # 6. 修复语言列表
    (
        "Object.defineProperty(navigator, 'languages', {"
        "get: () => ['zh-CN', 'zh', 'en-US', 'en']"
        "});"
    ),

    # 7. 修复 platform 属性
    (
        "Object.defineProperty(navigator, 'platform', {"
        "get: () => 'Win32'"
        "});"
    ),

    # 8. 修复 hardwareConcurrency
    (
        "Object.defineProperty(navigator, 'hardwareConcurrency', {"
        "get: () => 8"
        "});"
    ),

    # 9. 修复 deviceMemory
    (
        "Object.defineProperty(navigator, 'deviceMemory', {"
        "get: () => 8"
        "});"
    ),

    # 10. 隐藏 Chrome 自动化扩展
    (
        "Object.defineProperty(document, 'hidden', {"
        "get: () => false"
        "});"
        "Object.defineProperty(document, 'visibilityState', {"
        "get: () => 'visible'"
        "});"
    ),

    # 11. 修复 Connection 类型（避免 navigator.connection 暴露代理）
    (
        "if (navigator.connection) {"
        "Object.defineProperty(navigator.connection, 'rtt', {"
        "get: () => 100"
        "});"
        "}"
    ),
]