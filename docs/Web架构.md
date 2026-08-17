# Web 架构：AI 股票投研平台

> 依据 `docs/产品大纲.md` + `docs/职业投顾底层分析逻辑.md` + `docs/数据来源与获取.md`。  
> 目标：把「数据 → 计算 → 规则评分 → 受限叙事 → 可追溯报告」做成可演进的 Web 系统。

---

## 1. 架构原则（从产品原则翻译）

| 产品原则 | 架构落点 |
|----------|----------|
| 数据驱动 | 所有结论依赖已入库数据版本；缺数降级，不补幻觉 |
| 数学归程序 | `engines/*` 纯函数/纯服务，禁止 LLM 算数 |
| AI 只解释 | Narrative 服务只消费结构化结果 + evidence，输出带 `claim_id` |
| 结论可追溯 | Evidence Store 一等公民；前端默认「可下钻」 |
| 情景优于单点 | 估值 API 永远返回 Bear/Base/Bull + assumption_set |
| 评分是入口 | Score 可 drill-down；投资逻辑（Thesis）独立组装，不被总分替代 |
| 合规克制 | 观察结论由规则表映射；文案层禁荐股词库 |

**技术偏好：** V1 用 **同步 API + 异步分析任务**；计算引擎与 Web 解耦；先把 Data + Calc 做厚，再叠 LLM。

---

## 2. 系统总览

```text
┌─────────────────────────────────────────────────────────────────┐
│                         Web Client (SPA)                         │
│  Search · Dashboard · Report · Evidence Drawer · Assumptions     │
└───────────────────────────────┬─────────────────────────────────┘
                                │ HTTPS / JSON
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                      API Gateway (BFF)                           │
│  auth · rate limit · request id · 聚合只读视图（仪表盘拼装）        │
└───────┬─────────────────┬─────────────────┬─────────────────────┘
        │                 │                 │
        ▼                 ▼                 ▼
  Company Service   Analysis Service   Report Service
  (标的/元数据)      (任务编排/状态)     (报告快照/版本)
        │                 │                 │
        │                 ▼                 │
        │         ┌───────────────┐         │
        │         │  Job Queue    │         │
        │         │  (Redis)      │         │
        │         └───────┬───────┘         │
        │                 ▼                 │
        │         Analysis Worker           │
        │    Ingest→Calc→Score→Value→Risk   │
        │         → Narrative → Assemble    │
        │                 │                 │
        └─────────────────┼─────────────────┘
                          ▼
              ┌───────────────────────┐
              │      Data Plane       │
              │  PostgreSQL · Redis   │
              │  Object Storage(文档) │
              │  Evidence Store       │
              └───────────┬───────────┘
                          │
              ┌───────────┴───────────┐
              ▼                       ▼
        Data Providers           LLM Provider
        (财务/行情/公告)          (受限上下文)
```

### 2.1 逻辑分层

| 层 | 职责 | V1 形态 |
|----|------|---------|
| Presentation | 总览、报告、证据抽屉、假设（可复制编辑） | Next.js Web |
| Application | 用例编排、任务状态、报告组装 | FastAPI + Worker |
| Domain Engines | 财务/估值/评分/风险（可单测） | Python 包 `engines/` |
| Narrative | LLM 抽取与解释，不改数字 | `services/narrative` |
| Data | 财务、行情、文档、证据、假设版本 | PostgreSQL + S3 兼容 |

---

## 3. 推荐技术栈（V1）

| 层级 | 选型 | 理由 |
|------|------|------|
| 前端 | **Next.js (App Router) + TypeScript + React** | 仪表盘/报告 SEO 不强，但 SSR 利于首屏与分享链接；类型贯穿 API |
| UI | 自建组件 + 图表库（ECharts / Recharts） | 证据下钻与报告长文为主，避免重型后台模板 |
| BFF / API | **FastAPI (Python 3.11+)** | 与财务计算、pandas、LLM SDK 同语言，降低跨语言序列化成本 |
| Worker | **ARQ / Celery + Redis** | 单次全量分析秒～分钟级，需状态、重试、超时 |
| 主库 | **PostgreSQL 16** | 财务时间序列、JSON 证据图、假设版本、任务表 |
| 缓存 | **Redis** | 任务队列 + 行情/报告热点缓存 |
| 对象存储 | S3 兼容（MinIO 本地 / OSS 生产） | 年报 PDF、抽取文本、中间产物 |
| LLM | OpenAI 兼容 API（可切换） | 仅 Narrative；强制 JSON schema / 引用约束 |
| 包管理 | `uv` + monorepo（`apps/web` · `apps/api` · `packages/engines`） | 引擎可独立发版与单测 |
| 可观测 | OpenTelemetry + 结构化日志 | 绑定 `analysis_run_id` / `data_version` |

