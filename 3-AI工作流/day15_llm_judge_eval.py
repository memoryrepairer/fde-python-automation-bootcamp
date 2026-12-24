import json
from datetime import datetime
from pathlib import Path
from urllib import response

from day13_rag_order_agent import MODEL_NAME, client
from day14_agent_core import OrderAgentEngine
from day15_eval_runner import evaluate_deterministic, load_eval_cases

CURRENT_DIR = Path(__file__).resolve().parent
REPORT_PATH = CURRENT_DIR / "day15_eval_report.md"


def judge_answer_with_llm(question: str, criteria: str, actual_reply: str) -> dict:
    """
    第 3 层评测：调用独立大模型作为严格裁判，按评分标准评估语义准确性
    返回格式：{"passed": bool, "score": int(1-5), "reason": str}
    """
    system_prompt = (
        "你是一位严谨的 AI 质量评测裁判。"
        "请根据【用户提问】和【评分标准】，客观评判【待测助手回复】是否完全准确、无逻辑错误、无编造信息。"
        "你必须严格只输出合法的 JSON 对象，包含三个字段：\n"
        "- passed (boolean): 完全符合核心评分标准为 true，出现任何事实/档位/红线错误为 false\n"
        "- score (integer): 1 到 5 分（5 分为完美，3 分及以下视为不通过）\n"
        "- reason (string): 一句话简明说明打分或扣分理由"
    )
    user_prompt = (
        f"【用户提问】\n{question}\n\n"
        f"【评分标准】\n{criteria}\n\n"
        f"【待测助手回复】\n{actual_reply}"
    )

    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            temperature=0,
            timeout=20,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content or "{}"
        data = json.loads(content)
        return {
            "passed": bool(data.get("passed", False)),
            "score": int(data.get("score", 0)),
            "reason": str(data.get("reason", "未提供理由")),
        }
    except Exception as e:
        return {
            "passed": False,
            "score": 0,
            "reason": f"裁判调用或解析失败：{e}",
        }



def build_markdown_report(records: list[dict], summary: dict) -> str:
    """将评测结果拼装为清晰的 Markdown 报告"""
    lines = [
        "# 跨境订单 Agentic RAG 自动化评测报告",
        "",
        f"- **评测时间**：{summary['timestamp']}",
        f"- **综合通过率**：{summary['passed']}/{summary['total']} ({summary['pass_rate']:.1f}%)",
        f"- **平均语义得分**：{summary['avg_score']:.2f} / 5.00",
        f"- **平均单轮耗时**：{summary['avg_ms']} ms",
        f"- **累计消耗 Token**：{summary['total_tokens']}",
        "",
        "## 分项评测明细",
        "",
        "| 编号 | 测试场景 | 规则+轨迹 | 语义裁判 | 最终结果 | 耗时(ms) | 裁判评语 / 失败原因 |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
    ]

    for r in records:
        rule_badge = "✅" if r["rule_passed"] else "❌"
        judge_badge = f"{'✅' if r['judge_passed'] else '❌'} ({r['score']}/5)"
        final_badge = "✅ PASS" if r["final_passed"] else "❌ FAIL"
        note = r["note"].replace("\n", " ").replace("|", "/")
        lines.append(
            f"| {r['id']} | {r['name']} | {rule_badge} | {judge_badge} | {final_badge} | {r['elapsed_ms']} | {note} |"
        )

    return "\n".join(lines) + "\n"


def run_full_eval():
    cases = load_eval_cases()
    engine = OrderAgentEngine(max_steps=6)

    records = []
    passed_count = 0
    total_score = 0
    total_ms = 0
    total_tokens = 0

    print(f"开始执行双层自动化评测（规则轨迹 + LLM 语义裁判），共 {len(cases)} 题...")

    for idx, case in enumerate(cases, start=1):
        print(f"[{idx}/{len(cases)}] 正在评测：{case['name']} ...")
        res = engine.chat(f"judge_{case['id']}", case["input"])

        # 第 1 + 2 层：确定性规则与轨迹检查
        rule_passed, rule_failures = evaluate_deterministic(case, res)

        # 第 3 层：LLM-as-a-Judge 语义评分
        judge_res = judge_answer_with_llm(case["input"], case["judge_criteria"], res["reply"])

        final_passed = rule_passed and judge_res["passed"]
        if final_passed:
            passed_count += 1

        total_score += judge_res["score"]
        total_ms += res["elapsed_ms"]
        total_tokens += res["total_tokens"]

        if rule_failures:
            note = f"规则失败：{'; '.join(rule_failures)} | 裁判：{judge_res['reason']}"
        else:
            note = judge_res["reason"]

        records.append({
            "id": case["id"],
            "name": case["name"],
            "rule_passed": rule_passed,
            "judge_passed": judge_res["passed"],
            "score": judge_res["score"],
            "final_passed": final_passed,
            "elapsed_ms": res["elapsed_ms"],
            "note": note,
        })



    summary = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "passed": passed_count,
        "total": len(cases),
        "pass_rate": (passed_count / len(cases) * 100) if cases else 0.0,
        "avg_score": (total_score / len(cases)) if cases else 0.0,
        "avg_ms": int(total_ms / len(cases)) if cases else 0,
        "total_tokens": total_tokens,
    }

    report_md = build_markdown_report(records, summary)
    REPORT_PATH.write_text(report_md, encoding="utf-8")

    print("\n======================== 双层评测完成 ========================")
    print(f"最终通过率：{summary['passed']}/{summary['total']} ({summary['pass_rate']:.1f}%)")
    print(f"平均语义分：{summary['avg_score']:.2f} / 5.00 | 平均耗时：{summary['avg_ms']} ms")
    print(f"评测报告已保存至：{REPORT_PATH}")
    print("==============================================================")



if __name__ == "__main__":
    run_full_eval()
