from datetime import datetime
import sqlite3
import pandas as pd
import requests

DB_PATH = "crossborder_orders.db"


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


def clean_crossborder_orders(usd_rate):
    raw_data = {
        "order_id": ["ORD001", "ORD002", "ORD003", "ORD004", "ORD005"],
        "category": ["男装", "女装", "女装", "鞋靴", "男装"],
        "amount_usd": [20.1, 35.0, 0, 95.2, 398.0]
    }

    df = pd.DataFrame(raw_data)
    error_df = df[(df["amount_usd"] <= 0) | (df["amount_usd"].isna())]
    valid_df = df[(df["amount_usd"] > 0)].copy()

    valid_df["amount_cny"] = (valid_df["amount_usd"] * usd_rate).round(2)

    df_count = len(df)
    valid_count = len(valid_df)
    error_count = len(error_df)
    print(f"原始单数{df_count}条，有效单数{valid_count}条，异常单数{error_count}条")

    return valid_df


def init_db(db_path=DB_PATH):
    with sqlite3.connect(DB_PATH) as conn:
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


def sync_orders_to_db(valid_df, usd_rate, rate_source, db_path=DB_PATH):
    today_str = datetime.now().strftime("%Y-%m-%d")

    records = []
    for row in valid_df.itertuples(index=False):
        records.append((
            row.order_id, row.category, float(row.amount_usd), float(row.amount_cny),
            float(usd_rate), rate_source, today_str
        ))

    records_count = len(records)

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.executemany("""
            INSERT OR REPLACE INTO crossborder_orders (order_id,category,amount_usd,amount_cny,used_rate,rate_source,sync_date
            ) 
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, records)

    print(f"同步成功{records_count}条订单")


def query_category_report(db_path=DB_PATH):
    sql_query = """
        SELECT
            category,
            COUNT(*) AS order_count,
            ROUND(SUM(amount_usd),2) AS total_usd,
            ROUND(SUM(amount_cny),2) AS total_cny
        FROM crossborder_orders
        GROUP BY category
        ORDER BY total_cny DESC
    """
    with sqlite3.connect(db_path) as conn:
        df_report = pd.read_sql_query(sql_query, conn)
        df_report.columns = ["品类", "订单数", "美元总额", "人民币总额"]
        print(df_report)


def query_high_value_orders(min_cny=300.0, db_path=DB_PATH):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT order_id,category,amount_usd,amount_cny,used_rate,rate_source,sync_date
            FROM crossborder_orders
            WHERE amount_cny >= ?
            ORDER BY amount_cny DESC
            """, (min_cny,))
        for row in cursor.fetchall():
            print(row)


def run_pipeline():
    init_db()
    rate, source = fetch_usd_to_cny_rate()
    print(f"本次采用汇率：{round(rate, 4)}（来源：{source}）")

    valid_df = clean_crossborder_orders(rate)
    sync_orders_to_db(valid_df, round(rate, 4), source)

    print("\n--- 数据库品类经营汇总（SQL 聚合） ---")
    query_category_report()

    print("\n--- 高价值订单排查（>= 300 元） ---")
    query_high_value_orders(300.0)


if __name__ == "__main__":
    run_pipeline()
