@echo off
REM Created by Ricardo
REM COSORI MDS Price Tracking - Windows 桌面本地启动器
chcp 65001 >nul
setlocal EnableExtensions

cd /d "%~dp0\.."
set "PYTHONUTF8=1"

echo ============================================
echo  COSORI MDS Price Tracking (Desktop Local)
echo  工作目录: %CD%
echo  桌面目录: %USERPROFILE%\Desktop
echo ============================================

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 python，请先安装 Python 3.11+ 并勾选 Add to PATH
  pause
  exit /b 1
)

echo [1/3] 检查依赖...
python -m pip install -q -r requirements.txt
python -m pip install -q openpyxl curl_cffi loguru playwright pandas
python -m playwright install chromium >nul 2>nul

echo [2/3] 开始抓取并写回桌面 xlsx...
REM 默认：优先 MediaMarkt 有头模式（本机更稳），写回桌面原表
python scripts\cosori_mds_price_tracking.py --source auto --headed --desktop-xlsx --interval-minutes 0 %*

if errorlevel 1 (
  echo.
  echo [失败] 本轮执行出错，请向上滚动查看日志。
  echo 日志文件: logs\cosori_mds_price.log
  pause
  exit /b 1
)

echo.
echo [3/3] 完成。请检查桌面上的 COSORI MDS Price Tracking.xlsx
echo 如需每 60 分钟循环，请运行:
echo   scripts\run_cosori_mds_desktop.bat --interval-minutes 60
echo.
pause
endlocal
