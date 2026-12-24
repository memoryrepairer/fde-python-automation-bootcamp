import json
import os
from pathlib import Path
import requests
from dotenv import load_dotenv
from openai import OpenAI

# 直接复用上午写好的 SOP 切块与检索函数（体会 Python 模块化复用）
from day13_rag_basics import load_and_chunk_sop, retrieve_top_k

# 加载根目录 .env 配置
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

client = OpenAI(
    api_key=os.getenv("LLM_API_KEY"),
    base_url=os.getenv("LLM_BASE_URL")
)
MODEL_NAME = os.getenv("LLM_MODEL")
API_BASE_URL = "http://127.0.0.1:8000"

# 启动时一次性把 SOP 文档切片加载到内存，避免每次提问重复读硬盘
SOP_CHUNKS = load_and_chunk_sop()


# ======================== 一、4 个本地工具（3 个数据库接口 + 1 个 SOP 知识库） ========================

def get_category_summary() -> dict:
    """工具 1：查询各品类订单数与金额汇总"""
    try:
        res = requests.get(f"{API_BASE_URL}/orders/summary", timeout=10)
        res.raise_for_status()
        return res.json()
    except requests.exceptions.RequestException as e:
        return {"error": f"查询汇总失败：{e}"}


def query_orders(order_id: str | None = None,
                 category: str | None = None,
                 min_cny: float = 0.0
                 ) -> dict:
    """工具 2：按单号精确查询，或按品类和最低人民币金额筛选订单明细"""
    clean_order_id = order_id.strip().upper() if order_id else ""

    # 按单号查时强制不带品类和金额阈值，防止模型多传参数漏掉目标订单
    if clean_order_id:
        params = {"min_cny": 0.0}
    else:
        params = {"min_cny": min_cny}
        if category and category not in ("全部", "所有", "all"):
            params["category"] = category

    try:
        res = requests.get(f"{API_BASE_URL}/orders", params=params, timeout=10)
        res.raise_for_status()
        data = res.json()
    except requests.exceptions.RequestException as e:
        return {"error": f"查询明细失败：{e}"}

    # 如果传了 order_id，就在工具层直接过滤出目标订单（兼容 list 和常见 dict 包装）
    if clean_order_id:
        if isinstance(data, list):
            matched = [
                item for item in data
                if str(item.get("order_id", "")).upper() == clean_order_id
            ]
            return {"found": bool(matched), "count": len(matched), "orders": matched}

        if isinstance(data, dict):
            for key in ("orders", "items", "data"):
                if isinstance(data.get(key), list):
                    matched = [
                        item for item in data[key]
                        if str(item.get("order_id", "")).upper() == clean_order_id
                    ]
                    return {"found": bool(matched), "count": len(matched), key: matched}

    return data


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
        return {"error": f"录入订单失败：{e}"}


def search_company_sop(query: str, top_k: int = 2) -> dict:
    """工具 4：检索公司跨境物流、风控审批、清关及售后 SOP 规则文档"""
    hits = retrieve_top_k(query, SOP_CHUNKS, top_k=top_k)
    if not hits:
        return {"found": False,"message": "未在公司 SOP 文档中查到相关规定"}
    return {
        "found": True,
        "clauses": [{"source": h["title"], "content": h["content"]} for h in hits]
    }


TOOL_MAP = {
    "get_category_summary": get_category_summary,
    "query_orders": query_orders,
    "create_order": create_order,
    "search_company_sop": search_company_sop
}


