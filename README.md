# 会员小程序 v1 · 账号注销申请接口

【S3-MINI-088】账号注销申请接口：前置检查、15 天冷静期与撤回。

技术栈：Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16 / Redis（可选）。

## 1. 交付范围

| 交付物 | 位置 |
| --- | --- |
| 模型 | `app/models.py`（`AccountDeactivationRequest`） |
| Alembic 迁移 | `alembic/versions/2026_12_07_0001_create_account_deactivation_requests.py` |
| 4 个接口 | `app/api/deactivation.py` |
| 业务服务 | `app/services/deactivation.py` |
| 前置条件桩 | `app/services/blockers.py` |
| 微信 code 换取桩 | `app/services/wechat.py` |
| 定时任务 | `app/jobs/deactivation_cron.py` |
| 单元测试 | `tests/`（41 条） |
| 证据 | `docs/evidence/`、`docs/checks/ac-states.log` |

## 2. 数据表

表名 `account_deactivation_requests`，统一字段 `id(UUID)` / `org_id` / `site_id` / `created_at` / `created_by` / `updated_at` / `deleted_at`（软删除）。

业务字段：`member_id`、`status`、`reason_code`、`reason_text`（≤200 字）、`cooling_off_until`、`blockers_snapshot`（JSONB）、`processed_at`、`processed_by`、`reject_reason`。

`status` 取值：`submitted`（冷静期中）/ `withdrawn`（已撤回）/ `processing`（处理中）/ `completed`（已完成）/ `rejected`（未通过），由 `ck_adr_status` 约束。
`reason_code` 取值：`NO_LONGER_NEEDED` / `PRIVACY_CONCERN` / `SERVICE_UNSATISFIED` / `OTHER`，由 `ck_adr_reason_code` 约束。

索引：`ix_adr_member_status(member_id, status)`、`ix_adr_cooling_off_until(status, cooling_off_until)`。

## 3. 接口

所有接口从请求头 `X-Member-Id` 取当前登录会员（S2-IAM 接入点，见第 7 节）。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/mini/me/deactivation/precheck` | 前置检查：`blockers` + 3 条 `warnings` + `can_submit` |
| POST | `/api/mini/me/deactivation` | 提交注销申请，进入 15 天冷静期 |
| POST | `/api/mini/me/deactivation/withdraw` | 冷静期内撤回 |
| GET | `/api/mini/me/deactivation` | 查询当前申请状态与 `cooling_off_until` |
| GET | `/api/mini/me/deactivation/flag` | 给登录接口用的 `deactivation_pending` 标记 |

提交接口请求体：

```json
{
  "reason": "NO_LONGER_NEEDED",
  "reason_text": "不再需要会员服务",
  "confirm_text": "确认注销",
  "code": "<wx.login code>"
}
```

状态码约定：

| 场景 | 状态码 | 响应要点 |
| --- | --- | --- |
| `confirm_text` 不等于「确认注销」 | 422 | `code=invalid_request`, `field=confirm_text` |
| code 换得的 openid 与当前账号不一致 | 403 | `code=identity_mismatch` |
| 存在 blockers | 409 | `blockers` 数组 |
| 已有 `submitted` 申请 | 409 | `code=conflict` |
| 冷静期外撤回 | 409 | `code=conflict` |
| 提交成功 | 201 | `request_id` / `status=submitted` / `cooling_off_until` |

校验顺序：`confirm_text` → 微信身份 → blockers → 已有申请。身份校验排在 blockers 之前，避免用他人 code 试探会员状态。

## 4. 事件与定时任务

- 提交成功发出 `deactivation.submitted`；
- 每小时把到期的 `submitted` 转为 `processing` 并发出 `deactivation.ready`。

定时任务两种运行方式，扫描逻辑相同：

```bash
# 方式一：进程内常驻（默认间隔 3600 秒）
python -m app.jobs.deactivation_cron

