"""
OKX K线数据下载器（昨天整天数据）
支持多币种 × 多周期，保存为 CSV，打包 ZIP 后发邮件

使用 OKX 公开 API（www.okx.com/api/v5/market/history-candles），
无需 API Key，对全球 IP 开放（GitHub Actions 可正常访问）。
每次只拉昨天一整天（UTC 00:00 ~ 23:59:59）的数据。

OKX K线字段：ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm
  ts        - 开盘时间（毫秒时间戳）
  o/h/l/c   - 开高低收价格
  vol       - 成交量（张数，对应 BTC 合约则是张）
  volCcy    - 成交量（币种单位，e.g. BTC）
  volCcyQuote - 成交额（USDT）
  confirm   - 是否已完成该K线（0=未完成 1=已完成）
"""

import os
import csv
import time
import zipfile
import requests
import tempfile
from datetime import datetime, timezone, timedelta

# ── 配置 ──────────────────────────────────────────────
# OKX 品种格式：BTC-USDT-SWAP（永续合约）
SYMBOLS_OKX = ["BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "XRP-USDT-SWAP"]
SYMBOLS_LABEL = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]   # 用于文件命名

# OKX interval 格式：1m 3m 5m 15m 30m 1H 2H 4H 6H 12H 1D 1W 1M 3M
INTERVALS_OKX   = ["15m", "1H", "4H", "1D"]
INTERVALS_LABEL = ["15m", "1h", "4h", "1d"]    # 用于文件命名

MAX_LIMIT = 100             # OKX 单次最多 100 根（history-candles 接口）
BASE_URL = "https://www.okx.com/api/v5/market/history-candles"

# 邮件配置（从环境变量读取）
SENDER_EMAIL    = os.environ.get("SENDER_EMAIL", "")
SENDER_PASSWORD = os.environ.get("SENDER_PASSWORD", "")
RECIPIENT_EMAIL = os.environ.get("RECIPIENT_EMAIL", "killerwpc@qq.com")

COLUMNS = ["ts", "open", "high", "low", "close",
           "vol", "volCcy", "volCcyQuote", "confirm"]


# ── K线下载 ───────────────────────────────────────────
def fetch_klines_okx(inst_id: str, bar: str, after_ms: int, before_ms: int) -> list:
    """
    拉取 OKX 历史 K 线，分页拉全指定时间范围。
    OKX history-candles 接口：
      - after:  返回该时间戳之前的数据（不含该时间戳），即向前翻页的游标
      - before: 返回该时间戳之后的数据（不含该时间戳）
      - limit:  每次最多100条，按时间倒序返回
    策略：从 before_ms 开始向前取，直到所有数据都在 after_ms 之后
    """
    all_klines = []
    # OKX 用 after 做翻页游标（下一页从 after 时间之前继续取）
    cursor = before_ms + 1   # 从结束时间开始，向前取

    while True:
        params = {
            "instId": inst_id,
            "bar": bar,
            "after": str(cursor),
            "before": str(after_ms),  # 只取 after_ms 之后的
            "limit": str(MAX_LIMIT),
        }
        try:
            resp = requests.get(BASE_URL, params=params, timeout=20)
            resp.raise_for_status()
            body = resp.json()
        except Exception as e:
            print(f"  [ERROR] {inst_id} {bar} 请求失败: {e}")
            break

        if body.get("code") != "0":
            print(f"  [ERROR] {inst_id} {bar} API 错误: {body.get('msg')}")
            break

        data = body.get("data", [])
        if not data:
            break

        all_klines.extend(data)

        # OKX 返回的是倒序（最新在前），最后一条是最早的
        oldest_ts = int(data[-1][0])
        if oldest_ts <= after_ms or len(data) < MAX_LIMIT:
            break
        cursor = oldest_ts   # 继续向前取
        time.sleep(0.2)

    # 过滤掉超出范围的数据，并按时间正序排列
    all_klines = [k for k in all_klines if after_ms <= int(k[0]) <= before_ms]
    all_klines.sort(key=lambda k: int(k[0]))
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

    # 只拉昨天整天（UTC 00:00:00 ~ 23:59:59.999）
    yesterday = (now_utc - timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start_ms = int(yesterday.timestamp() * 1000)
    end_ms   = int((yesterday + timedelta(days=1) - timedelta(milliseconds=1)).timestamp() * 1000)
    date_str = yesterday.strftime("%Y%m%d")

    print(f"下载日期：{yesterday.strftime('%Y-%m-%d')} UTC（昨天整天）")
    print(f"  start_ms={start_ms}  end_ms={end_ms}")

    tmpdir = tempfile.mkdtemp()
    zip_path = os.path.join(tmpdir, f"crypto_klines_{date_str}.zip")

    csv_files = []
    total = len(SYMBOLS_OKX) * len(INTERVALS_OKX)
    done = 0

    print(f"开始下载，共 {total} 个任务（数据源：OKX）...")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for sym_okx, sym_label in zip(SYMBOLS_OKX, SYMBOLS_LABEL):
            for iv_okx, iv_label in zip(INTERVALS_OKX, INTERVALS_LABEL):
                done += 1
                print(f"[{done}/{total}] {sym_label} {iv_label} ...")
                klines = fetch_klines_okx(sym_okx, iv_okx, start_ms, end_ms)
                if klines:
                    csv_name = f"{sym_label}_{iv_label}_{date_str}.csv"
                    csv_path_file = os.path.join(tmpdir, csv_name)
                    save_csv(klines, csv_path_file)
                    zf.write(csv_path_file, csv_name)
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
