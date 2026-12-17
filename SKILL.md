---
name: puti-workbuddy-score
display_name: 菩提WorkBuddy积分助手
display_name_en: Puti WorkBuddy Score
description: "WorkBuddy 积分全自动助手：每日自动签到领积分（幂等）、派猫猫旅行闭环（早上派出、4 小时后自动领取旅行积分）、连续登录 7/14/28 天档位自动兑换奖励（新增能力，服务端标记 available 时自动 redeem）。基于 totorosir-workbuddy-score 二次开发（内置其 MIT-0 引擎做登录态解密），单脚本 auto_daily.py 完成编排。触发词：自动签到、每日签到、签到领积分、连登兑换、连续登录奖励、7天奖励、14天奖励、28天奖励、派猫猫旅行、旅行积分、领取旅行奖励、积分全自动、每日积分任务。"
description_zh: "WorkBuddy 积分全自动助手：①每日自动签到（幂等）；②派猫猫旅行闭环（早上派出、4 小时后自动领取旅行积分，先领后派）；③连续登录 7/14/28 天档位自动兑换奖励（服务端返回 available 时自动 redeem，这是相对积分助手新增的能力）。基于 totorosir-workbuddy-score 二次开发（内置其 MIT-0 引擎完成登录态解密），单脚本编排三项任务，配合定时自动化即可全自动积分收割。"
description_en: "WorkBuddy credit auto-harvest skill: (1) idempotent daily auto check-in; (2) Buddy travel loop — dispatch in the morning, auto-claim travel credits about 4 hours later, claim-then-depart; (3) auto-redemption of 7/14/28-day consecutive-login streak rewards — redeems when the server marks a tier available (a capability the upstream skill lacks). Built on totorosir-workbuddy-score (vendored MIT-0 engine for login-state decryption), orchestrated by a single script auto_daily.py for fully automated credit harvesting."
category: automation
version: 1.0.0
author: 菩提墨
agent_created: true
visibility: private
license: MIT-0
metadata:
  openclaw:
    emoji: "💰"
    requires:
      bins:
        - python3
      env: []
allowed-tools: Bash
---

# 菩提WorkBuddy积分助手（签到 + 派猫猫旅行 + 连登兑换）

单脚本完成三件事，配合 WorkBuddy 定时自动化实现「积分全自动收割」：

1. **每日自动签到**：`POST /v2/billing/meter/daily-checkin`，幂等，重复执行不重复发奖。
2. **派猫猫旅行闭环**：早上派出（`depart`），4 小时后自动领取旅行积分（`claim`），先领后派、不丢积分。
3. **连续登录 7/14/28 天档位自动兑换**：检查当月连续登录天数，达到档位且服务端标记 `available` 时自动调用兑换接口（**这是相对 `totorosir-workbuddy-score` 新增的能力**）。

---

## 一、何时使用

用户出现以下意图时调用本技能：

- **签到类**：自动签到、每日签到、帮我签到、签到领积分。
- **旅行类**：派猫猫旅行、派 Buddy 去旅行、旅行积分、领旅行奖励、收猫。
- **连登奖励类**：连登兑换、连续登录奖励、7 天 / 14 天 / 28 天奖励、连续奖励领取、活跃地图兑换。
- **全自动类**：积分全自动、每日积分任务、积分收割。

---

## 二、前置条件

1. **内置引擎（自包含）**：登录态解密与基础接口调用由 `scripts/buddy_station.py` 提供（源自 `totorosir-workbuddy-score`，MIT-0，见 `scripts/NOTICE.md`），无需额外安装上游技能；脚本 `find_engine()` 也会优先用内置引擎，并可用 `WORKBUDDY_SCORE_ENGINE` 环境变量覆盖。
2. **用户已登录 WorkBuddy 客户端**（本机存在登录态文件 `workbuddy-desktop.info`）。找不到时停止并提示登录。
3. **Python 3.8+ 标准库**（无第三方依赖）。

---

## 三、命令

脚本位置：`<skill-dir>/scripts/auto_daily.py`（用户级 `~/.workbuddy/skills/puti-workbuddy-score/scripts/auto_daily.py`）。

| 意图 | 命令 |
|---|---|
| 每日任务（签到 + 连登兑换 + 旅行先领后派） | `python3 <skill-dir>/scripts/auto_daily.py --mode daily` |
| 领取任务（连登兑换 + 旅行仅领取不派遣） | `python3 <skill-dir>/scripts/auto_daily.py --mode collect` |
| 机器可读 JSON | 追加 `--json` |

