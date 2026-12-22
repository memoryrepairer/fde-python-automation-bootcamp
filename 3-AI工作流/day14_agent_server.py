from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from day13_rag_order_agent import SOP_CHUNKS, get_category_summary
from day14_agent_core import OrderAgentEngine

CURRENT_DIR = Path(__file__).resolve().parent
WORKBENCH_HTML_PATH = CURRENT_DIR / "day14_workbench.html"

app = FastAPI(
    title="跨境订单 AI 经营助手网关",
    description="基于 Agentic RAG 的订单数仓对话服务与 Web 工作台",
    version="1.0.0",
)

# 全局单例 Agent 引擎（负责管理所有用户的多轮会话记忆）
agent_engine = OrderAgentEngine(max_steps=6)


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, description="会话唯一标识")
    message: str = Field(..., min_length=1, description="用户输入的问题或指令")


@app.get("/")
def serve_workbench():
    """托管单页 HTML 经营工作台"""
    if not WORKBENCH_HTML_PATH.exists():
        raise HTTPException(status_code=404, detail="找不到前端页面文件")
    return FileResponse(WORKBENCH_HTML_PATH)


@app.get("/api/dashboard")
def get_dashboard_data():
    """聚合接口：从 8000 订单服务拉取最新品类汇总 + 本地 SOP 条数，供左侧看板渲染"""
    summary_data = get_category_summary()
    if isinstance(summary_data, dict) and "error" in summary_data:
        return {
            "api_online": False,
            "error": summary_data["error"],
            "sop_count": len(SOP_CHUNKS),
            "summary": []
        }

    summary_list = summary_data if isinstance(summary_data, list) else summary_data.get("summary", [])
    return {
        "api_online": True,
        "sop_count": len(SOP_CHUNKS),
        "summary": summary_list
    }


@app.post("/api/chat")
def chat_with_agent(req: ChatRequest):
    """核心对话接口：接收用户消息，调用 Agent 引擎返回回答与工具轨迹"""
    try:
        return agent_engine.chat(req.session_id, req.message.strip())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent 服务异常：{e}")


@app.delete("/api/sessions/{session_id}")
def clear_session(session_id: str):
    """重置指定会话记忆（前端点击“新建对话”时调用）"""
    cleared = agent_engine.reset_session(session_id)
    return {"session_id": session_id, "cleared": cleared}
