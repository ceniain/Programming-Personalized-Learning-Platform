# 编程个性化学习平台安全设计（V1.15）

- 日期：2027-01-01
- 适用版本：V1.15
- 范围：身份认证与权限控制、输入校验与基础防护、代码执行沙箱隔离（进程级）、异常处理与日志审计、数据安全、前端安全与会话管理
- 技术栈：Vue3 + Vite + TypeScript + Element Plus / FastAPI + MySQL + Chroma + Redis（可选降级）

## 1. 背景与现状缺口

| # | 风险点 | 现状 |
|---|---|---|
| 1 | 代码沙箱隔离不足 | 仅 `subprocess + timeout`；学生代码可读取服务器环境变量（`.env`、LLM Key、数据库密码）与任意文件，可发起外联；无内存、进程数限制 |
| 2 | 认证接口无防护 | 登录/注册无失败次数限制与锁定；注册仅校验字符串，密码至少 6 位，无邮箱格式校验 |
| 3 | 高消耗接口无限流 | `/code/run`、`/chat/ask`、`/code/analyze` 无频率限制，可被刷爆 CPU 与 LLM 额度 |
| 4 | 输入与上传无边界 | 代码、问题、stdin 无长度上限；知识库上传一次性读入整个文件，不限制大小，仅校验扩展名 |
| 5 | 跨域与响应头 | CORS 为 `*` 且允许携带凭证；缺少 CSP、X-Frame-Options、X-Content-Type-Options、Referrer-Policy、HSTS |
| 6 | 会话与密钥 | JWT 有效期 24 小时且无法吊销；token 存 localStorage；`SECRET_KEY` 有默认占位值（`.env` 已 gitignore） |
| 7 | 审计与异常 | 管理员操作（禁用、重置密码、删除内容等）无审计日志；全局异常与依赖管理较弱 |

## 2. 方案对比与选型

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| A. 集中式安全层 + 模块化加固（选中） | 后端新增安全中间件（安全头、请求体大小、限流）、CSRF/Cookie 认证依赖、审计模块、沙箱加固模块；路由业务逻辑基本不动 | 改动集中、不易遗漏、结构清晰、可测试 | 需处理依赖注入与测试适配 |
| B. 逐路由装饰器改造 | 每个接口单独加限流、校验、审计装饰器 | 粒度细 | 54 个接口重复多、易漏、维护差 |
| C. 引入第三方组件 | slowapi、ClamAV 等 | 生态成熟 | 多依赖、Redis/ClamAV 环境不可控 |

结论：采用方案 A；沙箱采用进程级加固（当前运行环境为 Windows 且无 Docker）；会话采用 HttpOnly Cookie + CSRF 双提交。

## 3. 身份认证与权限控制

### 3.1 会话载体（HttpOnly Cookie）

- 登录、注册成功后由后端 `Set-Cookie` 写入：
  - `access_token`：HttpOnly、SameSite=Lax、Path=/api、`Secure` 由配置项 `COOKIE_SECURE` 控制（生产 True）、`Max-Age` 与 token 有效期一致。
  - `csrf_token`：非 HttpOnly（供前端读取）、SameSite=Lax、Path=/。
- 新增 `POST /api/v1/auth/logout` 清除上述 Cookie；登出后前端清空用户状态并跳转登录页。
- JWT 载荷增加 `ver`（token_version），`sub` 为用户 ID、`role` 为角色；有效期默认从 1440 分钟缩短为 480 分钟（`ACCESS_TOKEN_EXPIRE_MINUTES` 可调）。

### 3.2 CSRF 防护（双提交 Cookie）

- 前端在 POST / PUT / DELETE / PATCH 请求头携带 `X-CSRF-Token`（值来自 `csrf_token` Cookie）。
- 后端中间件对所有非安全方法校验请求头与 Cookie 一致（`hmac.compare_digest` 常量时间比对），缺失或不一致返回 403。
- SSE（`/chat/ask`）与轮询请求一并携带该请求头。

### 3.3 令牌吊销

- `users` 表新增 `token_version INT NOT NULL DEFAULT 0`（迁移脚本 `backend/scripts/migrate_v115_security.py` 负责新增字段与 `audit_logs` 表）。
- 鉴权依赖校验 `payload.ver == user.token_version`，不匹配返回 401。
- 管理员禁用/启用用户、重置密码、用户修改密码时 `token_version += 1`，旧令牌立即失效。
- `deps.py` 优先读取 Cookie；保留 `Authorization: Bearer` 兼容（`ALLOW_BEARER_TOKEN`，默认开启，供脚本/自动化测试使用，可配置关闭）。

### 3.4 认证防护

- 邮箱格式校验（Pydantic 邮箱校验）。
- 密码策略：至少 8 位且同时包含字母与数字；注册、管理员重置密码、用户改密统一校验。
- 管理员重置密码接口取消默认 `123456`，必须显式传入符合策略的新密码。
- 登录失败限制：同一邮箱 + IP 在 10 分钟内失败 5 次锁定 15 分钟，返回 429 与中文提示；计数优先使用 Redis，Redis 不可用时降级为进程内内存计数。
- 登录失败文案统一为“邮箱或密码错误”，避免账号枚举。

### 3.5 权限控制

- 已确认管理员端全部路由使用 `require_admin`。
- 学生端资源（临时计划导入、问答验证轮询、留言、答题记录）复核归属校验，越权返回 403，不存在返回 404。
- 新增越权与未认证回归测试。

## 4. 输入校验与基础防护

### 4.1 字段边界