**两种模式的区别**：`daily` 会执行签到并允许「派出」旅行；`collect` 只领取已到达的旅行积分、不派遣，用于「4 小时后收猫」。

---

## 四、连登兑换接口（本技能新增能力）

连登奖励按**当月连续登录天数**统计（`streak.days` 每月重置），三档：`7d / 14d / 28d`。

- **查询**：`GET https://www.workbuddy.cn/activity/growth/streak`
  - 返回 `streak.days`（当月连续天数）、`streak.next_tier` / `next_tier_remaining`（下一档及缺口）、
    `redemption_status.tier_7d_status / tier_14d_status / tier_28d_status`（每档 `available` 可兑 / `claimed` 已兑 / `locked` 未解锁）、
    `redemption_status.tiers[]`（每档 `tier / days / credit / energy / cards / chances`）。
- **兑换**：`POST https://www.workbuddy.cn/activity/growth/redeem`，body `{"tier": "7d"|"14d"|"28d", "client_token": "<随机uuid>"}`。
  - **`client_token` 必传**，否则服务端返回 `400 invalid redemption request`（这是常见踩坑点）。
  - 成功返回 `credit_granted / energy_granted / cards_granted / cards_overflow / chances_granted`。

**兑换逻辑**：仅当某档 `status == "available"` 时才发兑换请求；兑换后服务端状态变为 `claimed`，天然幂等、不会重复发奖。

> 档位奖励数值以接口返回为准（随活动期变化，**不要硬编码**）。例如实测第 10 期：7d=0 积分+2 能量+1 补登卡+1 抽奖；14d=50 积分+3 能量+1 补登卡+1 抽奖；28d=150 积分+5 能量+1 补登卡+1 抽奖。

---

## 五、派猫猫旅行闭环

复用引擎 `travel_auto`（先领后派）：

1. 查旅行状态 `state`：`idle` 空闲 / `traveling` 旅行中 / `arrived` 已到达待领取。
2. 若 `arrived` → 领取积分。
3. 若 `idle` 且 `daily_limit_reached` 为假 → 派出（`daily` 模式）；`collect` 模式不派遣。
4. 若 `traveling` → 不派遣。

旅行时长随机 1–4 小时，4 小时后必然到达。到达后积分一直保持 `arrived` 等待领取，下次运行自动补领，**不会丢**。

---

## 六、安全边界（硬规则）

- 只读登录态，绝不打印 / 外传 `accessToken` / `refreshToken`。
- 写操作仅限四个已验证接口：`daily-checkin`、`growth/redeem`、`growth/buddy/travel/claim`、`growth/buddy/travel/depart`。
- 连登兑换仅在 `available` 时触发；旅行派遣前必查 `daily_limit_reached`。
- 绝不调用抽奖 `lottery/draw`、兑换其他物品等未验证写接口。

---

## 七、配合定时自动化（推荐）

用 WorkBuddy 自带定时自动化调度（无需 crontab / launchd）：

| 时间 | 命令 | 作用 |
|---|---|---|
| 每天 08:00 | `--mode daily` | 签到 + 连登兑换 + 派猫猫 |
| 每天 12:05 | `--mode collect` | 领旅行积分 + 连登兑换（幂等） |

`collect` 模式每日兜底：即便早间派遣失败或旅行略有延迟，到达后也会在次日补领，不丢积分。

---

## 八、署名与许可证（Attribution & License）

本技能是 **`totorosir-workbuddy-score`（WorkBuddy 积分助手）的二次开发（derivative work）**，如实声明如下：

- **本项目作者**：**菩提墨**，公众号「菩提树下学AI」
- **上游项目**：`totorosir-workbuddy-score`，作者 **TOTORO（totorosir）**，公众号「龙猫科技说」
- **上游许可证**：MIT-0
- **本技能新增能力**：连续登录 7 / 14 / 28 天档位**自动兑换**（上游仅只读展示、且明确不碰兑换接口），以及单脚本每日自动化编排
- **内置引擎**：`scripts/buddy_station.py` 为上游项目的登录态解密引擎（未改动），来源与致谢见 `scripts/NOTICE.md`
- **本技能许可证**：MIT-0
