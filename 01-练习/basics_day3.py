import json

def run_inventory_check(input_file, output_file, safety_days=7):
    try:
        with open(input_file, "r", encoding="utf-8") as f:
            items = json.load(f)
    except FileNotFoundError:
        print("找不到文件，请检查路径")
        return
    low_stock_report = []
    for item in items:
        try:
            if item.get("status") == "下架":
                continue

            days_left = item["stock"] / item["daily_sales"]

            if days_left < safety_days:
                restock_qty = 15 * item["daily_sales"] - item["stock"]
                low_stock_report.append({
                    "sku": item["sku"],
                    "name": item["name"],
                    "current_stock": item["stock"],
                    "days_left": round(days_left, 1),
                    "restock_qty": restock_qty
                })
        except Exception as e:
            print(f"跳过异常数据{item}，原因为{e}")
            continue

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(low_stock_report, f, ensure_ascii=False, indent=4)

    print(f"处理完成，共导出{len(low_stock_report)}条记录到{output_file}")


run_inventory_check("products.json", "simple_report.json")
