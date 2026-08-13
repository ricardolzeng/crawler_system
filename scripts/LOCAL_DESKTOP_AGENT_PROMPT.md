# Created by Ricardo
# 本地 Cursor Desktop 新开任务 — 直接复制下面「提示词」

## 你要做的事（1 分钟）

1. 打开 **Cursor Desktop**（不要用 Cloud Agent）
2. 打开仓库：`crawler_system`
3. 确认桌面上有你的原表，建议文件名：
   - `COSORI MDS Price Tracking.xlsx`
4. 新开一个 **Local Agent**，把下面提示词整段粘贴发送
5. 或直接双击运行：
   - `scripts\run_cosori_mds_desktop.bat`

---

## 提示词（复制这段）

```text
本地任务：COSORI MDS Price Tracking（桌面）

请在本机 Windows 继续执行 MediaMarkt/Saturn 的 COSORI 价格循环监控。

硬性要求：
1. 只更新我桌面上的现有 xlsx（优先文件名 “COSORI MDS Price Tracking.xlsx”），严格按该文件已有格式追加/更新，不要另起一套报表格式。
2. 使用本仓库 crawler_system；本机优先直连 mediamarkt.de（可用有头浏览器过验证码）。
3. 先打开桌面 xlsx，读清 sheet/表头/历史日期结构，再改脚本并跑一轮，把结果写回同一文件。
4. 跑通后给我：更新了哪些行/列、当前各 SKU 价格、如何每小时循环。

入口脚本：
- scripts/run_cosori_mds_desktop.bat
- scripts/cosori_mds_price_tracking.py --desktop-xlsx --headed
```

---

## 为什么要转本地

云端机房 IP 访问 MediaMarkt 容易被验证码拦截；你本机住宅网络 + 有头浏览器更接近你之前那台电脑的循环任务环境。
