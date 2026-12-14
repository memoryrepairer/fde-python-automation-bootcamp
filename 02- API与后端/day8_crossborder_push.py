import pandas as pd
import requests


def fetch_usd_to_cny_rate(fallback_rate=7.20):
    url = "https://open.er-api.com/v6/latest/USD"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()
        rates = data.get("rates", {})
        cny_rate = rates.get("CNY")
        if cny_rate is not None:
           return float(cny_rate), "实时接口"
        print(f"接口未返回 CNY 汇率，使用兜底默认汇率 {fallback_rate}")
        return float(fallback_rate), "兜底默认汇率"
    except requests.exceptions.RequestException as e:
        print(f"获取汇率失败，原因为{e}，使用兜底默认汇率{fallback_rate}")
        return float(fallback_rate), "兜底默认汇率"


def process_crossborder_orders(usd_rate):
    raw_data = {
        "order_id": ["ORD001", "ORD002", "ORD003", "ORD004", "ORD005"],
        "category": ["男装", "女装", "女装", "鞋靴", "男装"],
        "amount_usd": [20.1, 35.0, 0, 95.2, 13.14]
    }
    df = pd.DataFrame(raw_data)
    error_df = df[(df["amount_usd"] <= 0) | (df["amount_usd"].isna())]
    valid_df = df[(df["amount_usd"] > 0)].copy()

    valid_df["amount_cny"] = (valid_df["amount_usd"] * usd_rate).round(4)

    df_count = len(df)
    valid_count = len(valid_df)
    error_count = len(error_df)
    print(f"原始单数{df_count}条，有效单数{valid_count}条，异常单数{error_count}条")
    brief_report = {
        "valid_count": int(valid_count),
        "error_count": int(error_count),
        "total_usd": round(float(valid_df["amount_usd"].sum()), 4),
        "total_cny": round(float(valid_df["amount_cny"].sum()), 4),
        "used_rate": round(float(usd_rate), 4)
    }
    return brief_report


def push_report(report_data, rate_source):
    webhook_url = "https://httpbin.org/post"

    payload = {
        "msg_type": "text",
        "content": {
            "title": "跨境订单经营简报",
            "rate_source": rate_source,
            "report_data": report_data
        }
    }
    headers = {
        "Content-Type": "application/json",
        "X-Client-Source": "FDE-Python-Bot"
    }

    try:
        res = requests.post(webhook_url, json=payload, headers=headers, timeout=10)
        res.raise_for_status()

        print("\n--- POST 推送成功 ---")
        print("状态码：", res.status_code)
        print("服务器回显数据：", res.json().get("json"))
    except requests.exceptions.RequestException as e:
        print(f"【推送失败】原因：{e}")


def run_pipeline():
    rate, source = fetch_usd_to_cny_rate()
    print(f"本次采用汇率：{rate}（来源：{source}）")

    report = process_crossborder_orders(rate)
    push_report(report, source)


if __name__ == "__main__":
    run_pipeline()
