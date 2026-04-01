"""
OKX K线数据下载器（增量累积模式）
支持多币种 × 多周期，保存为 CSV，打包 ZIP 后发邮件

使用 OKX 公开 API（www.okx.com/api/v5/market/history-candles），
无需 API Key，对全球 IP 开放（GitHub Actions 可正常访问）。

增量累积逻辑：
- 每次运行时拉取最新数据（当前时间往前推一定数量的K线）
- 与现有 CSV 合并去重，确保持续累积
- 15分钟周期：96根（覆盖完整1天）
- 时间偏移：当前时间 + 5小时作为截止时间
"""

import os
import csv
import time
import zipfile
import requests
import tempfile
from datetime import datetime, timezone, timedelta
from collections import OrderedDict

# ── 配置 ──────────────────────────────────────────────
# OKX 品种格式：BTC-USDT-SWAP（永续合约）
SYMBOLS_OKX = ["BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "XRP-USDT-SWAP"]
SYMBOLS_LABEL = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]   # 用于文件命名

# OKX interval 格式：1m 3m 5m 15m 30m 1H 2H 4H 6H 12H 1D 1W 1M 3M
INTERVALS_OKX   = ["15m", "1H", "4H", "1D"]
INTERVALS_LABEL = ["15m", "1h", "4h", "1d"]    # 用于文件命名

# 各周期需要拉取的K线条数（确保覆盖完整）
# 15m: 96根 = 24小时 = 1天
# 1h: 24根 = 24小时
# 4h: 6根 = 24小时
# 1d: 365 * 2 = 730根 ≈ 2年（这里只拉最近2年）
KLINE_COUNTS = {
    "15m": 96,    # 96根 = 24小时
    "1H": 24,     # 24根 = 24小时
    "4H": 6,      # 6根 = 24小时
    "1D": 730,    # 2年
}

MAX_LIMIT = 100             # OKX 单次最多 100 根（history-candles 接口）
BASE_URL = "https://www.okx.com/api/v5/market/history-candles"

# 数据目录（持久化存储累积数据）
DATA_DIR = os.environ.get("DATA_DIR", "/tmp/crypto_data")

# 邮件配置（从环境变量读取）
SENDER_EMAIL    = os.environ.get("SENDER_EMAIL", "")
SENDER_PASSWORD = os.environ.get("SENDER_PASSWORD", "")
RECIPIENT_EMAIL = os.environ.get("RECIPIENT_EMAIL", "killerwpc@qq.com")

COLUMNS = ["ts", "open", "high", "low", "close",
           "vol", "volCcy", "volCcyQuote", "confirm"]


# ── K线下载 ───────────────────────────────────────────
def fetch_klines_okx(inst_id: str, bar: str, limit: int) -> list:
    """
    拉取 OKX 最新 K 线（从当前时间往前取 limit 根）。
    OKX history-candles 接口返回倒序（最新在前）。
    """
    all_klines = []
    
    while len(all_klines) < limit:
        fetch_count = min(MAX_LIMIT, limit - len(all_klines))
        # 第一次：after 参数为空，取最新的
        # 后续：用最后一条的时间戳作为 after，继续向前取
        if not all_klines:
            after_param = None
        else:
            # 用最旧的那条作为游标（继续往前取）
            after_param = str(int(all_klines[-1][0]) - 1)
        
        params = {
            "instId": inst_id,
            "bar": bar,
            "limit": str(fetch_count),
        }
        if after_param:
            params["after"] = after_param
            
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
        
        if len(data) < MAX_LIMIT:
            break
        time.sleep(0.2)
    
    # 按时间正序排列
    all_klines.sort(key=lambda k: int(k[0]))
    return all_klines


def load_existing_csv(filepath: str) -> dict:
    """读取现有 CSV，返回 {ts: [row]} 字典用于去重"""
    existing = OrderedDict()
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                existing[row["ts"]] = row
    return existing


def save_csv(klines: list, filepath: str):
    """将 K 线数据保存为 CSV"""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for k in klines:
            writer.writerow(k)


def merge_klines(existing: dict, new_klines: list) -> list:
    """合并新旧数据，去重并按时间正序排列"""
    for k in new_klines:
        ts = k[0]  # ts 是第一列
        if ts not in existing:
            existing[ts] = k
    
    # 按时间正序
    sorted_klines = list(existing.values())
    sorted_klines.sort(key=lambda k: int(k[0]))
    return sorted_klines


# ── 主流程 ────────────────────────────────────────────
def run():
    # 时间偏移：当前时间 + 5小时
    now_utc = datetime.now(timezone.utc) + timedelta(hours=5)
    now_ms = int(now_utc.timestamp() * 1000)
    date_str = now_utc.strftime("%Y%m%d")
    
    print(f"运行时间：{now_utc.strftime('%Y-%m-%d %H:%M')} UTC+5")
    print(f"截止时间戳：{now_ms}")
    
    # 创建数据目录
    os.makedirs(DATA_DIR, exist_ok=True)
    
    # 创建临时目录用于打包
    tmpdir = tempfile.mkdtemp()
    zip_path = os.path.join(tmpdir, f"crypto_klines_{date_str}.zip")
    
    csv_files = []
    total = len(SYMBOLS_OKX) * len(INTERVALS_OKX)
    done = 0
    
    print(f"开始增量下载，共 {total} 个任务（数据源：OKX）...")
    
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for sym_okx, sym_label in zip(SYMBOLS_OKX, SYMBOLS_LABEL):
            for iv_okx, iv_label in zip(INTERVALS_OKX, INTERVALS_LABEL):
                done += 1
                
                # 永久数据文件路径
                csv_name = f"{sym_label}_{iv_label}.csv"
                csv_path_file = os.path.join(DATA_DIR, csv_name)
                
                # 需要拉取的K线数量
                kline_count = KLINE_COUNTS.get(iv_okx, 100)
                
                print(f"[{done}/{total}] {sym_label} {iv_label} (拉取最新{kline_count}根) ...")
                
                # 拉取最新数据
                new_klines = fetch_klines_okx(sym_okx, iv_okx, kline_count)
                
                if new_klines:
                    # 读取现有数据
                    existing = load_existing_csv(csv_path_file)
                    
                    # 合并去重
                    merged = merge_klines(existing, new_klines)
                    
                    # 保存
                    save_csv(merged, csv_path_file)
                    
                    # 加入 ZIP
                    zf.write(csv_path_file, csv_name)
                    csv_files.append(csv_name)
                    print(f"  -> 现有 {len(existing)} + 新增 {len(new_klines)} = 合并 {len(merged)} 根")
                else:
                    # 无新数据时，也尝试打包现有文件
                    if os.path.exists(csv_path_file):
                        existing = load_existing_csv(csv_path_file)
                        zf.write(csv_path_file, csv_name)
                        csv_files.append(csv_name)
                        print(f"  -> 无新数据，使用现有 {len(existing)} 根")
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
