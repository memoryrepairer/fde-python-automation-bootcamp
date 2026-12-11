import pandas as pd

raw_data = {
    "order_id": ["ORD001", "ORD002", "ORD002", "ORD003", "ORD004", "ORD005", "ORD006", "ORD007"],
    "category": [" 男装 ", "女装", "女装", "男装", None, "鞋靴", " 男装", "女装"],
    "amount": [199.0, 350.0, 350.0, None, 120.0, 580.0, -50.0, 299.0],
    "status": ["已发货", "已发货", "已发货", "待发货", "已发货", None, "已退款", "已发货"]
}

df = pd.DataFrame(raw_data)
df.to_excel("dirty_orders.xlsx", index=False)
print("测试文件 dirty_orders.xlsx 生成成功！")
