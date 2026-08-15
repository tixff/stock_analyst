# Stock Analyst

AI 股票投研 Web 平台（**A 股优先**，非金融实体企业）。

不是「输入代码 → AI 写一篇研报」的套壳，而是：

```text
搜标的 → 拉取财务/行情/年报 → 程序计算指标与评分
→ 规则给出观察结论 →（可选）LLM 解释证据 → 可下钻报告
```

**原则：** 数学归程序、AI 只解释、结论可追溯、情景优于单点、不做荐股承诺。  
内容仅供研究学习，**不构成投资建议**。

更细的产品/架构/数据源说明见：

- [`docs/产品大纲.md`](docs/产品大纲.md)
- [`docs/职业投顾底层分析逻辑.md`](docs/职业投顾底层分析逻辑.md)
- [`docs/Web架构.md`](docs/Web架构.md)
- [`docs/数据来源与获取.md`](docs/数据来源与获取.md)
- [`docs/本地部署.md`](docs/本地部署.md)

---

## Web 能做什么

启动后打开 **http://localhost:3000**。主要页面如下。

| 页面 | 路径 | 作用 |
|------|------|------|
| 首页搜索 | `/` | 按代码或公司名搜索，点击结果发起分析 |
| 任务进度 | `/runs/{runId}` | 异步分析状态；完成后跳转仪表盘 |
| **公司仪表盘** | `/c/{symbol}` | 一屏看质量、估值、风险、观察结论与叙事 |
| 财务质量 | `/c/{symbol}/report/financials` | 盈利/成长/现金流/资产负债子分 + 指标序列 |
| 质量扩展 | `/c/{symbol}/report/quality` | 商业六问、护城河、治理 + 年报文档抽取状态 |
| 同业对比 | `/c/{symbol}/report/peers` | 同行业标的关键指标对比 |
| 估值与情景 | `/c/{symbol}/report/valuation` | PE/PB 分位、退出 PE 三情景、DCF（FCFF） |
| 风险雷达 | `/c/{symbol}/report/risk` | 风险等级、Top 风险、证伪相关线索 |
| Investment Thesis | `/c/{symbol}/report/thesis` | Bull / Bear / 兑现条件 / 证伪条件 |
| 假设集 | `/c/{symbol}/assumptions` | 查看/复制/修改估值或 DCF 假设后重跑 |
| 免责声明 | `/disclaimer` | 合规说明 |

### 仪表盘上你会看到

1. **观察结论**（规则引擎，不是 AI 自由发挥）  
   例如「等待更好价格」「可纳入观察并等待买点确认」等。  
2. **评分条**：财务质量综合、盈利/成长/现金流/资产负债、商业/护城河/治理、**Investment Score**、估值子分、风险等级。  
3. **估值区**：现价、Base / Bear / Bull 价值、安全边际、相对现价空间、PE/PB 历史分位。  
4. **叙事块**：「为什么值得跟踪？」「为什么现在不一定下手？」「系统路径结论」。  
   无 `OPENAI_API_KEY` 时用模板；有 Key 时可用 LLM 润色（仍禁止编造数字）。  
5. **跟踪**：加入/取消观察列表；若有触发规则会显示告警。  
6. **证据下钻**：点击叙事或结论条目 → 侧栏展示 claim、计算公式与数据来源。  
7. **数据来源行**：显示本次赢家 Provider（如 `akshare_sina`）；若出现 fixture 回退会明确提示。

深度报告页用于把仪表盘数字拆开看；**改假设请走「假设集」页**，不要手工改库。

---

## 使用方式（推荐流程）

### 1. 本地启动

```bash
cp .env.example .env
# 建议：docker compose up -d redis
# SQLite 默认可跑；真数请保持：
#   USE_FIXTURE_DATA=false
#   ALLOW_FIXTURE_FALLBACK=false

# Terminal 1 — API
cd apps/api
export PATH="$HOME/.local/bin:$PATH"
mkdir -p data
uv sync --extra data
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 — Worker（异步分析 / 跟踪；Redis 不可用时 API 会内联执行）
cd apps/api
uv run arq app.worker.WorkerSettings

# Terminal 3 — Web
cd apps/web
cp .env.local.example .env.local
npm install
npm run dev
```

- API 健康检查：http://localhost:8000/v1/health  
- Web：http://localhost:3000  

数据源默认（可改 `.env`）：

- 财务：`akshare_sina → akshare_em → tushare`（无 `TUSHARE_TOKEN` 则跳过）  
- 行情：`akshare_em → akshare_hist → tushare`  
- 年报：巨潮（AkShare）→ 东财公告附件  

### 2. 做一次完整分析

1. 首页输入 `600519` 或「贵州茅台」→ **搜索**。  
2. 点击结果 → 进入 `/runs/...` 等待 `succeeded` / `degraded`。  
3. 自动进入 `/c/600519` 仪表盘。  
4. 先看 **观察结论 + 安全边际 + 风险等级**，再下钻财务 / 估值 / 风险 / Thesis。  
5. 点击叙事条目，核对证据是否来自计算或年报摘录。  
6. 需要改增长、退出 PE、WACC 等：打开 **假设集** → 复制默认集 → 修改 → 用该假设重新分析。  
7. 想持续跟踪：仪表盘点 **加入跟踪**（Worker 定时评估证伪/阈值规则）。

### 3. 怎么读状态

| 状态 | 含义 |
|------|------|
| `succeeded` | 主链路成功 |
| `degraded` | 仍出报告，但有缺数、估值降级或叙事降级等 |
| `failed` | 如金融股模板不支持、真数全失败且禁止 fixture 等 |
| 数据来源含 `fixture_fallback` | 用了演示假数，**不要当真实投研** |

