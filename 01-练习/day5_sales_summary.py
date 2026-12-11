import pandas as pd

pd.set_option("display.unicode.east_asian_width", True)
pd.set_option("display.max_columns", None)

df = pd.read_excel("valid_df.xlsx")

summary = df.groupby("category", as_index=False).agg(
    total_sales=("amount", "sum"),
    total_orders=("amount", "count"),

)

summary["avg_order_value"] = (summary["total_sales"] / summary["total_orders"]).round(2)

total_gmv = summary["total_sales"].sum()

summary["sales_ratio"] = (summary["total_sales"] / total_gmv * 100).round(1)

summary = summary.sort_values(by="total_sales", ascending=False)

summary = summary.rename(columns={
    "category": "商品品类",
    "total_sales": "总销售额（元）",
    "total_orders": "有效订单数",
    "avg_order_value": "客单价（元）",
    "sales_ratio": "销售额占比（%）"
})

with pd.ExcelWriter("daily_report.xlsx") as writer:
    summary.to_excel(writer, sheet_name="品类汇总", index=False)
    df.to_excel(writer, sheet_name="有效订单明细", index=False)

top_sales_category = summary.iloc[0]["商品品类"]
top_sales = summary.iloc[0]["总销售额（元）"]

print(f"\n业务简报，今日销冠品类为【{top_sales_category}】,总营业额为{top_sales}元")
