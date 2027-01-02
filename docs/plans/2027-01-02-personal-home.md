# 个人主页功能 Implementation Plan

> **For Codex:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.
> **执行约定（用户要求）：** 严格按阶段推进（阶段一 P0 → 阶段二 P1 → 阶段三 P2 可选）；每阶段完成后必须运行测试并通知用户，获得明确同意后才能进入下一阶段；同步更新需求文档；阶段完成后提交 GitHub。
> **执行进度（2027-01-02）：** 阶段一（P0）Task 1-7 已完成并推送 GitHub（提交 `dbdfc1b`）；阶段二（P1）Task 8-10 已完成并推送（提交 `d7f0e56`）；阶段三（P2 学习目标、收藏、错题本、笔记、偏好设置）已完成并通过测试、构建与浏览器验收。

**Goal:** 为平台增加独立的个人主页（账号资料、头像、修改密码、退出其他设备）以及学习名片、成就徽章、最近学习足迹与安全概览。

**Architecture:** 后端在现有 Cookie+CSRF 鉴权体系上扩展 `users` 资料字段与 `/auth/*` 接口，新增聚合服务输出个人主页数据；前端新增 `/student/account` 与 `/admin/account` 页面，侧栏用户区作为入口，头像与昵称在 store 中同步刷新。

**Tech Stack:** Vue3 + Vite + TypeScript + Element Plus / FastAPI + SQLAlchemy + MySQL + Pillow / pytest + httpx

---

## 阶段一（P0）：账号基础

### Task 1: 用户字段迁移与模型扩展

**Files:**
- Modify: `backend/app/models/user.py`
- Modify: `backend/app/schemas/auth.py`
- Create: `backend/scripts/migrate_v117_personal_home.py`
- Test: `backend/tests/test_account.py`

**Step 1: 写失败测试（先验证字段缺失）**

在 `tests/test_account.py` 写入 fixture/helper 后添加：

```python
def test_me_returns_profile_fields():
    c = TestClient(app)
    email = _email("acct_me")
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345", "nickname": "小明"})
    assert r.status_code == 200
    r = c.get("/api/v1/auth/me")
    assert r.status_code == 200
    data = r.json()
    assert "avatar_url" in data and "bio" in data and "created_at" in data
```

**Step 2: 运行并确认失败**

Run: `cd backend; pytest tests/test_account.py::test_me_returns_profile_fields -q`
Expected: FAIL（返回体缺少 avatar_url/bio/created_at）

**Step 3: 实现模型与迁移**

`models/user.py` 的 `User` 增加：

```python
bio = Column(String(100), nullable=True)
avatar_url = Column(String(255), nullable=True)
preferences_json = Column(Text, nullable=True)
```

（文件顶部从 sqlalchemy 导入 `Text`。）

`scripts/migrate_v117_personal_home.py` 参照 `migrate_v116_kb_feedback.py`：

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlalchemy import text
from app.db.session import engine

with engine.begin() as conn:
    cols = {row[0] for row in conn.execute(text("SHOW COLUMNS FROM users"))}
    for col, ddl in {
        "avatar_url": "VARCHAR(255) NULL",
        "bio": "VARCHAR(100) NULL",
        "preferences_json": "TEXT NULL",
    }.items():
        if col not in cols:
            conn.execute(text(f"ALTER TABLE users ADD COLUMN {col} {ddl}"))
print("users profile columns ready")
```

运行迁移：`cd backend; python scripts/migrate_v117_personal_home.py`

`schemas/auth.py` 的 `UserOut` 增加：

```python
avatar_url: str | None = None
bio: str | None = None
created_at: datetime | None = None
```

（从 `datetime` 导入 `datetime`；`from_attributes` 会自动序列化。）

**Step 4: 运行测试通过**

Run: `cd backend; pytest tests/test_account.py::test_me_returns_profile_fields -q`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/app/models/user.py backend/app/schemas/auth.py backend/scripts/migrate_v117_personal_home.py backend/tests/test_account.py
git commit -m "feat(account): 用户表新增头像/签名/偏好字段与迁移"
```

---

### Task 2: 昵称与签名修改接口（PATCH /auth/profile）

