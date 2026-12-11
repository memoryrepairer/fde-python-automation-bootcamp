inventory = [
    {"sku": "M001", "name": "纯棉重磅短袖T恤", "stock": 0, "daily_sales": 12, "status": "在售"},
    {"sku": "M002", "name": "修身商务休闲裤", "stock": 6, "daily_sales": 3, "status": "在售"},
    {"sku": "M003", "name": "秋季水洗牛仔外套", "stock": 45, "daily_sales": 8, "status": "在售"},
    {"sku": "M004", "name": "复古灯芯绒衬衫", "stock": 20, "daily_sales": 0, "status": "在售"},
    {"sku": "M005", "name": "冬季加绒连帽卫衣", "stock": 2, "daily_sales": 5, "status": "下架"}
]

alert_skus = []
for item in inventory:
    if item.get("status") == "下架":
        continue
    sku=item["sku"]
    name=item["name"]
    stock=item["stock"]
    if stock == 0:
        print(f"【紧急断货】{sku} - {name}")
        alert_skus.append(sku)
    elif stock < 10:
        print(f"【低库存提醒】{sku} - {name}")
        alert_skus.append(sku)
print(f"本次巡检结束，共需处理{len(alert_skus)}个异常SKU:{alert_skus}")