> 若团队强前端、弱 Python：API 可改 NestJS，引擎仍建议 **Python sidecar** 或独立 `calc` 服务——财务公式与方法论附录 A 更适合 Python 单测。

---

## 4. 前端信息架构

### 4.1 路由

| 路由 | 页面 | 对应产品 |
|------|------|----------|
| `/` | 搜索入口（代码/公司名） | §2.1 输入 |
| `/c/[symbol]` | **总览**（一屏结论） | §2.2～2.4 |
| `/c/[symbol]/report` | 深度报告（章节目录） | §2.5 |
| `/c/[symbol]/report/[section]` | 单章（财务/质量/同业/估值/风险/逻辑） | §2.5 |
| `/c/[symbol]/evidence/[claimId]` | 证据详情（可抽屉内嵌） | §10 |
| `/c/[symbol]/assumptions` | 假设（系统只读，可复制后按百分数编辑并重跑） | §7.4 |
| `/runs/[runId]` | 分析任务进度 | §13 Job |
| `/disclaimer` | 合规声明 | §14 |

### 4.2 总览组件树（V1 必做）

```text
DashboardPage
├── HeaderBar          symbol · name · as_of
├── VerdictBar         观察结论（规则映射）+ 免声明
├── ScoreStrip         综合分 + 质量子分 + 估值子分 + 风险等级
├── ValuationHero      现价 / Base / 区间 / 安全边际 / 相对空间
├── NarrativeBlocks
│   ├── WhyTrack       「为什么值得跟踪」→ claim 可点
│   ├── WhyWait        「为什么现在不一定下手」
│   └── PathConclusion 系统路径结论
└── SectionNav         跳转报告章节
```

### 4.3 全局交互模式

1. **Evidence Drawer**：任意 claim 点击 → 右侧抽屉展示 evidence + calc_trace + source。  
2. **Confidence Badge**：`high | medium | low | insufficient_data`。  
3. **Run Banner**：数据过期或任务进行中时展示状态，不静默展示旧结论为「最新」。  
4. **禁荐股**：前端词库过滤 + 后端 observation 枚举，双保险。

### 4.4 状态与数据获取

- 仪表盘：`GET /v1/companies/{symbol}/dashboard?run_id=`（BFF 聚合）。  
- 报告章节：按 section 懒加载，避免一次拉全量叙事。  
- 任务：`POST /v1/analyses` → 轮询或 SSE `GET /v1/analyses/{id}`。  
- 客户端状态：TanStack Query；证据抽屉本地 UI state。

---

## 5. 后端服务边界

### 5.1 Company Service

- 标的解析（代码 / 名称模糊）  
- 公司主数据、行业分类、股本、上市状态  
- 数据覆盖度：`years_available`、`missing_fields[]`

### 5.2 Analysis Service（编排中枢）

- 创建 `analysis_run`（绑定 `symbol` + `data_version` + `assumption_set_id`）  
- 入队 Pipeline，写状态：`queued → running → succeeded | failed | degraded`  
- 幂等：同一 `data_version` + 默认假设可复用已成功 run（可配置强制重跑）

### 5.3 Report Service

- 从 run 产物组装 **不可变快照**（仪表盘 DTO + 报告章节 + claim 索引）  
- 报告版本与 run 1:1；前端分享链接指向 `run_id`

### 5.4 Engine 包（无 HTTP，被 Worker 调用）

| 模块 | 输入 | 输出 | 禁区 |
|------|------|------|------|
| `financial_engine` | 报表科目时间序列 | 指标序列 + calc_trace | LLM |
| `score_engine` | 指标 + 规则配置 | 十一维分 + 仪表盘聚合分 | LLM |
| `valuation_engine` | 价格 + 指标 + assumption_set | PE/PB 分位 + 三情景 + 安全边际 | LLM |
| `risk_engine` | 指标 + 治理事件 + 规则 | Risk Radar + Top3 + 一票否决标记 | LLM |
| `observation_rules` | 质量/估值/风险结构化结果 | 观察结论枚举 | 自由文本 |