**Files:**
- Modify: `backend/app/schemas/auth.py`
- Modify: `backend/app/api/v1/auth.py`
- Test: `backend/tests/test_account.py`

**Step 1: 写失败测试**

```python
def test_update_profile_and_validation():
    c = TestClient(app)
    email = _email("acct_profile")
    c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    csrf = c.cookies.get("csrf_token")
    r = c.patch("/api/v1/auth/profile", json={"nickname": "明明", "bio": "今天也要变好一点"},
                headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    assert r.json()["nickname"] == "明明" and r.json()["bio"] == "今天也要变好一点"
    bad = c.patch("/api/v1/auth/profile", json={"nickname": "a"}, headers={"X-CSRF-Token": csrf})
    assert bad.status_code == 422, bad.text
```

**Step 2: 运行并确认失败**

Run: `pytest tests/test_account.py::test_update_profile_and_validation -q`
Expected: FAIL（404）

**Step 3: 实现**

`schemas/auth.py` 新增：

```python
class ProfileUpdateRequest(BaseModel):
    nickname: str | None = Field(default=None, min_length=2, max_length=20)
    bio: str | None = Field(default=None, max_length=60)

    @field_validator("nickname")
    @classmethod
    def check_nickname(cls, v):
        if v is None:
            return v
        v = v.strip()
        if len(v) < 2:
            raise ValueError("昵称长度需为 2~20 个字符")
        return v

    @field_validator("bio")
    @classmethod
    def check_bio(cls, v):
        if v is None:
            return v
        v = v.strip()
        if len(v) > 60:
            raise ValueError("签名不能超过 60 个字符")
        return v
```

`api/v1/auth.py` 新增：

```python
@router.patch("/profile", response_model=UserOut)
def update_profile(body: ProfileUpdateRequest, request: Request,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.nickname is not None:
        user.nickname = body.nickname
    if body.bio is not None:
        user.bio = body.bio
    db.commit()
    db.refresh(user)
    write_audit(db, actor_id=user.id, action="profile_update", target_type="user",
                target_id=user.id, ip=_client_ip(request),
                user_agent=request.headers.get("user-agent"))
    return user
```

**Step 4: 测试通过并 Commit**

Run: `pytest tests/test_account.py::test_update_profile_and_validation -q`
Expected: PASS

```bash
git add backend/app/schemas/auth.py backend/app/api/v1/auth.py backend/tests/test_account.py
git commit -m "feat(account): 支持修改昵称与个人签名"
```

---

### Task 3: 头像预设、上传、读取与恢复默认

**Files:**
- Create: `backend/app/services/avatar_service.py`
- Modify: `backend/app/api/v1/auth.py`
- Modify: `backend/app/schemas/auth.py`
- Test: `backend/tests/test_account.py`
- Create: `frontend/src/assets/avatars/`（6 个预设头像，PNG/SVG，后续前端任务使用）

**Step 1: 写失败测试**

```python
def test_avatar_preset_upload_and_reset(tmp_path):
    c = TestClient(app)
    email = _email("acct_avatar")
    c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    csrf = c.cookies.get("csrf_token")
    h = {"X-CSRF-Token": csrf}
    r = c.put("/api/v1/auth/avatar/preset", json={"preset_id": "mint-1"}, headers=h)
    assert r.status_code == 200 and r.json()["avatar_url"] == "preset:mint-1"
    bad = c.put("/api/v1/auth/avatar/preset", json={"preset_id": "../etc"}, headers=h)
    assert bad.status_code == 422
    # 伪造图片被拒绝
    fake = c.post("/api/v1/auth/avatar", headers=h,
                  files={"file": ("a.png", b"not an image", "image/png")})
    assert fake.status_code == 400
    # 合法小图上传成功
    from PIL import Image
    import io
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (213, 234, 227)).save(buf, "PNG")
    ok = c.post("/api/v1/auth/avatar", headers=h,
                files={"file": ("ok.png", buf.getvalue(), "image/png")})
    assert ok.status_code == 200 and ok.json()["avatar_url"].startswith("file:")
    r = c.delete("/api/v1/auth/avatar", headers=h)
    assert r.status_code == 200 and r.json()["avatar_url"] is None
```

