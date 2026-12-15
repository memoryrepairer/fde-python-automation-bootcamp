import sqlite3
import pandas as pd

DB_PATH = "ecommerce_demo.db"

with sqlite3.connect(DB_PATH) as conn:
    cursor = conn.cursor()

    # 建表：order_id 设为主键，防止订单号重复
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            order_id  TEXT PRIMARY KEY,
            channel  TEXT NOT NULL,
            category  TEXT NOT NULL,
            amount  REAL NOT NULL,
            status  TEXT DEFAULT '待核实'
        )
    """)

    # 准备批量测试数据
    sample_orders = [
        ("ORD101", "天猫", "男装", 299.0, "已发货"),
        ("ORD102", "抖音", "女装", 450.0, "已发货"),
        ("ORD103", "京东", "鞋靴", 620.0, "待发货"),
        ("ORD104", "天猫", "其他", 150.0, "待核实"),
        ("ORD105", "抖音", "鞋靴", 490.0, "待核实"),
    ]

    cursor.executemany("""
        INSERT OR IGNORE INTO orders (order_id, channel, category, amount, status)
        VALUES (?, ?, ?, ?, ?)
    """, sample_orders)

print("建表与数据初始化完成！")

# 条件筛选 + 降序排列（查找抖音渠道，金额 >= 200 的订单）
with sqlite3.connect(DB_PATH) as conn:
    cursor = conn.cursor()
    print("\n--- 1.抖音渠道大额订单 ---")
    cursor.execute("""
        SELECT order_id, category, amount, status
        FROM orders
        WHERE channel = ? AND amount >= ?
        ORDER BY amount DESC
    """, ("抖音", 200))
    for row in cursor.fetchall():
        print(row)

    # GROUP BY 分组聚合（按渠道统计总销售额和订单数）
    print("\n--- 2.各渠道销售汇总（SQL 直接聚合） ---")
    cursor.execute("""
        SELECT
            channel,
            COUNT(*) AS order_count,
            ROUND(SUM(amount),2) AS total_sales
        FROM orders
        GROUP BY channel
        ORDER BY total_sales DESC
    """)
    for row in cursor.fetchall():
        print(f"渠道：{row[0]} | 订单数：{row[1]} | 销售额：{row[2]}")

    # UPDATE  更新指定订单状态（务必带WHERE!）
    cursor.execute("""
        UPDATE orders
        SET status = ?
        WHERE order_id = ?
    """, ("已发货", "ORD103"))
    print(f"\n--- 3. 状态更新完成，受影响行数：{cursor.rowcount} ---")

    # 用Pandas 一行代码把 SQL 查询结果直接读成 DataFrame
print("\n--- 4.Pandas 直接读取全表核对 ---")
df_check = pd.read_sql_query("SELECT * FROM orders ORDER BY order_id", conn)
print(df_check)