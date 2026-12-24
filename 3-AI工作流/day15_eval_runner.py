import json
from pathlib import Path

from day14_agent_core import OrderAgentEngine

CURRENT_DIR = Path(__file__).resolve().parent
CASES_PATH = CURRENT_DIR / "day15_eval_cases.json"


def load_eval_cases(file_path: Path = CASES_PATH) -> list[dict]:
    """读取黄金测试集"""
    return json.loads(file_path.read_text(encoding="utf-8"))


def evaluate_deterministic(case: dict, result: dict) -> tuple[bool, list[str]]:
    """
    确定性规则评测（第 1 层轨迹检查 + 第 2 层要素覆盖检查）
    返回：(是否通过, 失败原因列表)
    """
    failures: list[str] = []
    traces = result.get("traces", [])
    reply = result.get("reply", "")
    called_tools = [t["tool"] for t in traces]

    # 1. 检查必调工具是否全部触发
    for req_tool in case.get("expected_tools", []):
        if req_tool not in called_tools:
            failures.append(f"漏调必选工具：{req_tool}（实际调用：{called_tools}）")

    # 2. 检查禁用工具是否被误触（如缺参时误调 create_order）
    for bad_tool in case.get("forbidden_tools", []):
        if bad_tool in called_tools:
            failures.append(f"误触禁用工具：{bad_tool}")

    # 3. 检查工具执行零报错（专治 Day 14 Step 1 传错参数报错的问题）
    if case.get("require_zero_tool_errors", False):
        err_steps = [f"Step {t['step']} {t['tool']}" for t in traces if t.get("status") != "ok"]
        if err_steps:
            failures.append(f"工具调用存在报错：{', '.join(err_steps)}")

    # 4. 检查硬性要素同义词组（每组至少命中 1 个词）
    reply_lower = reply.lower()
    for group in case.get("must_include_groups", []):
        if not any(kw.lower() in reply_lower for kw in group):
            failures.append(f"回答缺少关键要素，期望命中其一：{group}")

    return len(failures) == 0, failures


def run_rule_eval():
    cases = load_eval_cases()
    engine = OrderAgentEngine(max_steps=6)

    print("=================================================================")
    print(f"启动跨境订单 Agent 自动化回归评测（共 {len(cases)} 道考题）")
    print("=================================================================")

    passed_count = 0
    total_tokens = 0
    total_ms = 0

    for idx, case in enumerate(cases, start=1):
        # 每道题分配独立 session_id，确保测试用例之间完全隔离、不串记忆
        session_id = f"eval_{case['id']}"
        print(f"\n[{idx}/{len(cases)}] 执行：{case['name']}")

        res = engine.chat(session_id, case["input"])
        passed, failures = evaluate_deterministic(case, res)

        total_tokens += res["total_tokens"]
        total_ms += res["elapsed_ms"]
        called_summary = [f"{t['tool']}({t['status']})" for t in res["traces"]]

        if passed:
            passed_count += 1
            print(f"  状态：✅ PASS | 耗时：{res['elapsed_ms']} ms | Token：{res['total_tokens']}")
            print(f"  轨迹：{called_summary}")
        else:
            print(f"  状态：❌ FAIL | 耗时：{res['elapsed_ms']} ms | Token：{res['total_tokens']}")
            print(f"  轨迹：{called_summary}")
            for reason in failures:
                print(f"  失败原因：- {reason}")
            print(f"  模型原回复：{res['reply']}")

    pass_rate = (passed_count / len(cases)) * 100 if cases else 0.0
    avg_ms = int(total_ms / len(cases)) if cases else 0

    print("\n======================== 回归评测总览 ========================")
    print(f"通过率：{passed_count}/{len(cases)} ({pass_rate:.1f}%)")
    print(f"平均耗时：{avg_ms} ms | 累计消耗 Token：{total_tokens}")
    print("==============================================================")


if __name__ == "__main__":
    run_rule_eval()
