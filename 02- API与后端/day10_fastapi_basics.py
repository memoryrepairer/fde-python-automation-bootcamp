from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field

app = FastAPI(title="FDE 电商自动化演示接口",version="1.0.0")

# 定义 POST 请求的数据模型
class OrderInput(BaseModel):
    order_id: str = Field(...,description="订单编号，如ORD006")
    category: str = Field(...,description="商品品类")
    amount_usd: float = Field(...,gt=0,description="美元金额，必须大于0")

@app.get("/health")
def health_check():
    return {"status": "ok","service":"fde-demo-api"}

@app.get("/orders/{order_id}")
def get_order_by_id(order_id: str):
    if not order_id.startswith("ORD"):
        raise HTTPException(status_code=400,detail="订单号必须以ORD开头")
    return {"order_id":order_id,"status":"已找到示例订单"}

@app.get("/orders")
def search_orders(category: str = "全部",min_amount: float = 0.0):
    return {
        "filter_category": category,
        "filter_min_amount": min_amount,
        "message":"查询参数接收成功"
    }

@app.post("/orders/preview")
def preview_order(order: OrderInput):
    mock_rate = 7.20
    amount_cny = round(order.amount_usd * mock_rate, 2)
    return {
        "order_id":order.order_id,
        "category":order.category,
        "amount_usd":"order.amount_usd",
        "estimated_cny":amount_cny
    }