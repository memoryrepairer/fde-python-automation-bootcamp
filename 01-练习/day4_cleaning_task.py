import pandas as pd

df = pd.read_excel("dirty_orders.xlsx")

df = df.drop_duplicates(subset="order_id", keep="first")

df["category"] = df["category"].fillna("其他").str.strip()

error_df = df[(df["amount"] <= 0) | df["amount"].isna()]

valid_df = df[(df["amount"] > 0) & (df["amount"].notna())].copy()
valid_df["status"] = valid_df["status"].fillna("待核实")

error_df.to_excel("error_df.xlsx", index=False)
valid_df.to_excel("valid_df.xlsx", index=False)

print(f"清洗完成，有效订单{len(valid_df)}条，无效订单{len(error_df)}条。")