### 5.5 Narrative Service

- 输入：**已计算**的 score/valuation/risk + evidence 片段（截断）  
- 输出：商业摘要、投资逻辑四块（上行/下行/兑现/证伪）、风险说明文案；每句绑定 `evidence_ids`  
- 校验器：数字必须出现在输入结构化结果中，否则丢弃/降级  
- V1：**单 Pipeline 内一步**，不做多 Agent 聊天

### 5.6 Data Ingest（可同进程 job 步骤）

- Provider 适配器：财务、行情、公告元数据（具体源与字段映射见 `docs/数据来源与获取.md`）  
- 清洗、口径标注（`statement_type`、`fiscal_year`、`as_of`）  
- 写入 `data_version`；失败字段记 `insufficient_data`

---

## 6. 分析 Pipeline（Worker）

与产品大纲 §12.1 对齐：

```text
1. ResolveSymbol
2. EnsureData (ingest if stale)     → data_version
3. FinancialEngine.compute
4. ScoreEngine.compute              → Investment Score + 子分
5. ValuationEngine.compute          → 情景 + 安全边际
6. RiskEngine.compute               → radar + veto
7. ObservationRules.map             → 观察结论
8. Narrative.generate               → 受限 LLM（可 degrade 跳过）
9. EvidenceStore.commit             → claim ↔ evidence 图
10. Report.assemble                 → 不可变快照
11. MarkRun(succeeded | degraded)
```

**Degraded 语义：** 叙事失败或局部缺数时，仍交付财务/估值/评分；UI 标明降级，不整单失败。

**重试策略：** Ingest / LLM 可重试；纯计算步骤幂等重跑；整 run 超时入死信并暴露错误码。

---

## 7. 核心数据模型（逻辑）

```text
Company
  └── DataVersion (as_of, sources[], completeness)
        ├── FinancialStatement[] (line items)
        ├── MarketSnapshot[]
        └── DocumentRef[] (uri, pages)

AssumptionSet (versioned JSON: growth, margin, exit_pe, …)

AnalysisRun
  ├── symbol, data_version_id, assumption_set_id, status
  ├── MetricSeries[] + CalcTrace[]
  ├── ScoreResult (11D + dashboard aggregates)
  ├── ValuationResult (bear/base/bull, margins)
  ├── RiskResult
  ├── ObservationVerdict
  └── ReportSnapshot

Claim
  ├── claim_id, text, confidence
  ├── evidence_ids[]
  ├── calc_trace_id?
  └── section / dashboard_slot

Evidence
  ├── kind: raw_field | calc | document_span | market_point
  ├── payload, source_uri, page?
  └── data_version_id
```

**复现保证：** 同一 `data_version_id` + `assumption_set_id` + 引擎版本 → 评分与估值可复现（成功标准 §17.2）。

---

## 8. API 草图（V1）

| Method | Path | 说明 |
|--------|------|------|
| GET | `/v1/companies/search?q=` | 代码/名称 |
| GET | `/v1/companies/{symbol}` | 主数据 + 数据覆盖 |
| POST | `/v1/analyses` | `{ symbol, assumption_set_id?, force? }` → `run_id` |
| GET | `/v1/analyses/{run_id}` | 状态、进度步骤、错误 |
| GET | `/v1/companies/{symbol}/dashboard` | 最新成功 run 或指定 `run_id` |
| GET | `/v1/companies/{symbol}/report` | 目录 + 摘要 |
| GET | `/v1/companies/{symbol}/report/{section}` | 章节正文 |
| GET | `/v1/claims/{claim_id}` | 证据链 |
| GET | `/v1/assumption-sets/{id}` | 假设只读 |
| GET | `/v1/health` | 存活 |

约定：

- 所有分析读接口带 `data_as_of`、`run_id`、`engine_version`。  
- 写操作仅创建分析与（V1.1）保存自定义假设。  
- 错误码区分：`DATA_INSUFFICIENT`、`PROVIDER_DOWN`、`NARRATIVE_DEGRADED`、`UNSUPPORTED_TEMPLATE`（金融股等）。

---

## 9. 证据链与前端契约

