import json
import os
from pathlib import Path
import requests
from dotenv import load_dotenv
from openai import OpenAI

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

client = OpenAI(
    api_key=os.getenv("LLM_API_KEY"),
    base_url=os.getenv("LLM_BASE_URL")
)
MODEL_NAME = os.getenv("LLM_MODEL")

# 本地工具函数
def get_usd_to_cny_rate() -> dict:
    """获取当前美元兑人民币实时汇率"""
    url = "https://open.er-api.com/v6/latest/USD"
    try:
        res = requests.get(url,timeout=10)
        res.raise_for_status()
        rate = res.json().get("rates",{}).get("CNY")
        if rate is not None:
            return {"rate": round(float(rate), 4)}
        return {"rate": 7.20,"source":"默认兜底汇率"}
    except requests.exceptions.RequestException as e:
        return {"rate": 7.20,"source":f"接口异常降级({e})"}

tools = [
    {
        "type": "function",
        "function":{
            "name": "get_usd_to_cny_rate",
            "description": "获取当前最新的美元(USD)兑人民币(CNY)时汇率。当用户询问汇率或需要把美元金额换算成人民币时调用。",
            "parameters": {
                 "type": "object",
                 "properties": {},
                 "required": [""]
            }

        }
    }
]

def ask_ai_with_tools(user_question:str):
    print(f"\n==================== 用户提问 ====================\n{user_question}")
    messages = [
        {"role": "system","content": "是一个严谨的跨境电商财务助理，涉及实时汇率时必须调用工具查询，不要凭空编造数字。"},
        {"role": "user","content": user_question}
    ]

# 把问题 + 工具说明一起发给大模型
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        tools=tools,
        tool_choice="auto",
        temperature=0,
        timeout=20
    )

    ai_msg = response.choices[0].message

# 判断大模型是否决定调用工具
    if not ai_msg.tool_calls:
        print("\n[大脑判断]无需调用工具，直接回复：")
        print(ai_msg.content)
        return
# 将大模型发出的“工具调用指令”记入对话历史
    messages.append(ai_msg)

# Python 本地执行工具，并把结果打包汇报给大模型
    for tool_call in ai_msg.tool_calls:
        func_name = tool_call.function.name
        func_args = json.loads(tool_call.function.arguments or "{}")
        print(f"\n[大脑下令] 请求调用工具：{func_name},参数：{func_args}")

        if func_name == "get_usd_to_cny_rate":
            tool_result = get_usd_to_cny_rate()
        else:
            tool_result = {"error": f"未知工具：{func_name}"}

        print(f"[双手执行] 拿到真实结果:{tool_result}")

# 用 role="tool" 且带上对应的 tool_call_id 把结果喂回对话历史
    messages.append({
        "role": "tool",
        "tool_call_id": tool_call.id,
        "content": json.dumps(tool_result,ensure_ascii=False)
    })

    final_response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        temperature=0,
        timeout=20
    )

    print("\n[最终回复]：")
    print(final_response.choices[0].message.content)

if __name__ == "__main__":
    # test1 : 闲聊（观察 AI 如何聪明地“不调用工具”）
    ask_ai_with_tools("你好，简单介绍一下你能帮我做什么？")

    # test2 : 业务计算（观察 AI 如何自动调用工具查实时汇率并计算出人民币）
    ask_ai_with_tools("今天美元兑人民币汇率是多少？顺便帮我算一下 250 美元大概合多少人民币？")