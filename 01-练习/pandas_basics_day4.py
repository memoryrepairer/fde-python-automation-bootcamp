import pandas as pd

df = pd.read_excel("dirty_orders.xlsx")

print("--- 前五行数据 ---")
print(df.head())

print("\n表格尺寸（行，列：",df.shape)

print("\n--- 数据体检报告 ---")
print(df.info())

print("\n--- 各列空值数量 ---")
print(df.isna().sum())

print(df[["order_id", "amount", "status"]])