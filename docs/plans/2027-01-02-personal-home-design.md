# 个人主页功能设计文档

- 日期：2027-01-02
- 适用版本：V1.17
- 范围：账号基础（P0）、个人主页展示（P1）、可选学习增强（P2）
- 技术栈：Vue3 + Vite + TypeScript + Element Plus / FastAPI + MySQL + Chroma + Redis（可选降级）
- 需求状态：已与用户确认完整清单与分期（P0 → P1 → P2）；阶段一 P0、阶段二 P1 与阶段三 P2 均已按计划落地（2027-01-02）；V1.21 调整：学习笔记从个人主页标签页迁出为知识点学习页悬浮球，按章节保存并以 notepad.png 为背景，个人主页移除「学习笔记」标签页；V1.22 补充：知识点学习页增加 AI 答疑悬浮球与笔记悬浮球并列，笔记面板增加「全部笔记」统一查看（搜索与跳转章节）；V1.23 调整：AI 答疑悬浮球改为与编程答疑一致的卡通形象（可拖拽、四态切换、标题栏可拖动面板）

## 1. 背景与定位

平台已有「学情画像」页（`/student/profile`，展示 BKT 掌握度雷达图、复习计划、学习行为诊断），但缺少真正的「个人主页」：

- 用户无法修改头像、昵称、个性签名；
- 后端已有 `POST /api/v1/auth/change-password`，但前端没有入口；
- 侧栏用户区只展示首字母圆形头像，不能进入个人账号页；
- 没有展示学习成就、最近学习足迹和账号安全概览。

定位区分：

- **个人主页**：回答“我是谁”——账号资料、头像、学习名片、成就、足迹、安全设置；
- **学情画像**：回答“我学得怎么样”——知识掌握度、复习计划、行为诊断。

两者互不替代，个人主页作为新路由独立存在。

## 2. 方案选型

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| A. 轻量账号设置页 | 仅头像、昵称、签名、改密、退出其他设备 | 工作量最小 | 缺少“个人主页”的展示感 |
| B. 标准个人主页（选中） | A + 学习名片、成就徽章墙、最近学习足迹、安全概览 | 完整且贴合平台定位，答辩展示效果好 | 需要新增资料字段与聚合接口 |
| C. 完整社交型 | 公开主页、关注、私信、自定义背景 | 社交属性强 | 偏题、隐私与工作量不可控 |

结论：采用方案 B，并按 P0/P1/P2 分期。

## 3. 数据模型

### 3.1 `users` 表新增字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `avatar_url` | VARCHAR(255) NULL | 头像标识：`preset:<id>` 预设，或 `file:<filename>` 上传文件 |
| `bio` | VARCHAR(100) NULL | 个人签名，最多 60 字符（预留长度） |
| `preferences_json` | TEXT NULL | P2 偏好设置（AI 回答风格、是否显示装饰） |

P0 迁移脚本：`backend/scripts/migrate_v117_personal_home.py`，使用 `SHOW COLUMNS` 幂等新增字段。

`token_version`、`nickname`、`email`、`created_at`、`status` 复用现有字段。`last_login_at` / `password_changed_at` 不新增列，安全概览从 `audit_logs` 聚合查询（`login_success` / `auth_change_password`）获取。

### 3.2 头像存储

- 预设头像：前端 `frontend/src/assets/avatars/preset-*.png|svg`，6~8 个薄荷/粉/棕配色图案；DB 存 `preset:<id>`（白名单校验）。
- 上传头像：保存在 `backend/uploads/avatars/`，文件名 `<user_id>_<uuid>.png`，DB 存 `file:<filename>`；仅允许 JPG/PNG/WebP、≤2MB，校验扩展名 + 文件魔数 + PIL 验证并裁剪压缩为 256×256 PNG；读取时走需登录接口，禁止路径穿越；替换/删除时清理旧文件。
- 未设置头像时返回 `null`，前端使用昵称首字母 + 薄荷底色兜底。

## 4. 后端接口设计

