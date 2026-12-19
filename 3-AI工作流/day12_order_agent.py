import json
import os
from pathlib import Path
import requests
from dotenv import load_dotenv
from openai import OpenAI

# 加载根目录 .env 配置
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

client = OpenAI(
    api_key=os.getenv("LLM_API_KEY"),
    base_url=os.getenv("LLM_BASE_URL")
)
MODEL_NAME = os.getenv("LLM_MODEL")

# Day 10 FastAPI 基础地址（注意不要带多余符号）
API_BASE_URL = "http://127.0.0.1:8000"


# ======================== 一、定义 3 个对接 FastAPI 的本地工具 ========================

def get_category_summary() -> dict:
    """工具 1：查询各品类订单数与金额汇总"""
    try:
        res = requests.get(f"{API_BASE_URL}/orders/summary", timeout=10)
        res.raise_for_status()
        return res.json()
    except requests.exceptions.RequestException as e:
        return {"error": f"查询汇总失败：{e}"}


def query_orders(category: str | None = None, min_cny: float = 0.0) -> dict:
    """工具 2：按品类和最低人民币金额筛选订单明细"""
    params = {"min_cny": min_cny}
    if category:
        params["category"] = category

    try:
        res = requests.get(f"{API_BASE_URL}/orders", params=params, timeout=10)
        res.raise_for_status()
        return res.json()
    except requests.exceptions.RequestException as e:
        return {"error": f"查询明细失败：{e}"}


def create_order(order_id: str, category: str, amount_usd: float) -> dict:
    """工具 3：录入或更新一笔新订单（自动按实时汇率折算入库）"""
    payload = {
        "order_id": order_id,
        "category": category,
        "amount_usd": amount_usd
    }

    try:
        res = requests.post(f"{API_BASE_URL}/orders", json=payload, timeout=15)
        res.raise_for_status()
        return res.json()
    except requests.exceptions.RequestException as e:
        return {"error": f"录入订单失败:{e}"}


# 工具路由字典：把“字符串工具名”映射到真正的 Python 函数，比写一堆 if/elif 优雅得多
TOOL_MAP = {
    "get_category_summary": get_category_summary,
    "query_orders": query_orders,
    "create_order": create_order
}

# ======================== 二、给大模型看的 3 份工具说明书 ========================

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "get_category_summary",
            "description": "获取各商品品类的经营汇总数据（包含每个品类的订单总数、美元总额、人民币总额）。当用户问总体业绩、各品类对比、哪个品类卖得最好时调用。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "query_orders",
            "description": "按条件查询具体的跨境订单明细列表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": ["男装", "女装", "鞋靴", "其他"],
                        "description": "商品品类筛选，每次调用只能传单个品类；若需查询多个品类，请分多次调用本工具；若查全部品类则不要传此参数"
                    },
                    "min_cny": {
                        "type": "number",
                        "description": "最低人民币金额阈值，例如查 500 元以上订单传 500，默认 0"
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_order",
            "description": "向订单数据库新增或更新一笔美元订单，系统会自动按实时汇率折算人民币并落库。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "订单编号，至少 3 位字符，例如 ORD015"
                    },
                    "category": {
                        "type": "string",
                        "enum": ["男装", "女装", "鞋靴", "其他"],
                        "description": "商品品类筛选，每次调用只能传单个品类；若需查询多个品类，请分多次调用本工具；若查全部品类则不要传此参数"
                    },
                    "amount_usd": {
                        "type": "number",
                        "description": "美元金额，必须大于 0"
                    }
                },
                "required": ["order_id", "category", "amount_usd"]
            }
        }
    }
]


# ======================== 三、Agent 核心推理循环（支持多步工具调用） ========================

def run_agent_turn(user_input: str, messages: list, max_steps: int = 5) -> str:
    """处理用户的一轮提问，自动完成 0 次或多次工具调用，直到得出最终回答"""
    messages.append({"role": "user", "content": user_input})

    for step in range(1, max_steps + 1):
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            tools=TOOLS_SCHEMA,
            tool_choice="auto",
            temperature=0,
            timeout=25
        )
        ai_msg = response.choices[0].message

        # 如果不需要调工具，说明大脑已经得出最终答案，存入历史并返回
        if not ai_msg.tool_calls:
            messages.append({"role": "assistant", "content": ai_msg.content})
            return ai_msg.content

        # 大脑决定调用工具：先把指令存入历史
        messages.append(ai_msg)

        for tool_call in ai_msg.tool_calls:
            func_name = tool_call.function.name
            try:
                func_args = json.loads(tool_call.function.arguments or "{}")
                print(f" [Agent 第{step}步调工具]{func_name}({func_args})")

                func = TOOL_MAP.get(func_name)
                if func:
                    result = func(**func_args)
                else:
                    result = {"error": f"未知工具：{func_name}"}
            except Exception as e:
                result = {"error": f"工具执行异常：{e}"}

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result, ensure_ascii=False)
            })

    return "抱歉，本次任务调用工具步骤超过上限，已安全中止。"


def start_chat():
    print("==================================================")
    print("跨境订单 AI 经营助手已启动！（输入 exit 或 quit 退出）")
    print("==================================================")

    # 初始化带系统设定的对话记忆列表
    messages = [
        {
            "role": "system",
            "content": (
                "你是跨境电商订单数仓的智能经营助手，回答简洁清晰、数据严谨。"
                "所有订单查询和录入必须通过工具完成，绝不编造数据库里没有的数据。"
                "如果用户要求录单但缺少订单号、品类或美元金额中的任意一项，先向用户追问补全，不要瞎猜参数。"
            )
        }
    ]

    while True:
        user_input = input("\n你：").strip()
        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit", "退出"):
            print("助手：再见，祝生意兴隆！")
            break

        reply = run_agent_turn(user_input, messages)
        print(f"\n助手：{reply}")


if __name__ == "__main__":
    start_chat()
