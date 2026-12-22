import json
import time
from typing import Any

# 直接复用 Day 13 已验证通过的客户端、工具映射与说明书
from day13_rag_order_agent import (
    MODEL_NAME,
    SOP_CHUNKS,
    TOOL_MAP,
    TOOLS_SCHEMA,
    client,
)

SYSTEM_PROMPT = (
    "你是跨境电商订单数仓与运营合规智能助手，回答条理清晰、数据与制度严谨。\n"
    "1. 所有订单查询、统计与录入必须通过数据库工具完成，严禁编造订单数据。\n"
    "2. 所有物流方式、包装、保价、风控审批、清关关税、售后退换货问题，必须调用 search_company_sop 查证后回答，并在结论中标明引用的 SOP 来源名称。\n"
    "3. 若 SOP 检索返回 found=False，请明确告知公司制度文档中未查到，严禁凭常识编造内部规定。\n"
    "4. 若用户录单缺少单号、品类或美元金额，先追问补全。\n"
    "5. 涉及金额档位判断时，先明确比对订单美元金额与各规则阈值（150美元，200美元）的大小关系，再给出物流与保价结论，并在末尾标注【来源：章节名】。"
)


class OrderAgentEngine:
    """支持多会话隔离、工具轨迹追踪与异常回滚的 Agent 核心引擎"""

    def __init__(self, max_steps: int = 6):
        self.max_steps = max_steps
        # 内存会话仓库：{session_id: [messages...]}
        self.sessions: dict[str, list[Any]] = {}

    def _get_or_create_history(self, session_id: str) -> list[Any]:
        if session_id not in self.sessions:
            self.sessions[session_id] = [{"role": "system", "content": SYSTEM_PROMPT}]
        return self.sessions[session_id]

    def reset_session(self, session_id: str) -> bool:
        """清空指定会话的对话记忆"""
        if session_id in self.sessions:
            del self.sessions[session_id]
            return True
        return False

    def chat(self, session_id: str, user_input: str) -> dict:
        """
        处理指定会话的一轮对话，返回结构化结果：
        {
            "session_id": str,
            "reply": str,
            "traces": list[dict],     # 工具调用轨迹
            "total_tokens": int,      # 本轮累计消耗 Token
            "elapsed_ms": int,        # 本轮总耗时（毫秒）
            "order_mutated": bool     # 本轮是否修改了订单库（用于通知前端刷新看板）
        }
        """
        messages = self._get_or_create_history(session_id)
        history_snapshot = len(messages)  # 记录回滚存档点

        start_ts = time.perf_counter()
        traces: list[dict] = []
        total_tokens = 0
        order_mutated = False

        try:
            messages.append({"role": "user", "content": user_input})

            for step in range(1, self.max_steps + 1):
                response = client.chat.completions.create(
                    model=MODEL_NAME,
                    messages=messages,
                    tools=TOOLS_SCHEMA,
                    tool_choice="auto",
                    temperature=0,
                    timeout=25,
                )

                # 累加本轮多步调用的总 Token 消耗
                if response.usage and response.usage.total_tokens:
                    total_tokens += response.usage.total_tokens

                ai_msg = response.choices[0].message

                # 没有工具调用，说明已得出最终答复
                if not ai_msg.tool_calls:
                    final_reply = ai_msg.content or ""
                    messages.append({"role": "assistant", "content": final_reply})
                    return {
                        "session_id": session_id,
                        "reply": final_reply,
                        "traces": traces,
                        "total_tokens": total_tokens,
                        "elapsed_ms": int((time.perf_counter() - start_ts) * 1000),
                        "order_mutated": order_mutated,
                    }

                messages.append(ai_msg)

                for tool_call in ai_msg.tool_calls:
                    func_name = tool_call.function.name
                    tool_start = time.perf_counter()
                    func_args = {}
                    status = "ok"

                    try:
                        func_args = json.loads(tool_call.function.arguments or "{}")
                        func = TOOL_MAP.get(func_name)
                        if func:
                            result = func(**func_args)
                            if isinstance(result, dict) and "error" in result:
                                status = "error"
                            elif func_name == "create_order":
                                order_mutated = True
                        else:
                            status = "error"
                            result = {"error": f"未知工具：{func_name}"}
                    except Exception as e:
                        status = "error"
                        result = {"error": f"工具解析或执行异常：{e}"}

                    tool_ms = int((time.perf_counter() - tool_start) * 1000)
                    traces.append({
                        "step": step,
                        "tool": func_name,
                        "args": func_args,
                        "status": status,
                        "elapsed_ms": tool_ms,
                    })

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    })

            # 超过最大步数：安全兜底并写入一条 assistant 回复保持历史合法
            fallback = "抱歉，本次任务调用工具步骤超过上限，已安全中止。"
            messages.append({"role": "assistant", "content": fallback})
            return {
                "session_id": session_id,
                "reply": fallback,
                "traces": traces,
                "total_tokens": total_tokens,
                "elapsed_ms": int((time.perf_counter() - start_ts) * 1000),
                "order_mutated": order_mutated,
            }

        except Exception:
            # 异常发生时彻底回滚本轮所有中间消息，保证该会话下次提问不受影响
            del messages[history_snapshot:]
            raise


if __name__ == "__main__":
    print(f"引擎自测启动，已挂载 {len(SOP_CHUNKS)} 条 SOP 规则...")
    engine = OrderAgentEngine()

    # 模拟两个不同用户并发使用，验证会话完全隔离 + 轨迹输出
    res_a = engine.chat("ops_alice", "美国 350 美元包裹要交关税吗？")
    print("\n--- [会话 ops_alice] ---")
    print("回复：", res_a["reply"])
    print("轨迹：", res_a["traces"])
    print(f"统计：耗时 {res_a['elapsed_ms']} ms | Token {res_a['total_tokens']}")

    res_b = engine.chat("cs_bob", "帮我录一笔新订单 ORD019，男装。")
    print("\n--- [会话 cs_bob] ---")
    print("回复：", res_b["reply"])
    print("当前活跃会话列表：", list(engine.sessions.keys()))