**Step 2: 运行并确认失败**

Run: `pytest tests/test_account.py::test_avatar_preset_upload_and_reset -q`
Expected: FAIL（404）

**Step 3: 实现**

`avatar_service.py`：

```python
import io, os, uuid
from pathlib import Path
from PIL import Image

AVATAR_DIR = Path(__file__).resolve().parents[2] / "uploads" / "avatars"
PRESETS = {"mint-1", "mint-2", "pink-1", "pink-2", "brown-1", "cream-1"}
MAX_BYTES = 2 * 1024 * 1024

def validate_and_save_avatar(user_id: int, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError("头像不能超过 2MB")
    # 魔数校验
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data[:3] == b"\xff\xd8\xff"
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")):
        raise ValueError("仅支持 JPG/PNG/WebP 图片")
    try:
        im = Image.open(io.BytesIO(data))
        im.verify()
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        im = im.resize((256, 256), Image.LANCZOS)
    except Exception:
        raise ValueError("图片文件损坏或格式不支持")
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{user_id}_{uuid.uuid4().hex}.png"
    path = AVATAR_DIR / name
    im.save(path, "PNG", optimize=True)
    return f"file:{name}"

def remove_avatar_file(avatar_url: str | None) -> None:
    if not avatar_url or not avatar_url.startswith("file:"):
        return
    name = avatar_url.removeprefix("file:")
    if "/" in name or "\\" in name or ".." in name:
        return
    p = AVATAR_DIR / name
    if p.is_file():
        p.unlink(missing_ok=True)

def avatar_file_path(avatar_url: str | None) -> Path | None:
    if not avatar_url or not avatar_url.startswith("file:"):
        return None
    name = avatar_url.removeprefix("file:")
    if "/" in name or "\\" in name or ".." in name:
        return None
    p = AVATAR_DIR / name
    return p if p.is_file() else None
```

`schemas/auth.py` 新增：

```python
class AvatarPresetRequest(BaseModel):
    preset_id: str = Field(..., max_length=32)
```

`auth.py` 新增路由：
- `PUT /auth/avatar/preset`：校验 `preset_id in PRESETS` 否则 422，清理旧文件，`user.avatar_url = f"preset:{preset_id}"`，写审计 `avatar_update`，返回 `UserOut` 或 `{"avatar_url": ...}`；
- `POST /auth/avatar`：参数 `file: UploadFile = File(...)`，读取 `await file.read(MAX_BYTES + 1)`，调用 `validate_and_save_avatar`，成功后删除旧头像文件再保存新值，写审计 `avatar_update`；
- `DELETE /auth/avatar`：清理旧文件、置空 `avatar_url`；
- `GET /auth/avatar/me`：返回 `FileResponse(path, media_type="image/png")`，无文件返回 404；只允许当前登录用户读取自己的文件，避免路径穿越；
- 注册/更新资料响应统一带 `avatar_url`（`UserOut` 已含）。

**Step 4: 测试通过并 Commit**

Run: `pytest tests/test_account.py::test_avatar_preset_upload_and_reset -q`
Expected: PASS

```bash
git add backend/app/services/avatar_service.py backend/app/api/v1/auth.py backend/app/schemas/auth.py backend/tests/test_account.py
git commit -m "feat(account): 头像预设、上传、读取与恢复默认接口"
```

---

### Task 4: 退出其他设备接口

**Files:**
- Modify: `backend/app/api/v1/auth.py`
- Test: `backend/tests/test_account.py`

**Step 1: 写失败测试**

```python
def test_logout_others_keeps_current_session():
    c1, c2 = TestClient(app), TestClient(app)
    email = _email("acct_others")
    pw = "abc12345"
    c1.post("/api/v1/auth/register", json={"email": email, "password": pw})
    c2.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert c2.get("/api/v1/auth/me").status_code == 200
    csrf = c1.cookies.get("csrf_token")
    r = c1.post("/api/v1/auth/logout-others", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    assert c1.get("/api/v1/auth/me").status_code == 200
    assert c2.get("/api/v1/auth/me").status_code == 401
```