# 方式二：单轮扫描，由外部调度器（cron / K8s CronJob）每小时调用一次
python -c "from app.jobs.deactivation_cron import run_once; run_once()"
```

生产推荐方式二，避免多副本各自起常驻进程。

事件默认走进程内记录器（单测断言用）；配置 `REDIS_URL` 后改用 Redis 发布，channel 为 `member-space.events.<事件名>`。

## 5. 环境变量

所有配置只从环境变量读取，仓库与文档里不出现具体地址和口令。

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | 是 | 应用连接串 |
| `TEST_DATABASE_URL` | 测试用 | 单元测试连接串（指向独立测试库） |
| `REDIS_URL` | 否 | 配置后事件走 Redis 发布 |
| `WX_APP_ID` / `WX_APP_SECRET` | 否 | 真实微信 code 换取用 |
| `DEACTIVATION_COOLING_DAYS` | 否 | 冷静期天数，默认 15 |

复制 `.env.example` 按部署环境填写。

## 6. 运行与测试

```bash
pip install -r requirements.txt

# 建表（迁移）
alembic upgrade head

# 跑全量单元测试（需要 TEST_DATABASE_URL 指向独立测试库）
python -m pytest tests -v

# 起服务
uvicorn app.main:build_default_app --factory --host <bind-host> --port <port>
```

仓库自带三个取证脚本，产物都在 `docs/evidence/`：

```bash
python scripts/run_tests.py --out docs/evidence/pytest-run.txt
python scripts/capture_api_evidence.py --out docs/evidence/api-capture.json
python scripts/build_ac_check_log.py --out docs/checks/ac-states.log
python scripts/render_ac_overview.py --out docs/evidence/ac-overview.png
```

## 7. 对接点（依赖其它工单的接口桩）

本单依赖 S2-IAM（身份、角色与数据范围）与 S2-CRM（CRM 核心对象），按统一约定先用接口桩实现：

| 依赖 | 当前实现 | 接入方式 |
| --- | --- | --- |
| 登录会员身份 | `app/api/__init__.py` 的 `resolve_current_member`，读请求头 `X-Member-Id` | 替换为 S2-IAM 的令牌解析，返回 member_id |
| 会员绑定的 openid | `DeactivationService._expected_openid`，按 `member_<member_id>` 派生 | 换成 S2-IAM 的会员档案查询 |
| 未结束报名 | `app/services/blockers.py` 的 `StubBlockerChecker.active_signups` | 换成活动模块的未结束报名查询 |
| 未关闭人工咨询 | `StubBlockerChecker.open_handoffs` | 换成咨询/工单模块的未关闭查询 |
| 企业管理员身份 | `StubBlockerChecker.company_admins` | 换成 S2-IAM 的角色判定 |
| 微信 code 换取 openid | `app/services/wechat.py` 的 `StubCodeExchangeClient`（code→openid 映射表） | 替换为 `HttpCodeExchangeClient`，配置 `WX_APP_ID` / `WX_APP_SECRET` |
| 实际删除与匿名化 | 未实现（本单不实现） | 由数据中台侧消费 `deactivation.ready` 事件后执行 |

## 8. 响应隐私

4 个接口的响应不含手机号、邮箱、微信号。实现方式是双保险：

1. 响应模型（`app/schemas.py`）本身不定义这些字段；
2. `app/security.py` 提供递归扫描器 `find_forbidden_keys` 与清洗器 `scrub`，`app/main.py` 的 `PrivacyJSONResponse` 在序列化前统一清洗。

禁止键覆盖 `phone` / `mobile` / `tel` / `email` / `mail` / `wechat` / `openid` / `unionid`（按键名下划线分词后逐词匹配，嵌套结构同样命中）。

## 9. 已知缺口

- 微信 code 换取是接口桩，未接真实微信开放接口。
- 三类 blocker 依赖未接模块，当前按桩数据判定。
- 定时任务未上真实调度器，本单提供单轮入口与进程内循环两种调用方式，由部署方接入 cron 或 K8s CronJob。
- 实际删除与匿名化由数据中台执行，本单不实现，仅发出 `deactivation.ready` 事件。
- 登录会员身份用请求头模拟，S2-IAM 接入后需替换 `resolve_current_member`。
- 撤销申请（`rejected`）与处理完成（`completed`）的写入路径未实现，等待数据中台回执接口。

