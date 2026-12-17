import json
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

api_key = os.getenv("LLM_API_KEY")
base_url = os.getenv("LLM_BASE_URL")
model_name = os.getenv("LLM_MODEL")

if not api_key:
    raise ValueError("未读取到 LLM_API_KEY，请检查项目根目录下的 .env 文件配置！")

client = OpenAI(api_key=api_key, base_url=base_url)


def extract_order_from_text(raw_text: str) -> dict:
    """调用大模型，从杂乱聊天文本中提取标准订单 JSON"""
    system_prompt = """
    你是一个严谨的跨境电商订单录入助手。
    请从用户的自然语言消息中提取订单信息，并严格以 JSON 格式返回，包含以下字段：
    - order_id: 字符串，订单号（若原文未提及则填 null）
    - category: 字符串，必须归类为 ["男装", "女装", "鞋靴", "其他"] 之一
    - amount_usd: 浮点数，美元金额（纯数字，若原文未提及或无法判断则填 null）
    - note: 字符串，简短备注原文中提到但未入表的其他信息（如加急、颜色、尺码等）
    """

    response = client.chat.completions.create(
        model=model_name,
        temperature=0,  # 设为0，确保提取结果不发散
        response_format={"type": "json_object"},  # 强制返回合法 JSON
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": raw_text}
        ]
    )

    # 拿到模型回复的文本内容，并反序列化为 Python 字典
    raw_json_str = response.choices[0].message.content
    return json.loads(raw_json_str)


if __name__ == "__main__":
    sample_msg = "老板你好，刚客户在群里下了个急单，单号ORD008，要两双真皮运动鞋，一共168.5美元，麻烦今天一定安排发出！"
    result = extract_order_from_text(sample_msg)

    print("原始消息：", sample_msg)
    print("AI 提取结果（类型）", type(result))
    print("AI 提取结果（内容）",json.dumps(result, ensure_ascii=False, indent=2))