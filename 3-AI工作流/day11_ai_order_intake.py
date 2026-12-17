import json
import os
from pathlib import Path
import requests
from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field, ValidationError

# 加载根目录 .env 配置
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

client = OpenAI(
    api_key=os.getenv("LLM_API_KEY"),
    base_url=os.getenv("LLM_BASE_URL")
)
MODEL_NAME = os.getenv("LLM_MODEL")

# 指向Day10写的 本地 FastAPI 接口地址
ORDER_API_URL = "http://127.0.0.1:8000/orders"


# 1. 定义质检模型：专门用来校验大模型提取出来的 JSON 是否合格
class ExtractedOrder(BaseModel):
    order_id: str = Field(..., min_length=3)
    category: str = Field(..., min_length=1)
    amount_usd: float = Field(..., gt=0)
    note: str | None = ""


def parse_message_with_ai(raw_text: str) -> dict | None:
    """
    环节 1：调用大模型提取 JSON，并加上异常保护（防止网络超时或 JSON 解析失败导致整批崩溃）
    """
    system_prompt = """
    你是跨境电商订单提取助手。请严格按 JSON 格式返回以下字段：
    - order_id: 字符串，订单号（若未提及填 null）
    - category: 字符串，必须归类为 ["男装", "女装", "鞋靴", "其他"] 之一
    - amount_usd: 浮点数，美元金额（若未提及填 null）
    - note: 字符串，备注信息（没有则填 ""）
    """

    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": raw_text}
            ],
            timeout=20
        )

        raw_json_str = response.choices[0].message.content
        return json.loads(raw_json_str)
    except Exception as e:
        print(f"【调用失败】，原因为：{e}")
        return None


def push_to_order_api(order: ExtractedOrder) -> bool:
    """
    环节 2：把质检通过的订单 POST 给 Day 10 的 FastAPI 接口入库
    """
    # 组装 FastAPI /orders 接口需要的 3 个字段
    payload = {
        "order_id": order.order_id,
        "category": order.category,
        "amount_usd": order.amount_usd
    }

    try:
        res = requests.post(ORDER_API_URL, json=payload, timeout=15)
        res.raise_for_status()
        print(f"【POST成功】，折算后人民币{res.json()["order"]["amount_cny"]}")
        return True
    except Exception as e:
        print(f"【POST失败】，原因为：{e}")
        return False


def run_ai_intake_pipeline():
    # 模拟从微信/企微群抓取的 3 条真实风格消息（2 条正常，1 条故意缺金额）
    incoming_messages = [
        "【急单】ORD010，客户要一件男士羊绒大衣，报价 240 美元，发联邦快递。",
        "帮我录一下单子，ORD011，女士真丝连衣裙一条，88.5美金，地址走默认仓。",
        "老王说 ORD012 那批货还没谈好价格，先占个位，品类算鞋靴吧，金额待定。"
    ]

    success_count = 0
    manual_review_list = []  # 存放 AI 提取失败或质检不通过、需要人工介入的消息

    for idx, msg in enumerate(incoming_messages, start=1):
        print(f"\n========== 正在处理第 {idx} 条消息 ==========")
        print("原文：", msg)

        # 第一步：AI 提取
        ai_data = parse_message_with_ai(msg)
        if ai_data is None:
            manual_review_list.append({"msg": msg, "reason": "AI 接口调用或 JSON 解析失败"})
            continue

        print("AI 原始提取：", ai_data)

        # 第二步：Pydantic 质检（核心防线：把缺金额的 ORD012 拦在这里！）

        try:
            valid_order = ExtractedOrder(**ai_data)
        except ValidationError as e:
            print(f"质检拦截，转人工复核，原因：{e.errors()[0]['msg']}")
            manual_review_list.append({"msg": msg, "reason": "字段校验未通过"})
            continue

        pushed = push_to_order_api(valid_order)
        if pushed:
            success_count += 1
        else:
            manual_review_list.append({"msg": msg, "reason": "API 推送失败"})

    print("\n================ 本批次处理汇总 ================")
    print(f"自动入库成功：{success_count} 条 | 拦截转人工：{len(manual_review_list)} 条")
    for item in manual_review_list:
        print("  -> 待人工核查：", item)


if __name__ == "__main__":
    run_ai_intake_pipeline()