当前范围：**A 股非金融**为主；金融股会直接拒绝；港股仅为薄接入。

---

## 指标与字段怎么理解

下列为 Web 上常见口径。公式细节以 [`docs/职业投顾底层分析逻辑.md`](docs/职业投顾底层分析逻辑.md) 为准；对外展示的评分/估值为**本系统计算**，外部成品指标仅作交叉参考。

### 观察结论（非买卖评级）

由质量、安全边际、PE 分位、风险/一票否决等**规则映射**，例如：

| 代码（示意） | 文案含义 |
|--------------|----------|
| `wait_better_price` | 质量尚可但偏贵 / 安全边际不足 → 等待更好价格 |
| `watch_for_entry` | 可纳入观察，等买点确认 |
| `avoid_until_cleared` | 高风险或否决项 → 回避直至解除 |
| `data_insufficient` | 关键数据不足，不给倾向性结论 |
| `deep_research` / `neutral_monitor` | 值得深研或仅持续跟踪 |

**不会**出现「买入 / 强烈推荐」类荐股用语。

### 财务质量相关

| 展示名 | 含义（简） |
|--------|------------|
| 质量综合 | 财务质量规则分（盈利、成长、现金流、资产负债等加权/聚合） |
| 盈利能力 | 毛利率、净利率、利润率水平与稳定性等 |
| 成长 | 收入/利润等增长（如 CAGR）是否健康 |
| 现金流 | OCF、FCF、OCF/净利润等——利润是否有现金支撑 |
| 资产负债 | 杠杆、有息负债、流动比率等偿债与结构 |
| ROE | 归母净利润 / 权益——资本回报（注意与扣非、平均权益口径） |
| OCF | 经营现金流净额 |
| FCF（质量口径） | 常用 `OCF − CapEx`（与完整 FCFF 估值口径可能不同，报告中会区分） |

缺关键科目时子分可能为空或标 `insufficient_data`，**不会用 AI 补数**。

### 商业 / 护城河 / 治理

| 展示名 | 含义（简） |
|--------|------------|
| 商业 | 年报文本上的商业六问等规则命中；证据不足则低置信 |
| 护城河 | 利润率持续性 + 年报 soft 证据；无证据不强行高分 |
| 治理 | 规则骨架；质押/股东等结构化源仍在加强中 |

质量扩展页可看年报 PDF 抽取是否 `ok`，以及摘录是否绑到 claim。

### Investment Score（综合分）

十一维加权（缺维剔除后**权重归一**），维度包括：商业模式、行业空间、竞争、护城河、盈利、ROE/资本回报、现金流、资产负债、治理、成长、估值与安全边际。  
仪表盘若提示「未覆盖维度」，表示该维无分、不参与加权。

### 估值与安全边际

| 展示名 | 含义 |
|--------|------|
| 现价 | 分析时点收盘价（或约定 `as_of`） |
| PE / PB 分位 | 当前估值在自身历史分位中的位置（0–100，越高通常越贵） |
| Bear / Base / Bull | 三情景价值；**Base 是中枢，不是唯一真理价** |
| 安全边际（相对 Base） | `(Base − 现价) / Base`；为正表示现价低于 Base |
| 相对现价空间 | `(情景价值 − 现价) / 现价`；Bear/Base/Bull 各一档 |
| 估值子分 | 主要反映贵贱与安全边际，需结合质量一起看 |
| 退出 PE 情景 | 前瞻盈利假设 × 退出倍数（假设集可调） |
| DCF（FCFF） | 自由现金流折现；WACC、利润率、再投资等在假设集中可调 |

读法建议：**先看安全边际与分位，再看情景假设是否合理**，不要只盯一个 Base 数字。

### 风险

| 展示名 | 含义 |
|--------|------|
| 风险等级 | 如 low / medium / high（规则聚合） |
| 一票否决 | 极端财务/治理等问题可否决乐观结论 |
| Top 风险 | 当前最重要的风险条目 |
| 证伪条件 | Thesis / 跟踪里「什么情况下逻辑失效」（如 ROE 走弱、安全边际转负、估值极端等） |

### 同业对比

按行业映射拉同业，对比 ROE、估值、安全边际等。行业成分依赖数据源新鲜度；名单异常时以单票深度报告为准。

### 置信度

claim / 子分常见：`high` / `medium` / `low` / `insufficient_data`。  
**`insufficient_data` = 证据不够，不是「很差」。**

---

## 里程碑（实现进度）

- **M1–M5**：搜标的、财务质量、估值/风险、仪表盘与 Thesis、同业与评分、跟踪与 DCF、港股薄接入  
- **V1.1**：假设集写库重跑；数据来源 / fixture 提示  
- **V2.0**：年报抽取 + 商业六问 / soft Moat 证据  
- **V2.1**：完整 FCFF DCF（引擎 `0.7.0`）  

未做（刻意延后）：多专家 Agent / Investment Committee、美股完整接入、金融股专用模板等。

---

## 开发与冒烟

```bash
# 引擎单测
cd packages/engines && uv sync --extra dev && uv run pytest

# V1 冒烟（默认 fixture）
chmod +x scripts/smoke_v1.sh && ./scripts/smoke_v1.sh

# 真数冒烟
LIVE=1 ./scripts/smoke_v1.sh

# 年报 / DCF
./scripts/smoke_v2_docs.sh
./scripts/smoke_v2_dcf.sh
```

Provider 链、年报备选与缺数行为见 [`docs/数据来源与获取.md`](docs/数据来源与获取.md)。
