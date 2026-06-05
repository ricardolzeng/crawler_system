# Crawler System 快速使用说明

## 1. 安装

Windows 10/11 上建议使用 Python 3.11+，并先安装 Google Chrome。

```powershell
python -m pip install -r requirements.txt
playwright install chromium
```

如果 Chrome 不在默认路径，可设置环境变量：

```powershell
setx CHROME_EXECUTABLE_PATH "C:\Program Files\Google\Chrome\Application\chrome.exe"
```

## 2. 运行新闻站点采集

```powershell
python run_task.py --profile cnn --url "https://edition.cnn.com/world"
python run_task.py --profile bild --url "https://www.bild.de/"
```

批量 URL 可写入 `urls.txt`，每行一个 URL：

```powershell
python run_task.py --profile cnn --urls-file urls.txt
```

## 3. 运行 Amazon 公开数据采集

美国站：

```powershell
python run_task.py --profile amazon_us --keyword "air fryer" --zipcode 10001
```

德国站：

```powershell
python run_task.py --profile amazon_de --keyword "kaffeemaschine" --zipcode 10115
```

如已有商品详情页 URL：

```powershell
python run_task.py --profile amazon_us --url "https://www.amazon.com/dp/XXXXXXXXXX"
```

## 3.1 运行 SharkNinja 产品评论采集

SharkNinja 德国站的评论区由 Bazaarvoice 延迟加载，网络慢时需要给脚本更长等待时间。

```powershell
python scripts\crawl_sharkninja_reviews.py --url "https://www.sharkninja.de/ninja-max-6-in-1-dual-zone-heissluftfritteuse-95-l/DZ400EU.html?dwvar_DZ400EU_color=515558" --review-wait-seconds 300
```

如果想看到浏览器窗口，便于确认评论区是否加载：

```powershell
python scripts\crawl_sharkninja_reviews.py --url "https://www.sharkninja.de/ninja-max-6-in-1-dual-zone-heissluftfritteuse-95-l/DZ400EU.html?dwvar_DZ400EU_color=515558" --review-wait-seconds 300 --headed
```

输出文件会生成在 `reports` 目录：

- `sharkninja_reviews_*.jsonl`
- `sharkninja_reviews_*.xlsx`
- `sharkninja_reviews_*.docx`

如果最终没有提取到评论，脚本会保存调试文件：

- `data/sharkninja_reviews_debug.html`
- `data/sharkninja_reviews_debug.png`

## 4. 使用公司商用 IP / 代理

单个代理：

```powershell
python run_task.py --profile amazon_us --keyword "vacuum cleaner" --proxy "http://user:pass@host:port"
```

多个代理写入 `proxies.txt`，每行一个：

```powershell
python run_task.py --profile amazon_de --keyword "staubsauger" --proxies-file proxies.txt
```

## 5. 定时运行

程序自身循环运行：

```powershell
python run_task.py --profile cnn --urls-file urls.txt --interval-minutes 60
```

也可以用 Windows“任务计划程序”定时执行上面的命令。

## 6. 输出位置

- 原始 JSON Lines: `data/output.json`
- SQLite 数据库: `data/crawler.db`
- Word 报告: `reports/*.docx`
- Excel 报告: `reports/*.xlsx`

系统会持久化去重：同一 URL、ASIN 或记录内容在后续定时任务中不会重复写入。

## 7. 失败处理策略

系统会识别 403/429、验证码、挑战页、空页面等异常信号，并执行：

1. 记录健康状态和告警；
2. 降低请求速率；
3. 代理失败反馈；
4. `auto` 策略下必要时从 HTTP 模式升级到浏览器模式；
5. 对验证码类页面记录告警并暂停盲目突破。