# ======================== 二、工具说明书（4 份 Schema） ========================

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "get_category_summary",
            "description": "获取各商品品类的经营汇总数据（订单总数、美元总额、人民币总额）。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "query_orders",
            "description": "查询跨境订单明细。支持按单号精确查询（传 order_id），或按品类/最低人民币金额筛选。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "订单编号精确查询，例如 ORD010；按单号查询时只需传此参数，不要再传 category 或 min_cny"
                    },
                    "category": {
                        "type": "string",
                        "enum": ["男装", "女装", "鞋靴", "其他"],
                        "description": "商品品类筛选，每次调用只能传单个品类；查全部或按单号查询时不要传此参数"
                    },
                    "min_cny": {
                        "type": "number",
                        "description": "最低人民币金额阈值，默认 0"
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
            "description": "向订单数据库新增或更新一笔美元订单。严禁在用户未明确提供订单号、品类和美元金额三项完整信息时调用本工具，严禁自己猜测、估算或默认填 0 替代缺失金额。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "订单编号，至少 3 位字符，例如 ORD018"},
                    "category": {
                        "type": "string",
                        "enum": ["男装", "女装", "鞋靴", "其他"],
                        "description": "商品品类"
                    },
                    "amount_usd": {
                        "type": "number",
                        "description": "用户明确给出的美元金额，必须大于 0；若用户未提供金额，严禁调用本工具，不得填 0 或编造"
                    }
                },
                "required": ["order_id", "category", "amount_usd"]
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "search_company_sop",
            "description": "检索公司跨境物流渠道、包装、保价、风控审批、清关关税、售后退换货及其他公司规章制度。凡涉及业务规则或内部制度问题时必须调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "检索关键词或问题，例如“高价值订单 保价 主管审批”或“鞋靴 退换货 运费”"
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "返回最相关条款数量，默认 2（查复杂跨规则问题时可传 3）"
                    }
                },
                "required": ["query"]
            }
        }
    }
]



# ======================== 三、Agent 多步推理循环 ========================

def run_agent_turn(user_input: str, messages: list, max_steps: int = 6) -> str:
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

        if not ai_msg.tool_calls:
            messages.append({"role": "assistant", "content": ai_msg.content})
            return ai_msg.content

        messages.append(ai_msg)

        for tool_call in ai_msg.tool_calls:
            func_name = tool_call.function.name
            try:
                func_args = json.loads(tool_call.function.arguments or "{}")
                print(f"  [Agent 第 {step} 步调工具] {func_name}({func_args})")

                func = TOOL_MAP.get(func_name)
                if func:
                    result = func(**func_args)
                else:
                    result = {"error": f"未知工具：{func_name}"}
            except Exception as e:
                result = {"error": f"工具解析或执行异常：{e}"}

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result, ensure_ascii=False)
            })

    return "抱歉，本次任务调用工具步骤超过上限，已安全中止。"


def start_chat():
    print("============================================================")
    print(f"跨境订单 AI 经营助手（Agentic RAG 版）已启动！已挂载 {len(SOP_CHUNKS)} 条 SOP 规则")
    print("输入 exit 或 quit 退出")
    print("============================================================")

    messages = [
        {
            "role": "system",
            "content": (
                "你是跨境电商订单数仓与运营合规智能助手，回答条理清晰、数据与制度严谨。\n"
                "1. 所有订单查询、统计与录入必须通过数据库工具完成，严禁编造订单数据。\n"
                "2. 所有物流方式、包装、保价、风控审批、清关关税、售后退换货问题，必须调用 search_company_sop 查证后回答，并在结论中标明引用的 SOP 来源名称。\n"
                "3. 若 SOP 检索返回 found=False，请明确告知公司制度文档中未查到，严禁凭常识编造内部规定。\n"
                "4. 若用户录单缺少单号、品类或美元金额，先追问补全。"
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

        history_len = len(messages)  # 先给对话历史“拍个快照”，记下本轮开始前的长度
        try:
            reply = run_agent_turn(user_input, messages)
            print(f"\n助手：{reply}")
        except Exception as e:
            del messages[history_len:]  # 一旦出错，把本轮追加进去的所有脏数据全部回滚删掉
            print(f"\n助手：本轮请求异常（{e}），请稍后重试。")


if __name__ == "__main__":
    start_chat()
