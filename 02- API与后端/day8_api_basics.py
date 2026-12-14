import requests

url = "https://open.er-api.com/v6/latest/USD"
try:
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    data = response.json()
    update_time = data.get("time_last_update_utc","未知时间")
    rates = data.get("rates",{})
    cny_rates = rates.get("CNY")
    eur_rates = rates.get("EUR")

    print(f"状态码:{response.status_code}")
    print(f"汇率更新时间:{update_time}")
    print(f"1美元 = {cny_rates} 人民币 | {eur_rates}欧元")

except requests.exceptions.Timeout:
    print("网络超时超过10秒未响应，请检查网络")
except requests.exceptions.RequestException as e:
    print(f"接口请求失败原因：{e}")

webhook_url = "https://httpbin.org/post"

payload = {
    "msg_type": "text",
    "content": {
        "title":"电商经营日报通知",
        "total_gmv":2677.0,
        "top_category":"鞋靴"
    }
}

headers = {
    "Content-Type": "application/json",
    "X-Client-Source":"FDE-Python-Bot"
}

try:
    res = requests.post(webhook_url, json=payload, headers=headers,timeout=10)
    res.raise_for_status()
    print("\n--- POST推送成功 ---")
    print("状态码：",res.status_code)
    print("服务器回显数据：",res.json().get("json"))
except requests.exceptions.RequestException as e:
    print(f"推送失败原因：{e}")