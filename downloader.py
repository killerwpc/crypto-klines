"""
币安 USDT 永续合约 K线数据下载器
支持多币种 × 多周期，保存为 CSV，打包 ZIP 后发邮件
"""

import os
import csv
import time
import zipfile
import requests
import tempfile
from datetime import datetime, timezone, timedelta

# ── 配置 ──────────────────────────────────────────────
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]
INTERVALS = ["15m", "1h", "4h", "1d"]
LOOKBACK_DAYS = 30          # 每次下载最近 N 天的数据
MAX_LIMIT = 1500            # 每次 API 请求最多 1500 根 K 线
BASE_URL = "https://fapi.binance.com/fapi/v1/klines"

# 邮件配置（从环境变量读取）
SENDER_EMAIL    = os.environ.get("SENDER_EMAIL", "")
SENDER_PASSWORD = os.environ.get("SENDER_PASSWORD", "")
RECIPIENT_EMAIL = os.environ.get("RECIPIENT_EMAIL", "killerwpc@qq.com")

COLUMNS = ["open_time", "open", "high", "low", "close", "volume",
           "close_time", "quote_volume", "trades",
           "taker_buy_base", "taker_buy_quote", "ignore"]


# ── K线下载 ───────────────────────────────────────────
def interval_to_ms(interval: str) -> int:
    """将 Binance interval 字符串转换为毫秒数"""
    unit = interval[-1]
    value = int(interval[:-1])
    ms_map = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}
    return value * ms_map[unit]


def fetch_klines(symbol: str, interval: str, start_ms: int, end_ms: int) -> list:
    """分页拉取指定时间范围内的全部 K 线"""
    all_klines = []
    current = start_ms
    step_ms = interval_to_ms(interval) * MAX_LIMIT

    while current < end_ms:
        params = {
            "symbol": symbol,
            "interval": interval,
            "startTime": current,
            "endTime": min(current + step_ms - 1, end_ms),
            "limit": MAX_LIMIT,
        }
        try:
            resp = requests.get(BASE_URL, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"  [ERROR] {symbol} {interval} 请求失败: {e}")
            break

        if not data:
            break

        all_klines.extend(data)
        current = data[-1][6] + 1   # close_time + 1ms
        time.sleep(0.1)             # 避免触发频率限制

    return all_klines


def save_csv(klines: list, filepath: str):
    """将 K 线数据保存为 CSV"""
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for k in klines:
            writer.writerow(k)


# ── 主流程 ────────────────────────────────────────────
def run():
    now_utc = datetime.now(timezone.utc)
    end_ms = int(now_utc.timestamp() * 1000)
    start_ms = int((now_utc - timedelta(days=LOOKBACK_DAYS)).timestamp() * 1000)

    date_str = now_utc.strftime("%Y%m%d")
    tmpdir = tempfile.mkdtemp()
    zip_path = os.path.join(tmpdir, f"crypto_klines_{date_str}.zip")

    csv_files = []
    total = len(SYMBOLS) * len(INTERVALS)
    done = 0

    print(f"开始下载，共 {total} 个任务...")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for symbol in SYMBOLS:
            for interval in INTERVALS:
                done += 1
                print(f"[{done}/{total}] {symbol} {interval} ...")
                klines = fetch_klines(symbol, interval, start_ms, end_ms)
                if klines:
                    csv_name = f"{symbol}_{interval}_{date_str}.csv"
                    csv_path = os.path.join(tmpdir, csv_name)
                    save_csv(klines, csv_path)
                    zf.write(csv_path, csv_name)
                    csv_files.append(csv_name)
                    print(f"  -> {len(klines)} 条 K 线，已保存 {csv_name}")
                else:
                    print(f"  -> 无数据")

    print(f"\n打包完成：{zip_path}")
    print(f"包含 {len(csv_files)} 个 CSV 文件")

    # 发送邮件
    if SENDER_EMAIL and SENDER_PASSWORD:
        from email_sender import send_email
        send_email(
            sender=SENDER_EMAIL,
            password=SENDER_PASSWORD,
            recipient=RECIPIENT_EMAIL,
            date_str=date_str,
            zip_path=zip_path,
            csv_files=csv_files,
        )
    else:
        print("[WARN] 未配置邮件发送环境变量，跳过发邮件")

    return zip_path


if __name__ == "__main__":
    run()