**Step 2: 运行并确认失败**

Run: `pytest tests/test_account.py::test_logout_others_keeps_current_session -q`
Expected: FAIL（404）

**Step 3: 实现**

`auth.py`：

```python
@router.post("/logout-others")
def logout_others(request: Request, response: Response,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.token_version = int(user.token_version or 0) + 1
    db.commit()
    token = create_access_token(user.id, user.role, user.token_version)
    _set_auth_cookies(response, token)
    write_audit(db, actor_id=user.id, action="auth_logout_others", target_type="user",
                target_id=user.id, ip=_client_ip(request),
                user_agent=request.headers.get("user-agent"))
    return {"ok": True}
```

**Step 4: 测试通过并 Commit**

Run: `pytest tests/test_account.py::test_logout_others_keeps_current_session -q`
Expected: PASS

```bash
git add backend/app/api/v1/auth.py backend/tests/test_account.py
git commit -m "feat(account): 退出其他设备并保留当前会话"
```

---

### Task 5: 前端头像资源、API 与 store

**Files:**
- Create: `frontend/src/assets/avatars/preset-*.png`（mint-1/mint-2/pink-1/pink-2/brown-1/cream-1）
- Modify: `frontend/src/api/auth.ts`
- Modify: `frontend/src/store/user.ts`

**Step 1: 生成 6 张预设头像**

用 PIL 生成 256×256 薄荷/粉/棕纯色底 + 几何/字母图案 PNG，存 `frontend/src/assets/avatars/`，与后端 `PRESETS` 对应。

**Step 2: 扩展 `api/auth.ts`**

```ts
export interface UserOut {
  id: number; email: string; role: string; nickname?: string | null; status?: number
  avatar_url?: string | null; bio?: string | null; created_at?: string | null
}
export function updateProfile(payload: { nickname?: string; bio?: string }) {
  return http.patch('/auth/profile', payload)
}
export function updateAvatarPreset(preset_id: string) {
  return http.put('/auth/avatar/preset', { preset_id })
}
export function uploadAvatar(file: File) {
  const fd = new FormData(); fd.append('file', file)
  return http.post('/auth/avatar', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
}
export function resetAvatar() { return http.delete('/auth/avatar') }
export function logoutOthers() { return http.post('/auth/logout-others') }
```

**Step 3: `store/user.ts`**

`UserInfo` 增加 `avatar_url?: string | null; bio?: string | null`；新增 `updateUser(patch: Partial<UserInfo>)`；现有 `setAuth` 保持。

**Step 4: 验证与 Commit**

Run: `cd frontend; npm run build`
Expected: 构建成功

```bash
git add frontend/src/assets/avatars frontend/src/api/auth.ts frontend/src/store/user.ts
git commit -m "feat(account): 前端个人资料 API 与用户 store 扩展"
```

---

### Task 6: 学生端/管理端个人主页页面与入口

**Files:**
- Create: `frontend/src/views/student/Account.vue`
- Create: `frontend/src/views/admin/Account.vue`（或复用组件 `components/AccountSettings.vue`）
- Modify: `frontend/src/router/index.ts`
- Modify: `frontend/src/views/student/Layout.vue`
- Modify: `frontend/src/views/admin/Layout.vue`
- Modify: `frontend/src/styles/theme.css`（头像样式 `.avatar-img` 等）

**Step 1: 路由**

`router/index.ts` 学生端 children 增加：

```ts
{ path: 'account', name: 'account', component: () => import('../views/student/Account.vue') },
```

管理员端增加：

```ts
{ path: 'account', name: 'admin-account', component: () => import('../views/admin/Account.vue') },
```

**Step 2: 侧栏与顶部入口**

两个 `Layout.vue`：
- 头像展示改为：

```html
<img v-if="avatarSrc" :src="avatarSrc" class="avatar avatar-img" alt="头像" />
<span v-else class="avatar">{{ initial }}</span>
```

`avatarSrc` 计算：`avatar_url === 'preset:mint-1'` 映射到导入的预设图；`file:` 时使用 `/api/v1/auth/avatar/me`（axios blob 或直接 img src 带 Cookie 同源 Vite 代理）；否则空。
- `.aside-user` 添加点击跳转到 `/student/account` 或 `/admin/account`，`cursor: pointer`；
- 顶部 `.nickname` 也改为可点击跳转。