| 接口/字段 | 上限 |
|---|---|
| 代码 `code` | ≤ 30000 字符 |
| stdin | ≤ 10000 字符 |
| 提问 `question` | ≤ 2000 字符 |
| `history` | ≤ 4 轮 |
| 测试用例 | ≤ 100 条，单条 input/expected ≤ 2000 字符 |
| `language` | 白名单枚举 |

### 4.2 请求体与跨域

- 请求体大小中间件：普通接口 1MB，上传接口 20MB，超限返回 413。
- CORS 改为配置白名单（`CORS_ORIGINS`，默认 `http://localhost:5173,http://127.0.0.1:5173`），`allow_credentials=True`，收窄 methods 与 headers。

### 4.3 安全响应头中间件

- `Content-Security-Policy`：`default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'`
- `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: strict-origin-when-cross-origin`、`Permissions-Policy` 最小化；HTTPS 场景追加 `Strict-Transport-Security`。

### 4.4 上传安全（知识库）

- 扩展名白名单 + 文件头魔数校验（PDF `%PDF`；docx 为 ZIP 且含 `word/`；md/txt 需可 UTF-8 解码）。
- 流式分块写入磁盘，单文件上限 20MB；随机文件名保存。
- 删除文档（单删/批量删）同步删除磁盘文件；上传接口仅管理员可用。
- SQL 注入复核：全部使用 SQLAlchemy 参数化查询（含关键字模糊查询），补充测试。

## 5. 代码执行沙箱隔离（进程级）

### 5.1 环境与文件隔离

- 子进程环境变量白名单：仅继承 `PATH`、`SYSTEMROOT`、`TEMP`、`TMP`、`LANG` 等最小集合；不继承 `.env` 内容（`SECRET_KEY`、`LLM_API_KEY`、`DATABASE_URL` 等）。
- 每次运行独立临时目录作为工作目录，运行结束销毁；Python 使用 `-I -B` 隔离模式。

### 5.2 资源限制与进程回收

- Windows：通过 ctypes 创建 Job Object，限制内存（256MB）、活跃进程数（1），超限或超时终止整个作业（进程树）。
- POSIX：使用 `setrlimit`（RLIMIT_AS、RLIMIT_CPU、RLIMIT_FSIZE、RLIMIT_NPROC）降级实现。
- 超时后杀进程树，避免子进程逃逸残留。
- stdout/stderr 超过 64KB 截断并标记截断；全局并发信号量限制同时运行数（默认 2）。

### 5.3 审计补充

- 对 Python 学生代码轻量 AST 扫描，检测 `socket`、`subprocess`、`os.system` 等外联/命令执行调用并记入运行审计字段；仅记录不阻断，避免误伤正常代码。

### 5.4 边界说明

进程级隔离无法做到绝对的文件系统与网络隔离，设计中将“容器/低权限账户隔离”列为后续演进方向；当前重点覆盖密钥泄露、资源耗尽、进程逃逸三类风险。

## 6. 异常处理与日志审计

- 全局异常处理器：未捕获异常返回 `{"detail": "服务器内部错误", "trace_id": "..."}`，堆栈仅写入服务端日志；参数校验错误统一中文提示。
- 日志脱敏过滤器：对 `password`、`token`、`authorization`、`cookie`、`api_key` 等字段掩码；登录失败只记录邮箱与 IP，不记录密码。
- 审计日志表 `audit_logs`：`id`、`actor_id`、`action`、`target_type`、`target_id`、`detail`（JSON 文本）、`ip`、`user_agent`、`created_at`。
- 统一写入函数 `write_audit()`，覆盖：管理员登录、禁用/启用用户、重置密码、课程/知识点/题目增删改、知识库上传/删除/批量删除、留言回复；以及登录失败、触发限流等安全事件。

## 7. 数据安全

- 启动校验：`SECRET_KEY` 不得为默认占位且长度 ≥ 32，否则抛出明确启动错误（测试环境可通过配置覆盖）；`.env.example` 注明生成方式。
- 密码使用 bcrypt 哈希存储；接口输出不含 `password_hash`（回归确认）。
- 上传文件不暴露静态访问路径；错误信息不泄露服务器绝对路径；删除文档同步删除磁盘文件。
- 敏感配置只从 `.env` 读取，启动日志不打印任何密钥；文档补充数据库最小权限账号与生产 HTTPS 部署建议。

## 8. 前端安全与会话管理

- `store/user.ts` 不再将 token 存入 localStorage；用户信息通过 `GET /auth/me` 恢复；退出调用 `POST /auth/logout` 并清空状态。
- axios 开启 `withCredentials`，请求拦截器自动附加 `X-CSRF-Token`，统一处理 401 跳转登录。
- AI 答疑流式请求、验证轮询等 fetch/SSE 请求携带凭证与 CSRF 头。
- 前端已确认无 `v-html` / `innerHTML`，配合 CSP 进一步降低 XSS 风险。

## 9. 测试与验收

- 新增 `backend/tests/test_security.py`：未登录 401、越权 403、缺 CSRF 403、Cookie 属性、禁用/改密后旧令牌失效、登录限流 429、上传超限与伪造扩展名拒绝、安全响应头存在、非法来源 CORS 被拒、沙箱读不到密钥环境变量、死循环超时被杀、输出截断。
- 既有 73 个后端测试适配 Cookie 认证后全部通过。
- 前端 `npm run build` 通过；提供 `backend/scripts/verify_security.py` 验证脚本。
- 需求文档补充 V1.15 安全设计章节；完成后提交推送 GitHub。
