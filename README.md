# FDE 转型实战：Python 数据清洗与电商自动化经营日报

记录零基础转型 FDE（前置部署工程师）第一周的工程实践，围绕电商与 SaaS 业务场景，实现从原始脏数据自动清洗、多维经营指标聚合到多格式交付的端到端自动化流程。

## 核心交付成果（Day 6 综合实战）
- **脚本入口**：`01-练习/day6_daily_report.py`
- **自动化流水线**：
  1. **容错读取与清洗**：基于 `try/except` 拦截缺失文件，按订单号去重、清洗空格、填充空品类与待核实状态，自动拆分有效订单与异常订单（缺失金额/成本、负数退款）。
  2. **多维统计分析**：按商品品类与销售渠道聚合销售额、成本、有效订单数，自动计算总毛利、毛利率(%)、客单价及渠道占比。
  3. **双格式自动交付**：自动按当天日期命名，同步导出 **4 Sheet 经营日报 Excel**（品类汇总、有效明细、异常排查、渠道汇总）与 **JSON 经营简报**。

## 目录结构
- `alert_inventory_day2.py`：Day 2 库存预警与列表字典遍历练习
- `basics_day3.py`：Day 3 函数封装、异常捕获与 JSON 读写
- `pandas_basics_day4.py` / `day4_cleaning_task.py`：Day 4 Pandas 脏数据清洗
- `day5_pandas_stats.py` / `day5_sales_summary.py`：Day 5 分组聚合与多表导出
- `create_day6_data.py` / `day6_daily_report.py`：Day 6 自动化日报生成实战

## 本周排雷复盘
1. **Pandas 多条件筛选运算符优先级陷阱**：使用 `|` / `&` 组合条件时每个条件必须加小括号 `()`，否则可能出现程序退出代码为 0 但静默丢单的 Bug；上线前需用“原始行数 = 去重数 + 有效数 + 异常数”核对总数。
2. **子表修改隔离**：筛选出的 `valid_df` 需链式调用 `.copy()` 切断与原表关联。
3. **JSON 数值类型转换**：将 Pandas 聚合后的指标写入 JSON 前需转为 Python 原生 `int` / `float`，避免序列化报错。
```[span_2](start_span)[span_2](end_span)

# 跨境电商订单 AI 经营与合规助手（Agentic RAG）

基于 **FastAPI 双微服务 + Function Calling 多步推理 + 本地 SOP RAG 检索 + 自动化评测体系** 打造的跨境电商订单数仓与运营合规工作台。

## 核心架构

- **8000 端口（订单数仓微服务 `02- API与后端/day10_order_api.py`）**：负责 SQLite 订单持久化、实时汇率折算、品类汇总与明细查询。
- **8001 端口（AI 网关与工作台 `3-AI工作流/day14_agent_server.py`）**：托管多会话隔离引擎（`OrderAgentEngine`）、SOP 检索模块与单页 Web 工作台。
- **本地知识库（`3-AI工作流/day13_rag_basics.py` + `sop_rules.md`）**：基于中文 Bi-gram 分词与 TF-IDF 权重打分实现 Top-K 条款召回、来源溯源与低分阈值零成本拒答。
- **自动化回归评测（`3-AI工作流/day15_llm_judge_eval.py`）**：结合「工具轨迹/零报错/要素覆盖」确定性校验与「LLM-as-a-Judge」语义打分，自动输出 Markdown 验收报告。

## 核心工程特性

1. **防御性工具编排**：Schema `enum` 约束 + 工具层脏参数清洗（拦截 `"全部"` 等越界传参）+ `order_id` 精确过滤 + 最大步数熔断。
2. **多会话隔离与事务回滚**：按 `session_id` 隔离上下文，异常时按快照切片回滚中间 `tool_calls`，杜绝脏历史污染。
3. **可观测 Web 工作台**：展示实时品类 KPI 看板、折叠式工具执行轨迹（步数、参数、状态、耗时、Token），支持录单后看板自动联动刷新。
4. **双层安全护栏**：SOP 未命中直接拒答防幻觉；写库工具在缺参且受压迫话术时强制拦截反问。

## 本地运行指南

1. 在项目根目录配置 `.env`（`LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`）。
2. 启动订单数仓服务（终端 1）：
   ```bash
   cd "02- API与后端"
   uvicorn day10_order_api:app --port 8000 --reload