**Step 3: `Account.vue`（学生端 P0 先展示账号资料与安全，P1 再补学习名片区域）**

区块：
1. 页面标题「个人主页」
2. 账号资料卡：当前头像预览、昵称输入框、签名输入框、保存按钮（`updateProfile` 成功后 `store.updateUser` + ElMessage）
3. 头像设置：6 个预设头像网格（点击即 `updateAvatarPreset`）、本地文件选择（校验类型/2MB，`uploadAvatar`）、恢复默认按钮（`resetAvatar`）
4. 修改密码表单：原密码/新密码/确认新密码（校验一致、≥8位且含字母数字），调用现有 `changePassword`（`api/auth.ts` 已存在），成功提示
5. 退出其他设备按钮：确认后 `logoutOthers`，提示“其他设备已全部退出，当前设备保持登录”
6. 管理员 `Account.vue` 复用相同结构，不包含学习名片/徽章

样式严格使用主题变量（薄荷/棕/奶白/粉、小圆角、无渐变/无阴影装饰）。

**Step 4: 手动验证 + 构建 + Commit**

Run: `cd frontend; npm run build`
Expected: 构建成功；浏览器验证：登录 → 点击侧栏头像进入个人主页 → 修改昵称/签名 → 侧栏同步 → 切换预设头像/上传头像 → 改密 → 退出其他设备。

```bash
git add frontend/src/views/student/Account.vue frontend/src/views/admin/Account.vue frontend/src/router/index.ts frontend/src/views/student/Layout.vue frontend/src/views/admin/Layout.vue frontend/src/styles/theme.css
git commit -m "feat(account): 学生/管理员个人主页与侧栏入口"
```

---

### Task 7: 阶段一回归与验收

Run:
- `cd backend; pytest -q`（期望全部通过）
- `cd backend; python scripts/verify_security.py`（期望 11/11 PASS，若因新增脚本改动需同步适配）
- `cd frontend; npm run build`

更新需求文档 V1.17（个人主页 P0），提交并推送 GitHub。
阶段一结束后向用户汇报结果，等待确认后再进入阶段二。

---

## 阶段二（P1）：个人主页展示

### Task 8: 聚合服务 `account_overview.py`

**Files:**
- Create: `backend/app/services/account_overview.py`
- Modify: `backend/app/api/v1/student.py`
- Test: `backend/tests/test_account.py`

**Step 1: 写失败测试**

```python
def test_account_overview_structure_and_auth():
    c = TestClient(app)
    email = _email("acct_overview")
    c.post("/api/v1/auth/register", json={"email": email, "password": "abc12345"})
    r = c.get("/api/v1/student/account/overview")
    assert r.status_code == 200, r.text
    data = r.json()
    for k in ("user", "stats", "badges", "recent", "security"):
        assert k in data
    assert len(data["badges"]) == 6
    # 未登录不可访问
    assert TestClient(app).get("/api/v1/student/account/overview").status_code == 401
```

**Step 2: 运行并确认失败**

Run: `pytest tests/test_account.py::test_account_overview_structure_and_auth -q`
Expected: FAIL（404）

**Step 3: 实现聚合**

`account_overview.py` 中 `build_overview(db, user)`：
- `user`：UserOut 字段；
- `stats`：
  - `streak_days`：复用 `api/v1/profile.py` 中连续天数计算逻辑（抽为公共函数，避免重复代码）；
  - `mastered_kps`：查询 `UserCourseEnrollment` 下 `PathNode.mastery >= 90` 的 `kp_id` 去重数（`PathNode` 需 join `LearningPath` 限定当前用户）；
  - `passed_problems`：`AnswerRecord` 该用户 `is_correct == True`（或通过字段，按实际模型字段）按题目 id 去重计数；
  - `qa_count`：`QaLog` 该用户计数；
  - `onboarding_done`：`Profile`/现有入学测评记录中该用户已完成的方向数（按实际表结构取数）。