基础前缀 `/api/v1`，全部走 Cookie 会话与 CSRF 中间件，关键操作写审计日志。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/auth/me` | 扩展返回 `avatar_url`、`bio`、`created_at` |
| PATCH | `/auth/profile` | 修改昵称（2~20 字）、签名（≤60 字） |
| POST | `/auth/avatar` | 上传头像 multipart（field: file），返回最新 `avatar_url` |
| PUT | `/auth/avatar/preset` | 选择预设头像 `{preset_id}`，白名单校验 |
| DELETE | `/auth/avatar` | 恢复默认头像，清理上传文件 |
| GET | `/auth/avatar/{user_id}` | 读取当前登录用户头像二进制（需登录，禁止读取他人或按 filename 访问） |
| POST | `/auth/logout-others` | `token_version += 1` 后为当前会话重新签发 Cookie，其他设备下线 |
| GET | `/student/account/overview` | P1：返回个人主页聚合数据 |

### 4.1 学习名片与概览数据（P1）

`GET /student/account/overview` 返回结构：

```json
{
  "user": {"id": 1, "email": "...", "nickname": "...", "bio": "...", "avatar_url": "...", "created_at": "..."},
  "stats": {
    "streak_days": 3,
    "mastered_kps": 12,
    "passed_problems": 5,
    "qa_count": 20,
    "onboarding_done": 1
  },
  "badges": [
    {"key": "first_onboarding", "name": "启程之星", "desc": "完成任意一门入学测评", "icon": "star", "earned": true}
  ],
  "recent": [
    {"type": "submission", "title": "通过题目：两数之和", "time": "2027-01-02 10:00:00", "link": "/student/code?problem_id=1"}
  ],
  "security": {
    "status": 1,
    "last_login_at": "2027-01-02 09:00:00",
    "password_changed_at": null
  }
}
```

统计口径：

- `streak_days`：复用 `profile.py` 现有连续学习天数计算；
- `mastered_kps`：该用户已选方向下 `path_nodes.mastery >= 90` 去重知识点数；
- `passed_problems`：该用户通过过的不同题目数（作答记录去重）；
- `qa_count`：`qa_logs` 中该用户提问数；
- `onboarding_done`：已完成入学测评的方向数；
- 徽章规则（实时计算，不单独建表）：
  - `first_onboarding` 启程之星：完成任意一门入学测评
  - `streak_3` 小有所成：连续学习 ≥3 天
  - `streak_7` 坚持不懈：连续学习 ≥7 天
  - `master_10` 知识达人：掌握 ≥10 个知识点
  - `first_problem` 首次通过：通过第一道编程题
  - `first_review` 温故知新：完成一次到期复习
- 最近足迹：合并作答提交、代码运行通过、复习完成、AI 答疑、知识点学习记录，按时间倒序取 8 条；查询失败或某类表缺失时降级忽略，不影响主页其余内容。

### 4.2 安全设计

- 头像上传复用 `upload_guard.py` 校验思路并新增图片类型支持：扩展名 + 魔数（JPEG `FF D8 FF`、PNG `89 50 4E 47`、WebP `RIFF....WEBP`）+ PIL 完整解码验证；超过 2MB 拒绝；
- 签名、昵称仅作为纯文本存储，前端插值渲染，不做 HTML 注入；
- 所有修改类接口受 CSRF 双提交保护；`logout-others` 写 `auth_logout_others` 审计，`auth/profile` 写 `profile_update` 审计，头像变更写 `avatar_update` 审计；
- 头像读取接口只允许读取当前登录用户自己的头像，不接受任意文件名参数，避免路径穿越；
- 预设头像 ID 使用白名单，非法值返回 422。

## 5. 前端设计

### 5.1 路由与入口

- 学生端新增 `/student/account`（`views/student/Account.vue`），菜单不新增大项，侧栏用户区头像与昵称改为可点击进入；顶部昵称同样可点击进入；
- 管理端新增 `/admin/account`（复用同一账号资料与安全设置组件或精简版 `views/admin/Account.vue`），不展示学习名片与徽章；
- 侧栏头像组件优先显示 `avatar_url` 对应图片，未设置时回退昵称首字母。

### 5.2 页面布局

学生端个人主页（扁平薄荷生巧主题，与现有 UI 保持一致）：

1. **顶部学习名片**：左侧大头像（可点击更换）、昵称、签名、加入时间、已选方向标签；右侧统计卡（连续学习天数、掌握知识点、通过题目、AI 答疑、完成测评方向）。
2. **账号资料卡**：修改昵称、修改签名、头像切换（预设头像网格 + 上传本地图片 + 恢复默认）。
3. **成就徽章墙**：6 枚徽章网格，已获得彩色展示，未获得置灰并显示达成条件；复用现有装饰图 `star.webp` / `cupcake.webp` / `flower.webp`。
4. **最近学习足迹**：列表展示 8 条，带类型标签、标题、时间、跳转链接；空状态用 `succulent.webp`。
5. **账号安全**：邮箱、账号状态、注册时间、上次登录时间、上次修改密码时间；修改密码弹窗/表单；退出其他设备按钮（确认弹窗 + 结果提示）。

### 5.3 状态同步

- `user store` 保存 `avatar_url`、`bio`；资料或头像更新成功后调用 `setAuth`/局部更新，使侧栏、顶部标题、欢迎语即时刷新；
- 修改密码成功后当前会话由后端重新签发 Cookie，前端无需重新登录；
- 退出其他设备成功后提示“其他设备已全部退出，当前设备保持登录”。

## 6. 分期与验收

| 阶段 | 范围 | 验收标准 |
|---|---|---|
| 第一阶段（P0） | 用户字段迁移、头像（预设+上传+恢复默认）、昵称/签名修改、修改密码、退出其他设备、侧栏入口与 `/student/account`、管理员 `/admin/account` | 上传非法文件/超限被拒绝；预设白名单生效；昵称/签名边界校验；改密后旧 Cookie 令牌失效、当前会话继续有效；退出其他设备后另一会话 401、当前仍 200；侧栏头像与昵称即时更新；全量后端测试与前端构建通过 |
| 第二阶段（P1） | `/student/account/overview` 聚合接口、学习名片统计、成就徽章墙、最近学习足迹、安全概览、头像上传/访问接入学习页 | 统计口径与既有 BKT/作答数据一致；6 枚徽章条件判定正确；无足迹时空状态正常；接口未登录 401、不能读取他人数据；页面构建与浏览器验收通过 |
| 第三阶段（P2，可选） | 学习目标、我的收藏、错题本、学习笔记、AI/装饰偏好 | 按需确认后另行设计表结构与接口，不影响 P0/P1 |

## 7. 测试计划

- 后端新增 `tests/test_account.py`：资料修改校验、头像预设白名单、伪造图片/超限上传拒绝、上传后读取头像、删除头像清理文件、`logout-others` 令牌吊销、概览统计与徽章判定、越权访问 401；
- 前端构建 `npm run build` + 浏览器验收：头像上传与预设切换、侧栏同步、改密、退出其他设备提示、主页各卡片与空状态；
- 回归：后端全量 `pytest -q` 保持通过，既有安全验收脚本继续通过。

## 8. 明确不做的内容

- 邮箱验证码换绑（需要 SMTP 服务）；
- 公开个人主页、关注、私信、自定义背景（超出学习平台定位）；
- 复杂主题商城与多皮肤系统。
