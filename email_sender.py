"""
邮件发送模块（QQ 邮箱兼容版）
注意：QQ 邮箱要求 From 头必须是纯邮箱地址，不能带显示名
"""

import smtplib
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime


def send_email(sender: str, password: str, recipient: str,
               date_str: str, zip_path: str, csv_files: list):
    """发送带 ZIP 附件的邮件"""

    # 生成邮件主体 HTML
    file_list_html = "".join(f"<li>{f}</li>" for f in csv_files)
    symbols_set = sorted(set(f.split("_")[0] for f in csv_files))
    intervals_set = sorted(set(f.split("_")[1] for f in csv_files))

    html_body = f"""
    <html><body style="font-family:Arial,sans-serif;color:#333;max-width:600px;margin:0 auto">
    <div style="background:#1a1a2e;padding:20px;border-radius:8px 8px 0 0">
      <h1 style="color:#e94560;margin:0;font-size:22px">📊 币安K线数据报告</h1>
      <p style="color:#a0a0b0;margin:5px 0 0">Daily Crypto Kline Data · {date_str[:4]}-{date_str[4:6]}-{date_str[6:]}</p>
    </div>
    <div style="background:#f8f9fa;padding:20px;border:1px solid #e0e0e0;border-radius:0 0 8px 8px">
      <h2 style="color:#1a1a2e;font-size:16px">📦 本次下载概况</h2>
      <table style="width:100%;border-collapse:collapse;margin:10px 0">
        <tr><td style="padding:8px;background:#fff;border:1px solid #ddd;font-weight:bold">币种</td>
            <td style="padding:8px;background:#fff;border:1px solid #ddd">{" / ".join(symbols_set)}</td></tr>
        <tr><td style="padding:8px;background:#fff;border:1px solid #ddd;font-weight:bold">周期</td>
            <td style="padding:8px;background:#fff;border:1px solid #ddd">{" / ".join(intervals_set)}</td></tr>
        <tr><td style="padding:8px;background:#fff;border:1px solid #ddd;font-weight:bold">文件数量</td>
            <td style="padding:8px;background:#fff;border:1px solid #ddd">{len(csv_files)} 个 CSV</td></tr>
      </table>
      <h3 style="color:#1a1a2e;font-size:14px">📋 文件列表</h3>
      <ul style="background:#fff;border:1px solid #ddd;padding:12px 12px 12px 28px;border-radius:4px">
        {file_list_html}
      </ul>
      <p style="color:#888;font-size:12px;margin-top:16px">数据来源：Binance USDT 永续合约 · fapi.binance.com<br>
      ZIP 附件包含所有 CSV 文件，可直接用 Excel / Python pandas 打开</p>
    </div>
    </body></html>
    """

    subject = f"📊 币安K线数据 {date_str[:4]}-{date_str[4:6]}-{date_str[6:]} | {len(csv_files)}个文件"

    msg = MIMEMultipart("mixed")
    # QQ 邮箱：From 必须使用纯邮箱地址
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject

    # HTML 正文
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    # ZIP 附件
    zip_filename = os.path.basename(zip_path)
    with open(zip_path, "rb") as f:
        part = MIMEBase("application", "zip")
        part.set_payload(f.read())
    encoders.encode_base64(part)
    part.add_header("Content-Disposition", f'attachment; filename="{zip_filename}"')
    msg.attach(part)

    # 发送（QQ 邮箱 SMTP SSL）
    print(f"正在发送邮件到 {recipient} ...")
    with smtplib.SMTP_SSL("smtp.qq.com", 465, timeout=30) as smtp:
        smtp.login(sender, password)
        smtp.sendmail(sender, [recipient], msg.as_string())

    print(f"✅ 邮件发送成功！主题：{subject}")
