# Created by Ricardo
# COSORI MDS Price Tracking 使用说明

MDS = **MediaMarkt DE / Saturn**（MediaMarkt-Saturn 德国零售渠道）。

## 推荐：转到 Windows 桌面本地跑

云端 IP 容易被 MediaMarkt 验证码拦截。请用 Cursor **Desktop 本地 Agent**，或双击：

`scripts\run_cosori_mds_desktop.bat`

本地任务提示词见：`scripts\LOCAL_DESKTOP_AGENT_PROMPT.md`

桌面目标表（按已有格式更新）：
- 优先：`%USERPROFILE%\Desktop\COSORI MDS Price Tracking.xlsx`
- 找不到时会自动创建同名模板；请把你的原表覆盖/改成这个名字

## 怎么跑

```powershell
pip install -r requirements.txt
playwright install chromium

# 桌面本地：写回桌面 xlsx + 有头浏览器
python scripts\cosori_mds_price_tracking.py --desktop-xlsx --headed

# 每 60 分钟循环
python scripts\cosori_mds_price_tracking.py --desktop-xlsx --headed --interval-minutes 60
```

## 输出

- 桌面原表（若启用 `--desktop-xlsx`）
- `reports/` 备份 CSV/Excel
- `data/cosori_mds_latest.json` + `data/cosori_mds_price_history.jsonl`

## 状态字段

| status | 含义 |
| --- | --- |
| `ok` | 拿到 MediaMarkt/Saturn 价格 |
| `not_listed` | 当前未见 MDS 挂价 |
| `blocked` | 被验证码/反爬拦截 |
