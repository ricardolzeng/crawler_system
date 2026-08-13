# Created by Ricardo
# COSORI MDS Price Tracking 使用说明

MDS = **MediaMarkt DE / Saturn**（MediaMarkt-Saturn 德国零售渠道）。

旧电脑桌面上的循环任务已在本仓库重建为：

- 产品清单：`config_files/cosori_mds_products.json`
- 循环脚本：`scripts/cosori_mds_price_tracking.py`
- 输出目录：`reports/`（CSV/Excel）+ `data/cosori_mds_latest.json` + `data/cosori_mds_price_history.jsonl`

## 怎么跑

```powershell
pip install -r requirements.txt
playwright install chromium

# 跑一轮（自动：Klarna → Idealo → MediaMarkt）
python scripts\cosori_mds_price_tracking.py

# 每 60 分钟循环（适合挂机）
python scripts\cosori_mds_price_tracking.py --source klarna --interval-minutes 60

# 本机直连 MediaMarkt（有头浏览器，方便过验证码）
python scripts\cosori_mds_price_tracking.py --source mediamarkt --headed
```

## 输出字段说明

| 字段 | 含义 |
| --- | --- |
| `sku` | COSORI 型号 |
| `price_eur` | MediaMarkt/Saturn 当前挂价（欧元） |
| `merchant` | 实际命中的商家名 |
| `source` | 本轮用的数据源（klarna / idealo / mediamarkt） |
| `status` | `ok` 有价；`not_listed` MDS 当前未挂价；`blocked` 被验证码拦截 |

## 注意

- 云端机房 IP 直连 `mediamarkt.de` / `idealo.de` 常被验证码拦截；默认用 Klarna Shopping 里的 MediaMarkt 商家报价更稳。
- 本机 Windows（住宅网络）可用 `--source mediamarkt --headed` 直连商品页。
- 增删监控型号：编辑 `config_files/cosori_mds_products.json` 即可。
