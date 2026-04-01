# 币安K线自动下载 · Binance Kline Auto Downloader

每天自动从币安 USDT 永续合约 API 下载 BTC / ETH / SOL / XRP 的多周期 K 线数据，打包为 ZIP 发送到邮箱。

## 支持的币种 & 周期

| 币种 | 周期 |
|------|------|
| BTCUSDT | 15m / 1h / 4h / 1d |
| ETHUSDT | 15m / 1h / 4h / 1d |
| SOLUSDT | 15m / 1h / 4h / 1d |
| XRPUSDT | 15m / 1h / 4h / 1d |

每次下载最近 **30 天**数据，共 **16 个 CSV 文件**打包为 ZIP。

## 运行方式

### 本地测试

```bash
pip install -r requirements.txt
export SENDER_EMAIL=your@qq.com
export SENDER_PASSWORD=your_auth_code
export RECIPIENT_EMAIL=killerwpc@qq.com
python run.py
```

### GitHub Actions（自动定时）

每天 **UTC 01:00（北京时间 09:00）** 自动运行。

配置 Secrets：
- `SENDER_EMAIL` - 发件人 QQ 邮箱
- `SENDER_PASSWORD` - QQ 邮箱授权码
- `RECIPIENT_EMAIL` - 收件人邮箱（可选，默认 killerwpc@qq.com）

## 注意事项

- 数据来源：`fapi.binance.com`（USDT 永续合约）
- QQ 邮箱授权码需在 QQ 邮箱设置 → SMTP 中开启
- Vercel 部署的 `/api/health` 端点仅供保活用，实际下载由 GitHub Actions 执行
