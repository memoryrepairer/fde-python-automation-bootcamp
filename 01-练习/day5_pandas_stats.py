import pandas as pd

pd.set_option("display.unicode.east_asian_width", True)
pd.set_option("display.max_columns", None)

df = pd.read_excel("valid_df.xlsx")

summary = df.groupby("category", as_index=False).agg(
    total_sales=("amount", "sum"),
    order_count=("order_id", "count"),
    max_order=("amount", "max")
)

print("--- 按品类分组汇总 ---")
print(summary)

summary["avg_order_value"] = (summary["total_sales"] / summary["order_count"])

total_gmv = summary["total_sales"].sum()

summary["sales_ratio"] = (summary["total_sales"] / total_gmv * 100).round(1)

print("\n--- 加上客单价和占比后 ---")
print(summary)

summary = summary.sort_values(by="total_sales", ascending=False)

summary = summary.rename(columns={
    "category": "商品品类",
    "total_sales": "总销售额（元）",
    "order_count": "有效订单数",
    "max_order": "最高单笔金额（元）",
    "avg_order_value": "客单价（元）",
    "sales_ratio": "销售额占比（%）"
})

print("\n---   排序并重命名后的最终汇总表   ---")
print(summary)

top_category = summary.iloc[0]["商品品类"]
top_sales = summary.iloc[0]["总销售额（元）"]
print(f"业务简报：本日销售额最高的品类是【{top_category}】，共实现销售额{top_sales:.2f}元")

with pd.ExcelWriter("daily_report.xlsx") as writer:
    summary.to_excel(writer,sheet_name="品类汇总",index=False)
    df.to_excel(writer,sheet_name="有效订单明细",index=False)

print("多sheet日报 daily_report.xlsx已导出")
