import pandas as pd

raw_data = {
    "order_id": [
        "ORD101", "ORD102", "ORD102", "ORD103", "ORD104", "ORD105",
        "ORD106", "ORD107", "ORD108", "ORD109", "ORD110", "ORD111"
    ],
    "channel": [
        " 天猫", "抖音 ", "抖音 ", "京东", "天猫", "抖音",
        "京东", " 天猫 ", "抖音", "京东", "天猫", "抖音"
    ],
    "category": [
        " 男装 ", "女装", "女装", "鞋靴", None, "男装",
        "女装", "鞋靴 ", " 男装", "女装", "配饰", "鞋靴"
    ],
    "amount": [
        299.0, 450.0, 450.0, 620.0, 150.0, None,
        380.0, -120.0, 199.0, 520.0, 89.0, 490.0
    ],
    "cost": [
        120.0, 180.0, 180.0, 310.0, 60.0, 90.0,
        150.0, 200.0, 85.0, None, 25.0, 240.0
    ],
    "status": [
        "已发货", "已发货", "已发货", "待发货", None, "已发货",
        "已发货", "已退款", "已发货", "待发货", "已发货", None
    ]
}

df = pd.DataFrame(raw_data)
df.to_excel("raw_orders_day6.xlsx", index=False)
print("实战数据源 raw_orders_day6.xlsx 生成成功！共", len(df), "条记录。")