- `badges`：固定 6 项，根据上述统计/作答/复习记录计算 `earned`：
  - `first_onboarding`（启程之星）：`onboarding_done >= 1`
  - `streak_3`（小有所成）：`streak_days >= 3`
  - `streak_7`（坚持不懈）：`streak_days >= 7`
  - `master_10`（知识达人）：`mastered_kps >= 10`
  - `first_problem`（首次通过）：`passed_problems >= 1`
  - `first_review`（温故知新）：复习记录存在完成项（按 SM-2 复习记录判断；若当前无完成记录表，退回 `PathNode.review_count >= 1` 或等价字段，实现时以实际模型为准）
- `recent`：合并 `AnswerRecord`（最新作答/通过）、`CodeRun`、`QaLog` 等最近记录，按时间倒序取 8 条，统一 `{type, title, time, link}`；每类查询异常时 try/except 返回空列表，不影响整体；
- `security`：`status`，从 `AuditLog` 查最近 `login_success` / `admin_login` 的 `created_at` 作为 `last_login_at`，最近 `auth_change_password` 作为 `password_changed_at`。

`student.py` 增加：

```python
@router.get("/account/overview")
def account_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_overview(db, user)
```

**Step 4: 测试通过并 Commit**

Run: `pytest tests/test_account.py::test_account_overview_structure_and_auth -q`
Expected: PASS

```bash
git add backend/app/services/account_overview.py backend/app/api/v1/student.py backend/tests/test_account.py
git commit -m "feat(account): 个人主页概览聚合接口（学习名片/徽章/足迹/安全）"
```

---

### Task 9: 前端个人主页展示区

**Files:**
- Modify: `frontend/src/api/student.ts`
- Modify: `frontend/src/views/student/Account.vue`

**Step 1: API 类型**

`student.ts` 新增：

```ts
export interface AccountBadge { key: string; name: string; desc: string; icon: string; earned: boolean }
export interface AccountOverview {
  user: { id: number; email: string; nickname: string | null; bio: string | null; avatar_url: string | null; created_at: string | null }
  stats: { streak_days: number; mastered_kps: number; passed_problems: number; qa_count: number; onboarding_done: number }
  badges: AccountBadge[]
  recent: { type: string; title: string; time: string; link?: string }[]
  security: { status: number; last_login_at: string | null; password_changed_at: string | null }
}
export function getAccountOverview() { return http.get('/student/account/overview') }
```

**Step 2: `Account.vue` 展示区**

按顺序渲染：
1. 顶部学习名片：头像/昵称/签名/加入时间/已选方向；统计 5 项小卡片（连续学习天数、掌握知识点、通过题目、AI 答疑、完成测评方向）；
2. 账号资料与头像设置（Task 6 已做）；
3. 成就徽章墙：`badges` 网格，`earned` 绿薄荷展示，未获得灰态并展示 `desc`；图标使用 `star.webp`/`cupcake.webp`/`flower.webp` 根据 `icon` 字段映射；
4. 最近学习足迹：列表 8 条，带类型标签、标题、时间，`link` 可点击跳转；空时展示 `succulent.webp`；
5. 账号安全概览：邮箱、状态、注册时间、上次登录、上次修改密码 + 修改密码与退出其他设备操作。

**Step 3: 浏览器验收 + 构建 + Commit**

Run: `cd frontend; npm run build`
Expected: 构建成功；浏览器验证：学习名片统计显示、徽章墙彩色/灰态、足迹列表与跳转、安全概览时间显示、无足迹时多肉空状态、未登录访问跳转登录页。

```bash
git add frontend/src/api/student.ts frontend/src/views/student/Account.vue
git commit -m "feat(account): 个人主页学习名片、徽章墙、学习足迹与安全概览"
```

---

### Task 10: 阶段二回归与验收

Run:
- `cd backend; pytest -q`
- `cd frontend; npm run build`
- `python scripts/verify_security.py`

更新需求文档 V1.17（个人主页 P1），提交推送 GitHub；汇报并等待用户确认是否进入阶段三。

---

## 阶段三（P2）：学习增强（已完成）

