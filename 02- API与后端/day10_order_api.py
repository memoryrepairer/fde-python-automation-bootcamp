from datetime import datetime
from pathlib import Path
import sqlite3
import requests
from fastapi import FastAPI
from pydantic import BaseModel, Field

# 锁定当前脚本同目录下的数据库文件，避免工作目录不同导致建出空库
DB_PATH = Path(__file__).resolve().parent / "crossborder_orders.db"

app = FastAPI(title="跨境电商订单数仓 API", version="1.0.0")


class OrderCreate(BaseModel):
    order_id: str = Field(..., min_length=3, description="订单号，例如 ORD006")
    category: str = Field(..., min_length=1, description="商品品类，例如 鞋靴")
    amount_usd: float = Field(..., gt=0, description="美元金额，必须大于 0")


def get_db_connection():
    """统一获取数据库连接，并开启 Row 字典模式"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS crossborder_orders (
                order_id    TEXT PRIMARY KEY,
                category    TEXT NOT NULL,
                amount_usd  REAL NOT NULL,
                amount_cny  REAL NOT NULL,
                used_rate   REAL NOT NULL,
                rate_source TEXT NOT NULL,
                sync_date   TEXT NOT NULL
            )
        """)


def fetch_usd_to_cny_rate(fallback_rate=7.20):
    url = "https://open.er-api.com/v6/latest/USD"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()
        rates = data.get("rates", {})
        cny_rate = rates.get("CNY")
        if cny_rate is not None:
            return float(cny_rate), "实时接口"
        print(f"接口未返回 CNY 汇率，使用兜底默认汇率 {fallback_rate}")
        return float(fallback_rate), "兜底默认汇率"
    except requests.exceptions.RequestException as e:
        print(f"获取汇率失败，原因为{e}，使用兜底默认汇率{fallback_rate}")
        return float(fallback_rate), "兜底默认汇率"


# 服务启动时自动检查建表
init_db()


@app.get("/health")
def health_check():
    """查询数据库总单数并返回服务状态"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS total FROM crossborder_orders")
        total = cursor.fetchone()["total"]
    return {"status": "ok", "db_orders_count": total}


@app.get("/orders")
def list_orders(category: str | None = None, min_cny: float = 0.0):
    """按品类与最低人民币金额筛选跨境订单明细"""
    sql = "SELECT * FROM crossborder_orders WHERE amount_cny >= ?"
    params = [min_cny]

    if category:
        sql += " AND category = ?"
        params.append(category)

    sql += " ORDER BY amount_cny DESC"

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        orders = [dict(row) for row in rows]

    return {"count": len(orders), "data": orders}


@app.get("/orders/summary")
def get_category_summary():
    """按品类聚合查询，订单金额降序查询跨境订单"""
    sql = """
        SELECT
            category,
            COUNT(*) AS order_count,
            ROUND(SUM(amount_usd),2) AS total_usd,
            ROUND(SUM(amount_cny),2) AS total_cny
        FROM crossborder_orders
        GROUP BY category
        ORDER BY total_cny DESC
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(sql)
        rows = cursor.fetchall()
        summary = [dict(row) for row in rows]

    return {"summary": summary}


@app.post("/orders", status_code=201)
def create_or_update_order(order: OrderCreate):
    """新增跨境订单明细"""
    rate, source = fetch_usd_to_cny_rate()
    used_rate = round(rate, 4)
    amount_cny = round(order.amount_usd * rate, 2)
    today_str = datetime.today().strftime("%Y-%m-%d")

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO crossborder_orders (order_id,category,amount_usd,amount_cny,used_rate,rate_source,sync_date
            ) 
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            order.order_id, order.category, order.amount_usd, amount_cny, used_rate, source, today_str
        ))

    return {
        "message": "订单同步成功",
        "order": {
            "order_id": order.order_id,
            "category": order.category,
            "amount_usd": order.amount_usd,
            "amount_cny": amount_cny,
            "used_rate": used_rate,
            "rate_source": source,
            "sync_date": today_str
        }
    }
