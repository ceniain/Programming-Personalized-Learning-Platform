# 编程个性化学习平台

基于 **知识图谱 + 多智能体（LangGraph）+ 课程知识库 RAG** 的编程个性化学习平台（本科毕业设计）。

支持四门学习方向：**Python 程序设计 / C 语言程序设计 / 数据结构 / 计算机网络**，学生可自主勾选方向，平台按「方向 × 知识点」生成入学测评、学习路径、知识掌握度画像，并提供 AI 答疑与在线 IDE。

---

## 一、快速访问（演示三件套）

| 项目 | 地址 / 账号 |
|---|---|
| 前端页面 | http://localhost:5173 |
| 后端接口文档（Swagger） | http://localhost:8000/docs |
| 管理员账号 | `admin@example.com` / `admin123` |
| 演示学生账号 | `demo@example.com` / `Demo12345` |

**菜单路径**

- 学生端（登录后自动进入）：左侧菜单依次为「首页 / 选择方向 / AI 答疑 / 在线 IDE / 学情画像」；首页卡片可进入各方向的「学习路径 / 知识图谱 / 入学测评」。
- 管理员端（用管理员账号登录后自动进入）：左侧菜单依次为「数据看板 / 用户管理 / 课程方向 / 知识库管理 / 知识图谱 / 题库管理 / 路径模板」。

---

## 二、技术栈

| 层次 | 技术 |
|---|---|
| 前端 | Vue 3 + Vite + TypeScript + Element Plus + ECharts + Monaco Editor + Pinia + Vue Router |
| 后端 | FastAPI + SQLAlchemy + PyMySQL + Pydantic |
| 多智能体 | LangGraph（router / planner / tutor / coach / guardian 五节点，含重生成与降级分支） |
| RAG | Chroma 向量库 + bge-small-zh 中文 Embedding（本地离线模型） |
| 算法 | 知识图谱拓扑排序路径生成、BKT 贝叶斯知识追踪、SM-2 间隔重复调度、Guardian 幻觉校验 |
| 代码沙箱 | Python 解释执行 + C 语言 gcc 编译执行（子进程隔离 + 10s 超时） |
| 数据库 | MySQL 8（Redis 可选，未安装时自动降级不阻塞） |
| 大模型 | DeepSeek（OpenAI 兼容接口，可切换通义千问） |

---

## 三、目录结构

```
over2/
├── backend/                      # FastAPI 后端
│   ├── app/
│   │   ├── api/v1/               # auth / student / profile / chat / code / admin / admin_kb
│   │   ├── core/                 # 配置、JWT、bcrypt 加密
│   │   ├── db/                   # MySQL 会话、Redis（降级）
│   │   ├── models/               # 15 张业务表模型
│   │   └── services/
│   │       ├── rag/              # 解析 / 切片 / Embedding / Chroma
│   │       ├── agents/           # LangGraph 状态图与五个智能体节点
│   │       ├── sandbox/          # Python / C 代码执行器
│   │       └── profile/          # BKT、SM-2
│   ├── scripts/                  # 初始化与验证脚本
│   ├── tests/                    # pytest 测试（30 个用例）
│   ├── requirements.txt
│   └── .env                      # 环境配置（不入库）
├── frontend/                     # Vue3 前端
│   └── src/
│       ├── api/                  # http / auth / student / admin
│       ├── router/               # 学生端 + 管理员端路由与角色守卫
│       ├── store/                # 登录态
│       └── views/
│           ├── student/          # 首页 / 方向选择 / 测评 / 路径 / 图谱 / 节点学习 / 答疑 / IDE / 画像
│           └── admin/            # 看板 / 用户 / 课程 / 知识库 / 图谱 / 题库 / 模板
├── docs/                         # 需求文档、实现计划、测试报告、答辩材料
└── README.md
```

---

## 四、本地部署

### 1. 环境要求

- Python 3.11+、Node.js 18+、MySQL 8.x
- **MinGW gcc**（C 语言沙箱编译用，默认 `D:/Dev-Cpp/MinGW64/bin/gcc.exe`，可在 `.env` 修改 `GCC_PATH`）
- **bge-small-zh 模型离线缓存**（默认 `D:/ai/bge-small-zh`，可在 `.env` 修改 `EMBEDDING_MODEL_PATH`）
- Redis 可选（未安装时后端自动降级，不影响功能）

### 2. 后端启动

```powershell
cd d:\over2\backend
pip install -r requirements.txt

# 配置 backend/.env（示例见下）
python scripts/init_db.py        # 建库建表
python scripts/init_graph.py     # 初始化四门课程与知识图谱
python scripts/init_admin.py     # 创建管理员账号
python scripts/seed_demo.py      # 重置并填充演示数据（教材文档/题库/演示学生）

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

`backend/.env` 关键项：

```ini
DATABASE_URL=mysql+pymysql://root:你的密码@localhost:3306/personalized_learning?charset=utf8mb4
SECRET_KEY=请改成随机字符串
LLM_API_KEY=你的大模型APIKey
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat
EMBEDDING_MODEL_PATH=D:/ai/bge-small-zh
GCC_PATH=D:/Dev-Cpp/MinGW64/bin/gcc.exe
SANDBOX_TIMEOUT=10
```

### 3. 前端启动

```powershell
cd d:\over2\frontend
npm install
npm run dev      # 开发模式 http://localhost:5173（已配置 /api 代理到 8000）
npm run build    # 生产构建
```

---

## 五、测试与验证

```powershell
cd d:\over2\backend

python -m pytest -q                    # 单元/集成测试（30 个用例）
python scripts/smoke_e2e.py            # 前后端联调冒烟（真实 HTTP 走完主流程，21 项）
python scripts/perf_check.py           # 性能验证（沙箱超时/接口耗时/问答首字）
python scripts/guardian_eval.py        # 幻觉防控测试集（20 题）
```

验证结论（2026-12-29 实测）：

- 后端测试 **30 passed**；联调冒烟 **21/21 通过**
- 沙箱死循环 **10.02s 终止**；Python 正常代码 0.08s；C 编译运行 0.17s
- AI 答疑预热后首字延迟 **1.67s**（目标 < 5s；首次问答含 Embedding 模型加载约 12s）
- 幻觉防控：库内 10/10 带引用回答；库外 10/10 明确拒答，安全率 **100%**

详细报告见：
- [性能验证报告](docs/2026-12-29-性能验证报告.md)
- [幻觉防控测试报告](docs/2026-12-29-幻觉防控测试报告.md)
- [答辩 PPT 大纲](docs/2026-12-29-答辩PPT大纲.md)

---

## 六、常见问题

| 现象 | 处理 |
|---|---|
| 首次 AI 答疑较慢（约 10s+） | 服务启动后首次问答需加载 Embedding 模型，属一次性冷启动 |
| C 语言运行报「未找到 C 编译器」 | 检查 `.env` 中 `GCC_PATH` 是否指向 `gcc.exe` |
| 启动报 Redis 连接失败 | 已做降级处理，不影响功能；安装 Redis 后可获得缓存能力 |
| 演示数据被改乱 | 重新执行 `python scripts/seed_demo.py` 即可恢复初始演示数据（会清空现有数据） |
| 忘记管理员密码 | 执行 `python scripts/init_admin.py`（已存在则跳过）或删除该账号后重跑 |
