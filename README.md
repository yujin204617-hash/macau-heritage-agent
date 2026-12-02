<div align="center">

# 澳遗智游 · Macau Heritage Agent

**一座城的记忆，一位懂它的向导。**

一个跑在本地的澳门文化遗产智能体：会自己查资料、算路线、辨传说，也会承认不知道。

约 31 万字知识库 · 1007 个可溯源段落 · 离线可用 · 无需 pip install

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#快速开始)
[![No deps](https://img.shields.io/badge/dependencies-none%20(optional%20Starlette)-3fb950)](#快速开始)
[![Offline](https://img.shields.io/badge/offline-ready-important)](#快速开始)
[![Code: MIT](https://img.shields.io/badge/code-MIT-blue)](LICENSE)
[![Content: CC BY-NC-SA 4.0](https://img.shields.io/badge/content-CC%20BY--NC--SA%204.0-lightgrey)](LICENSE-CONTENT.md)

<img src="assets/screenshots/welcome.webp" alt="欢迎页" width="860">

</div>

---

## 目录

- [它解决什么问题](#它解决什么问题)
- [六个模块](#六个模块)
- [快速开始](#快速开始)
- [它是怎么工作的](#它是怎么工作的)
- [知识库](#知识库)
- [HTTP 接口](#http-接口)
- [多语言](#多语言)
- [与官方「一键智慧游澳门」的差异](#与官方一键智慧游澳门的差异)
- [目录结构](#目录结构)
- [已知局限](#已知局限)
- [文档索引](#文档索引)
- [引用与许可](#引用与许可)

## 它解决什么问题

澳门历史城区总面积约 **1.23 km²**，核心区只有 **0.16 km²**，由 **8 个广场前地 + 22 处被评定的不动产**组成；
2025 年入境旅客 **4,007 万人次**，其中 **58.7% 不过夜**、平均逗留 **1.1 日**（数据来源：澳门统计暨普查局）。

空间极小、客流极大、停留极短。游客拿到的是碎片攻略，管理者缺的是可解释的数据，而「保护」常常只出现在标语里。
这个智能体把三件事接在一起：

1. **讲准** —— 知识库人工策展，段落级溯源，检索不到就直说没有；
2. **讲全** —— 每处遗产同时呈现「看点」与「它正承受的压力」；
3. **讲完能走** —— 直接生成可打印的半日 / 一日 / 两日路线。

## 六个模块

| 模块 | 说明 |
| --- | --- |
| **对话** | 意图识别 → 遗产卡 / 深度档案 / 定位导航 / BM25 检索 / 可选大模型；每次回答附来源与「保护提示」 |
| **遗产图谱** | 收录 38 处遗产，按类型筛选；点开即得价值、保护现状与风险 |
| **地图** | 红黄绿人流分级，点标记看详情；问路后把路线画在图上（离线示意底图 / 实景卫星图可切换） |
| **路线规划** | 5 个主题 × 半日 / 一日 / 两日 × 3 种节奏，按经纬度算步行时间，输出时间轴，可打印 |
| **保护议题** | 2 项制度 + 9 个争议议题：事实、争议、可行建议三段式 |
| **课堂小测** | 自动出题与判分，可用于课堂互动 |

### 三种不太常见的做法

1. **会自己查**：模型先判断要查什么，再调用工具（遗产档案 / 距离 / 行程 / 人流 / 规矩 / 检索），最后用自己的话回答。
2. **讲得出细节**：20 份深度档案，每份含现场细节、历史脉络、传说与史实之辨、官方 / 学者 / 居民三种说法。
3. **分得清冷热**：按人流强度给 30 处遗产分级，能生成「冷热交替」动线，而不是只推热门。

<div align="center">
<img src="assets/screenshots/chat.webp" alt="对话界面" width="700">
</div>

| 路线规划 | 深度档案 |
| :---: | :---: |
| <img src="assets/screenshots/route.webp" alt="路线规划" width="380"> | <img src="assets/screenshots/deep.webp" alt="深度档案" width="380"> |

## 快速开始

```bash
git clone https://github.com/yujin204617-hash/macau-heritage-agent.git
cd macau-heritage-agent
python run.py
```

浏览器会自动打开 <http://127.0.0.1:8848>。也可以双击 **`启动.bat`**（Windows）或执行 **`bash start.sh`**（macOS / Linux）。

- 需要 **Python 3.10+**，**不需要 pip install**：没有 Starlette / Uvicorn 时会自动退回纯标准库服务器，功能完整，只是少了流式输出。
- 端口被占用会自动顺延（8848 → 8849 …）；也可指定：`python run.py --port 9000`。
- 强制使用标准库服务器：`python run.py --simple`。

### 可选：接上大模型

不填 Key 也能用，全部功能走本地知识库，完全离线。填了 Key，则由模型负责「说话」，事实仍然来自工具。

```bash
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY
```

也可以在界面右上角 **⚙ 模型设置** 里填写（仅当次运行有效）。

### 可选：流式输出

```bash
pip install "starlette" "uvicorn[standard]"
```

## 它是怎么工作的

```
浏览器（HTML/CSS/原生 JS，无框架、无构建；地图用本地 Leaflet）
    │  fetch + SSE
    ▼
Python 本地服务（Starlette + Uvicorn；缺失时用 http.server 兜底）
    │
    ├── DeepSeek（计划 + 写作）──► 6 个本地工具
    │        │                         ├─ get_heritage     遗产卡 + 深度档案
    │        │                         ├─ get_route        距离 / 走法 / 顺路点
    │        │                         ├─ plan_itinerary   半日到两日
    │        │                         ├─ get_crowd        热区 / 冷区
    │        │                         ├─ get_etiquette    法规与礼仪
    │        │                         └─ search_knowledge BM25 检索
    │        ▼
    ├── 数字审计：回答里的数字必须能在工具结果里找到
    └── 降级：模型 / 网络失败 → 本地模板引擎（不白屏）
```

**语言归模型，事实归工具。** 同一个问题两次措辞会不同，这是「像人说话」的代价；数字不会变，因为它来自工具。
输出后再做一道数字审计：回答中出现的数字若在工具结果里找不到对应项，就退回本地模板重写。

| 保证 | 做法 |
| --- | --- |
| 不编造 | 检索不到就不答，明确说「知识库未收录」 |
| 可核查 | 每个答案带 `sources`（段落 id、标题、来源链接） |
| 数字可信 | 数字只来自工具结果，输出后审计 |
| 不白屏 | 模型失败 → 本地模板；Starlette 缺失 → 标准库服务器；瓦片失败 → 离线底图 |

## 知识库

知识库是人工策展的 JSON 卡片 + Markdown 长文，不是爬来的网页：

| 内容 | 数量 |
| --- | --- |
| 遗产条目（含看点、价值、保护现状、风险） | 38 |
| 深度档案（现场细节 / 历史脉络 / 传说与史实之辨 / 三种说法） | 20 |
| 非物质文化遗产 | 66 |
| 美食 | 35 |
| 保护议题（制度 2 + 争议 9） | 20 |
| 街道与街区 | 35 |
| 本地风俗与规矩（靠左行驶、斑马线、禁烟…） | 12 |
| 居民记忆（街市、茶楼、老铺口述） | 8 |
| 常见问答 FAQ | 100 |
| 专题长文 | 38 |
| 学术观点卡 | 20 |
| 主题叙事线 | 12 |
| 非遗实践地点 / 非遗项目 | 36 / 98 |
| 可检索段落 | **1007** |
| 总字数（结构化字段 + 长文） | **约 31 万字** |

- **检索**：自写 BM25 + 中文字符二元组，不引入向量库与分词词典；段落级溯源。
- **校验**：`python tools/kb_lint.py` 检查字段完整性与引用；`python tools/kb_report.py` 输出规模统计。
- **数据表**：`data/澳门文化遗产数据总表.xlsx`（7 个工作表：遗产清单、人流分级、交通距离、非遗清单、知识库统计、文献列表、数据来源）。

主要来源：澳门特别行政区政府文化遗产网（wh.gov.mo）、澳门文化遗产网（culturalheritage.mo）、
澳门新闻局（gcs.gov.mo）、统计暨普查局（dsec.gov.mo）、第 11/2013 号法律与第 4/2024 号行政法规。
完整清单与「待核实项」见 [docs/05-资料与数据来源.md](docs/05-资料与数据来源.md)。

<div align="center">
<img src="assets/screenshots/heritage.webp" alt="遗产卡片" width="560">
</div>

## HTTP 接口

所有接口都是本地 JSON，页面本身就是第一个调用者；`/api/search`、`/api/route` 可以直接用来做答辩演示。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查与知识库规模 |
| GET | `/api/kb`、`/api/sites`、`/api/food`、`/api/ich` | 知识库统计与卡片 |
| GET | `/api/issues`、`/api/stats`、`/api/life`、`/api/storylines`、`/api/scholars` | 议题、数据、民生、叙事线、观点卡 |
| GET | `/api/deep`、`/api/deep/{sid}` | 深度档案列表 / 单篇 |
| GET | `/api/quiz`、`/api/themes` | 课堂小测、路线主题 |
| POST | `/api/search` | 检索（`{"q": "...", "k": 5}`） |
| POST | `/api/route` | 路线规划（主题 / 天数 / 节奏） |
| POST | `/api/path` | 「我在 A，想去 B」的定位导航 |
| POST | `/api/chat` | 对话，SSE 流式 |

## 多语言

| 语言 | 界面 | 回答 | 说明 |
| --- | --- | --- | --- |
| 中文 | ✅ | ✅ 全量 | 默认，模型主导 |
| English | ✅ | ✅ 20 处遗产 + 3 份深度 + 导航 / 人流 / 规矩 | 离线可用，人工撰写，不是机翻 |
| Português | ✅ | ⚠️ 需模型翻译 | 有 Key 时把策展内容翻成葡语；无 Key 自动退回英文并提示 |
| 粤语提问 | — | ✅ 可识别 | 「點去」「喺邊」「幾遠」等会正确路由 |

右上角切换语言，回答与界面文案同步。

<div align="center">
<img src="assets/screenshots/en.webp" alt="英文界面" width="600">
</div>

<div align="center">
<img src="assets/screenshots/map.webp" alt="人流地图" width="620">
</div>

## 与官方「一键智慧游澳门」的差异

2025 年 11 月，澳门旅游局与高德上线「一键智慧游澳门」：3D 数字孪生、AI 行程规划、酒店餐饮门票预订、打车扫码，
强在**行前规划与交易闭环**。本项目不做交易、不做导航级地图，做的是它不覆盖的三件事：
**遗产深度、保护视角、可溯源与离线**。官方解决「怎么去、订什么」，这里解决「到了之后看懂什么、该守什么规矩」。

## 目录结构

```
macau-heritage-agent/
├─ run.py                    启动入口：优先 Starlette，缺失时退回标准库服务器
├─ 启动.bat / start.sh        一键启动（Windows / macOS·Linux）
├─ .env.example              可选：DeepSeek API Key 模板
├─ app/
│  ├─ server.py              路由 + SSE 流式
│  ├─ simple_server.py       纯标准库兜底服务器
│  ├─ kb.py                  知识库加载与段落切分
│  ├─ rag.py                 BM25 + 中文字符二元组 + 覆盖率校验
│  ├─ llm.py                 意图识别、三层应答、模型调用与数字审计
│  ├─ agent.py               工具调用循环：计划 → 工具 → 组织语言
│  ├─ geo.py                 距离、步行 / 打车时间、位置识别
│  ├─ trip.py                「我在 A，想去 B」的行程回答
│  ├─ deep.py                深度档案、人流、街道、规矩
│  ├─ planner.py             路线规划算法
│  ├─ i18n.py                界面与回答的多语言文案
│  └─ quiz.py                课堂小测题库
├─ knowledge/                JSON 知识卡 + 38 篇 Markdown 长文
│  ├─ sites.json / ich.json / food.json / protection.json / tourism.json
│  ├─ ich_practice.json      非遗实践地点与项目
│  ├─ deep/                  深度档案、观点卡、叙事线
│  ├─ life/                  街道、本地规矩、居民记忆
│  ├─ expand/                增补条目
│  ├─ i18n/                  英文等语种的策展内容
│  └─ docs/                  01–38 专题长文
├─ data/                     数据总表 xlsx（可当答辩材料）
├─ docs/                     讲稿、答辩 Q&A、技术说明、数据来源
├─ web/                      前端：index.html + app.js + styles.css + 本地 Leaflet
├─ assets/screenshots/       README 截图（已压缩为 webp）
└─ tools/                    构建与校验脚本（数据表、遗产地图、PPT、知识库 lint）
```

> 为控制仓库体积，以下内容**不进版本库**（见 `.gitignore`）：`research/`（文献 PDF 与底图 shapefile，约 30 MB）、
> 汇报用的 `pdf` / `pptx`、`_local/`（临时脚本与素材）、`.env`。
> 克隆下来即可运行，缺少的都只是构建素材。

## 已知局限

- **人流分级是估算**：依据公开报道与现场观察，不是官方实时数据；
- **地图是示意底图**：点位来自知识卡坐标，不是街道级导航，未接实时路况与巴士线路；
- 未接入实时客流与预约接口，错峰建议仍是规则驱动；
- 粤语、葡语提问支持有限；
- 内容为课程规模，公开使用前建议请领域专家审校。

## 文档索引

| 文档 | 内容 |
| --- | --- |
| [讲稿](docs/01-讲稿.md) | 16 页 · 约 9 分钟 |
| [答辩 Q&A](docs/02-答辩Q%26A.md) | 16 个常见提问 |
| [演示脚本与应急预案](docs/03-演示脚本与应急预案.md) | 演示流程、断网 / 模型挂了怎么办 |
| [技术架构说明](docs/04-技术架构说明.md) | 模块划分与关键设计 |
| [资料与数据来源](docs/05-资料与数据来源.md) | 官方渠道、链接、待核实项 |
| [文献综述](docs/06-文献综述.md) | 14 篇参考文献的核心观点 |
| [智能体设计](docs/07-智能体设计.md) | 意图路由、工具定义、答复模板 |
| [地图接入说明](docs/08-地图接入说明.md) | 瓦片来源、GCJ-02 校准、离线回退 |

## 引用与许可

- **代码**（`run.py`、`app/`、`web/`、`tools/`）采用 [MIT License](LICENSE)。
- **知识库与文档内容**（`knowledge/`、`docs/`、`assets/`、`data/`）采用
  [CC BY-NC-SA 4.0](LICENSE-CONTENT.md)：署名—非商业性使用—相同方式共享。

如果这个项目对你有帮助，欢迎引用：

```bibtex
@misc{macau-heritage-agent,
  title  = {澳遗智游 · Macau Heritage Agent: 一个可溯源的澳门文化遗产智能体},
  author = {澳遗智游项目组},
  year   = {2026},
  url    = {https://github.com/yujin204617-hash/macau-heritage-agent}
}
```

> 项目起始于 2026 年秋季「文化遗产保护与旅游开发运营」课程作业，之后持续补充知识库与工程实现。
> 内容中的史实、数据均标注来源，但难免有疏漏——发现问题欢迎开 issue。