**后端**
- 新建 `models/user_favorite.py`（`user_favorites`：user_id/target_type/target_id 唯一）、`models/user_note.py`（`user_notes`：user_id/kp_id 唯一，content ≤5000 字）；迁移脚本 `scripts/migrate_v118_stage3.py` 幂等建表。
- `services/preferences.py`：`users.preferences_json` 默认值 `daily_target=5`、`weekly_target=5`、`ai_style=detailed`、`show_decorations=True`，`goal_progress` 统计今日完成题目数（去重）与本周学习天数（周一至周日，作答/代码运行日期去重），`style_instruction` 提供三种 AI 风格提示词。
- `api/v1/student_extras.py`（前缀 `/student`，已在 `main.py` 注册）：
  - `GET/PUT /preferences` 读取/保存目标与偏好（写 `preferences_update` 审计），返回 `progress`；
  - `GET/POST /favorites`、`DELETE /favorites/{target_type}/{target_id}` 收藏题目/知识点（幂等、校验目标存在、仅本人可操作）；
  - `GET /mistake-book` 汇总未通过过的错题（按题目去重，后续答对自动移出）与到期 SM-2 复习节点；
  - `GET /notes`、`GET/PUT/DELETE /notes/{kp_id}` 笔记增删改查（空内容等同删除，用户隔离）。
- `student.py`：`/problems` 与 `/knowledge/{kp_id}` 返回 `favorited` 状态；`chat.py`/`state.py`/`tutor.py` 将学生 `ai_style` 注入 Tutor 提示词。

**前端**
- `api/student.ts` 新增偏好、收藏、错题本、笔记 API 与类型；`utils/decor.ts` 与 `theme.css` 实现装饰开关（`html.hide-decor img[aria-hidden='true']`）；学生端 `Layout.vue` 登录后拉取偏好并恢复装饰状态。
- `Dashboard.vue` 新增今日/本周目标进度条与“调整目标”入口。
- `ProblemList.vue` 新增题目收藏按钮；`NodeLearn.vue` 新增知识点收藏按钮与“我的笔记”编辑区（保存/清空）。
- 新建 `components/account/GoalPanel.vue`、`PreferencePanel.vue`、`FavoritesPanel.vue`、`MistakePanel.vue`、`NotesPanel.vue`；`views/student/Account.vue` 改为标签页（学习档案/学习目标/我的收藏/错题本/学习笔记/偏好设置/账号设置），支持 `?tab=` 定位。
- 测试：`backend/tests/test_extras.py` 覆盖偏好边界与进度、收藏幂等/越权、错题本汇总、笔记增删改查与用户隔离；前端 `npm run build`；浏览器验收五个功能与装饰开关。

---

## 验收命令总表

```powershell
# 后端
cd d:\over2\backend
python scripts/migrate_v117_personal_home.py
pytest tests/test_account.py -q
pytest -q
python scripts/verify_security.py

# 前端
cd d:\over2\frontend
npm run build

# 推送
cd d:\over2
git -c http.sslVerify=false push origin main
```

## V1.21 后续调整（2027-01-02）
- 学习笔记从个人主页标签页迁出，改为知识点学习页右下角悬浮球（frontend/src/components/NoteBall.vue）。
- 笔记面板支持按章节（当前课程知识点）选择与保存，背景使用 frontend/src/assets/notepad.png。
- 保留既有 user_notes 按知识点/章节存储接口，个人主页移除「学习笔记」标签页与旧 NotesPanel 组件。

## V1.22 补充（2027-01-02）
- 知识点学习页新增粉色 AI 答疑悬浮球（frontend/src/components/AiBall.vue），与笔记悬浮球并排，面板互斥；支持快捷提问、流式回答、参考片段与完整页面入口。
- 笔记面板新增「全部笔记」统一查看，复用 GET /api/v1/student/notes，支持搜索及跳转章节。

## V1.23 补充（2027-01-02）
- AI 答疑悬浮球改用与编程答疑助手一致的卡通形象（ai-idle/ai-thinking/ai-answer/ai-angry 四态），支持拖拽、点击展开/收起与棕色可拖动标题栏面板。
- 保留快捷提问、流式回答、参考片段与完整页面入口，与笔记悬浮球保持互斥。
