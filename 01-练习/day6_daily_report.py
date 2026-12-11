import json
import pandas as pd

pd.set_option("display.unicode.east_asian_width", True)
pd.set_option("display.max_columns", None)


def clean_orders(input_file):
    # 1. try/except 安全读取 Excel，找不到文件时打印提示并返回 None, None, 0
    try:
        df = pd.read_excel(input_file)
    except FileNotFoundError as e:
        print(f"文件不存在")
        return None, None,0
    except Exception as e:
        print(f"【未知错误】，原因{e}")
        return None, None,0
    # 2. 记录原始行数 raw_count
    raw_count = len(df)
    # 3. 按 order_id 去重
    df = df.drop_duplicates(subset=["order_id"], keep="first")
    # 4. 清洗 channel 和 category 的空格，填充空品类为 "其他"
    df["channel"] = df["channel"].str.strip()
    df["category"] = df["category"].fillna("其他")
    df["category"] = df["category"].str.strip()
    # 5. 拆分 error_df 和 valid_df（记得 .copy() 并填充 status 为 "待核实"）
    error_df = df[(df["amount"] <= 0) | (df["amount"].isna()) | (df["cost"].isna())]
    valid_df = df[(df["amount"] > 0) & (df["amount"].notna()) & (df["cost"].notna())].copy()
    valid_df["status"] = valid_df["status"].fillna("待核实")
    # 6. return valid_df, error_df, raw_count
    return valid_df, error_df,raw_count


def analyze_by_category(valid_df):
    # 1. 按 category 分组，聚合 total_sales, total_cost, order_count
    summary_df = valid_df.groupby(["category"], as_index=False).agg(
        total_sales=("amount", "sum"),
        total_cost=("cost", "sum"),
        order_count=("order_id", "count")
    )
    # 2. 计算 total_profit, profit_margin(保留1位), avg_order_value(保留2位)
    summary_df["total_profit"] = summary_df["total_sales"] - summary_df["total_cost"]
    summary_df["profit_margin"] = (summary_df["total_profit"] / summary_df["total_sales"] * 100).round(1)
    summary_df["avg_order_value"] = (summary_df["total_sales"] / summary_df["order_count"]).round(2)
    # 3. 按 total_sales 降序排列
    summary_df = summary_df.sort_values(by=["total_sales"], ascending=False)
    # 4. 重命名为中文列名
    summary_df = summary_df.rename(columns={
        "category": "商品品类",
        "total_sales": "总销售额",
        "total_cost": "总成本",
        "order_count": "有效订单数",
        "avg_order_value": "客单价",
        "profit_margin": "毛利率%",
        "total_profit": "总毛利"
    })
    # 5. return summary_df
    return summary_df


def analyze_by_channel(valid_df):
    total_amount = valid_df["amount"].sum()
    channel_df = valid_df.groupby(["channel"], as_index=False).agg(
        total_sales=("amount", "sum"),
        order_count=("order_id", "count")
    )
    channel_df["sales_ratio"] = (channel_df["total_sales"] / total_amount * 100).round(1)
    channel_df = channel_df.sort_values(by=["total_sales"], ascending=False)
    channel_df = channel_df.rename(columns={
        "channel": "销售渠道",
        "total_sales": "总销售额",
        "order_count": "有效订单数",
        "sales_ratio": "销售额占比（%）"
    })

    return channel_df


def export_deliverables(summary_df, valid_df, error_df, channel_df, raw_count):
    # 1. 获取今天日期字符串 today_str
    from datetime import datetime
    today_str = datetime.now().strftime("%Y%m%d")
    # 2. 用 pd.ExcelWriter 写入 3 个 Sheet 到 电商经营日报_{today_str}.xlsx
    excel_file = f"电商经营日报_{today_str}.xlsx"
    with pd.ExcelWriter(excel_file, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="品类经营汇总", index=False)
        valid_df.to_excel(writer, sheet_name="有效订单明细", index=False)
        error_df.to_excel(writer, sheet_name="异常订单排查", index=False)
        channel_df.to_excel(writer, sheet_name="渠道经营汇总", index=False)
    # 3. 组装 JSON 简报字典，用 json.dump 写入 经营简报_{today_str}.json
    brief_report = {
        "report_date": today_str,
        "raw_order_count": int(raw_count),
        "valid_order_count": int(len(valid_df)),
        "error_order_count": int(len(error_df)),
        "total_gmv": round(float(summary_df["总销售额"].sum()), 2),
        "total_profit": round(float(summary_df["总毛利"].sum()), 2),
        "top_category": summary_df.iloc[0]["商品品类"]
    }
    json_file = f"经营简报_{today_str}.json"
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(brief_report, f, ensure_ascii=False, indent=4)
    # 4. 在控制台打印品类汇总表和简报提示
    print("\n--- 品类经营汇总 ---")
    print(summary_df)
    print(f"已生成电商经营日报_{today_str}.xlsx和经营简报_{today_str}.json")


def run_daily_pipeline(input_file):
    print(f"开始执行日报任务，数据源：{input_file}")
    valid_df, error_df, raw_count = clean_orders(input_file)

    # 如果读取失败（valid_df 为 None），直接终止流程
    if valid_df is None:
        return

    summary_df = analyze_by_category(valid_df)
    channel_df = analyze_by_channel(valid_df)
    export_deliverables(summary_df, valid_df, error_df, channel_df, raw_count)
    print("\n--- 渠道经营汇总 ---")
    print(channel_df)

if __name__ == "__main__":
    run_daily_pipeline("raw_orders_day6.xlsx")