```json
{
  "claim_id": "fin.ocf_to_ni.quality",
  "text": "近5年经营现金流对净利润覆盖较好",
  "confidence": "high",
  "evidence_ids": ["ev_calc_ocf_ni_5y", "ev_src_income_2020_2024"],
  "calc_trace": {
    "formula": "OCF / 归母净利润",
    "inputs": { "years": [2020, 2021, 2022, 2023, 2024] },
    "outputs": { "ratios": [1.12, 1.05, 1.20, 1.08, 1.15] }
  }
}
```

前端：**禁止**渲染无 `claim_id` 的财务结论条。叙事段落以 claim 列表为主，散文为辅。

---

## 10. 安全、合规与多租户（V1 简化）

| 项 | V1 |
|----|----|
| 鉴权 | 可选：单用户/内测 Token；公网再上账户体系 |
| 合规 | 固定免责声明组件；观察结论枚举；输出过滤「买入/强烈推荐」等 |
| 审计 | `analysis_run` 全量保留输入版本与引擎版本 |
| 密钥 | LLM / 数据源密钥仅存服务端环境变量 |
| 租户 | V1 单租户；V2 再加 workspace |

---

## 11. 部署拓扑

### 本地开发

> 安装清单、环境变量、启动顺序与验收：见 `docs/本地部署.md`。

```text
docker compose: postgres · redis · minio
apps/api (uvicorn) · worker (arq) · apps/web (next dev)
```

### 生产（建议起点）

> 单机云主机落地步骤：见 `docs/云服务器部署.md`（Compose 基础设施 + systemd 跑 API/Worker/Web + Nginx）。

```text
           CDN
            │
         Next.js
            │
      API (replicas)
            │
     Redis · Postgres · Object Storage
            │
      Worker (autoscaled by queue depth)
```

分析任务 CPU/内存高于 API；Worker 与 API **分池扩缩**。

---

## 12. 仓库结构（建议）

```text
stock_analyst/
├── apps/
│   ├── web/                 # Next.js
│   └── api/                 # FastAPI + worker entry
├── packages/
│   ├── engines/             # financial / score / valuation / risk
│   ├── schemas/             # 共享 Pydantic / Zod 同源（OpenAPI 生成）
│   └── prompt-fixtures/     # Narrative 回归用例
├── docs/
│   ├── 产品大纲.md
│   ├── 职业投顾底层分析逻辑.md
│   └── Web架构.md           # 本文
├── docker-compose.yml
└── README.md
```

引擎 **零依赖 Web 框架**，方便方法论附录 A 的公式单测与黄金样本回归。

---

## 13. 与里程碑映射

| 里程碑 | 架构交付 |
|--------|----------|
| **M1** | Ingest + Financial Engine + 财务质量页 + Evidence Drawer；单标的同步/短任务 |
| **M2** | Valuation + Risk 引擎；仪表盘估值区；任务队列常态化 |
| **M3** | Observation Rules + Dashboard 聚合 API + 投资逻辑骨架 Narrative |
| **M4** | 文档抽取增强、护城河/治理规则、同业对比读模型 |
| **M5** | 跟踪 Job、完整 DCF、多市场 Provider、可选多专家编排 |

---

## 14. 明确的非目标（防架构膨胀）

- V1 不上实时行情推送、交易下单、组合实盘  
- V1 不上完整微服务网格；**模块化单体 API + Worker** 即可  
- V1 不上多 Agent 辩论式编排  
- 不为「聊天研报」单独做无限上下文会话存储  

---

## 15. 决策记录（ADR 摘要）

1. **Python 引擎 + FastAPI**：财务可复现优先于前后端语言统一。  
2. **报告快照不可变**：分享与审计指向 `run_id`，避免「同一 URL 数字漂移」。  
3. **Narrative 可降级**：计算链路成功即产品可用；AI 是增强不是主路径。  
4. **Evidence 一等公民**：与产品生死线 §10 对齐，从 M1 就建表，不做事后补丁。  

---

## 16. 下一步（工程启动顺序）

1. 冻结 OpenAPI：`dashboard` / `claim` / `analysis_run` 三份 schema  
2. 落地 `packages/engines` 骨架 + 附录 A 黄金样本测试  
3. Postgres 迁移：Company / DataVersion / Run / Claim / Evidence  
4. Worker Pipeline 空跑（mock 数据）打通状态机  
5. Next.js 仪表盘静态原型对接 mock DTO，再切真 API  
```
