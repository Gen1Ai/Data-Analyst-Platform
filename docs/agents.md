# Agent catalog

| id | Name | Job | Tool groups |
|---|---|---|---|
| data_analyst | Data Analyst | profiling, stats, trends, correlations | core |
| data_cleaning | Data Cleaning | quality reports, never overwrites source | core |
| sql_database | SQL Database | NL→SQL, read-only by default | core |
| data_visualization | Visualization | chart-type selection, Plotly specs | core, viz |
| business_intelligence | BI | KPIs, revenue, periods, growth | core, viz |
| predictive_analytics | Predictive | forecasting w/ explicit uncertainty | core |
| anomaly_detection | Anomaly | point/shift anomalies, ranked | core |
| report_generator | Reports | HTML/PDF/XLSX from findings | core, report |
| customer_analytics | Customer | segmentation, RFM, churn risk | core, viz |
| marketing_analytics | Marketing | campaigns, CAC, ROAS | core, viz |
| root_cause | Root Cause | decompose metric change by dimension | core |
| decision_intelligence | Decision | options, trade-offs, ranked recs | core |
| financial_analyst | Financial | P&L, cash flow, ratios, variance | core, viz |
| competitor_intelligence | Competitor | sourced web research, facts vs estimates | core |
| data_storyteller | Storyteller | plain-language narrative for execs | core |
| quality_assurance | QA | re-computes numbers, flags unsupported claims | core |

**Tool groups** — `core`: dataset inspection, HITL-gated sandboxed python,
read-only DuckDB SQL. `viz`: chart spec generation. `report`: report file
writers. MCP tools attach on top, filtered by the server's tool group
(database / research / files).
