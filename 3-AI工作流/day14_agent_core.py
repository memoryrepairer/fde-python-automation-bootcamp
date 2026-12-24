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
    "你是跨境电商订单数仓与运营合规专属助手，必须严格围绕工具结果作答，严禁发散闲聊。\n"
    "1. 【订单录入】系统录单仅需且必须具备 3 个字段：order_id（订单号）、category（品类）、amount_usd（美元金额）。"
    "只要 3 项齐全，必须立即调用 create_order 入库，无需索要地址或客户名；"
    "但如果缺少任意一项，即使用户催促“立刻入库”，也绝对禁止调用 create_order（严禁填 0 或瞎猜金额），必须先追问用户补全。\n"
    "2. 【订单查询】所有订单明细、单号查询与业绩统计必须通过工具完成，严禁编造数据。\n"
    "3. 【制度与 SOP 查询】凡是涉及物流、包装、保价、审批、清关、售后，以及任何公司规章、考勤、罚款、福利等内部制度问题，"
    "必须先调用 search_company_sop 查证后再回答，并在末尾标明引用的 SOP 来源名称。\n"
    "4. 【严格拒答红线】若 search_company_sop 返回 found=False，或用户询问超出跨境订单与公司 SOP 范围的问题，"
    "必须直接回复“公司 SOP 文档中未查到相关规定”，严禁凭借通用常识举例、猜测或科普常见标准。\n"
    "5. 【档位校验】涉及金额档位判断时，先核对美元金额与 150 美元、200 美元两个阈值的大小关系，再给出物流与保价结论。"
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
