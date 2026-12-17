# 菩提WorkBuddy积分助手

一个把 WorkBuddy 积分「全自动收割」的技能：**每日自动签到**、**派猫猫旅行闭环**，以及——本技能新增的能力——**连续登录 7/14/28 天档位自动兑换奖励**。

> ⚠️ **仅供个人使用（Personal use only）**
>
> 本项目是作者**自用**的个人自动化脚本，**不通过 WorkBuddy 官方技能市场分发**。
> 因包含「本机登录态解密」与「自动签到 / 自动兑换」等自动化写行为，已被官方安全引擎判定为高风险，故仅作为个人工具在 GitHub 开源分享，供有需要的人在**自己的设备、用自己的账号**参考使用。
>
> 请**只在你自己登录的电脑上运行**，切勿用于他人账号或任何自动化滥用场景，风险自负。

[English](README.md)

---

## 功能

1. **每日自动签到**：调用幂等的 `daily-checkin` 接口，重复执行不重复发奖。
2. **派猫猫旅行闭环**：早上派出 Buddy，约 4 小时后自动领取旅行积分（先领后派）。已到达的奖励会一直保留、下次运行自动补领，**不丢积分**。
3. **连续登录 7/14/28 天自动兑换**：检查当月连续登录天数，服务端标记某档为 `available` 时自动兑换。**这是上游技能没有的能力**（上游只做只读展示、且明确不碰兑换接口）。

## 为什么做这个

WorkBuddy「Buddy 加油站」每天签到约 100 积分、每趟旅行 5–10 积分，另有 7/14/28 天连续登录里程碑奖励。手动维护很容易忘。本技能把「签到 + 旅行 + 连登兑换」收敛到一个脚本里，配合定时自动化即可全自动。

## 安装

**前置条件**：已登录 WorkBuddy 桌面客户端（本机存在登录态文件 `workbuddy-desktop.info`）；Python 3.8+（仅标准库，无第三方依赖）。

**方式一：git clone（推荐）**

```bash
mkdir -p ~/.workbuddy/skills
git clone https://github.com/opscolin/puti-workbuddy-score.git ~/.workbuddy/skills/puti-workbuddy-score
```

**方式二：下载 zip 解压**

到 GitHub 仓库「Code → Download ZIP」下载，解压后把 `puti-workbuddy-score/` 文件夹放到 `~/.workbuddy/skills/` 下（确保 `SKILL.md` 直接位于该目录）。

> 登录态解密引擎（`scripts/buddy_station.py`）已**内置**（源自上游技能），因此本技能自包含，**无需**再安装 `totorosir-workbuddy-score`。

## 用法

```bash
# 每日任务：签到 + 连登兑换 + 旅行（先领后派）
python3 scripts/auto_daily.py --mode daily

# 领取任务：连登兑换 + 旅行（仅领取，不派遣）
python3 scripts/auto_daily.py --mode collect

# 机器可读输出
python3 scripts/auto_daily.py --mode daily --json
```

示例输出：

```
== 菩提WorkBuddy积分助手 · 2026-12-17 08:00（每日任务） ==
【签到】✅ 签到成功
【连登】连登兑换：7 天 已兑换 | 14 天 已兑换 | 28 天 未解锁（下一档 28 天 还差 11 天）
【旅行】派猫猫：🚀 已派出 Buddy 前往【咖啡馆】
```

## 定时自动化（推荐）

用 WorkBuddy 自带定时自动化调度（无需 crontab / launchd）：

| 时间    | 命令               | 作用              |
| ----- | ---------------- | --------------- |
| 08:00 | `--mode daily`   | 签到 + 连登兑换 + 派猫猫 |
| 12:05 | `--mode collect` | 领旅行积分 + 连登兑换    |

`collect` 可省略——已到达的旅行积分会保留，下次 `daily` 运行自动补领，只是到账延后、绝不丢分。

## 连登兑换接口

连登奖励按**当月连续登录天数**统计（`streak.days` 每月重置），三档 `7d / 14d / 28d`。

- **查询**：`GET https://www.workbuddy.cn/activity/growth/streak`
  - `streak.days`、`streak.next_tier`、`streak.next_tier_remaining`
  - `redemption_status.tier_7d_status / tier_14d_status / tier_28d_status`（`available` / `claimed` / `locked`）
  - `redemption_status.tiers[]`（`tier`、`days`、`credit`、`energy`、`cards`、`chances`）
- **兑换**：`POST https://www.workbuddy.cn/activity/growth/redeem`  
  |  |  |  |  
  | --- | --- | --- |
  - body：`{"tier": "7d"|"14d"|"28d", "client_token": "<随机uuid>"}`
  - **`client_token` 必传**，漏传会返回 `400 invalid redemption request`（常见坑）。
  - 返回 `credit_granted`、`energy_granted`、`cards_granted`、`cards_overflow`、`chances_granted`。

脚本只在某档 `status == "available"` 时才兑换；兑换后服务端状态变为 `claimed`，天然幂等。

> 档位奖励随活动期变化，脚本从接口读取、不做硬编码。（第 10 期实测：7d=0 积分+2 能量+1 补登卡+1 抽奖；14d=50 积分+3 能量+1 补登卡+1 抽奖；28d=150 积分+5 能量+1 补登卡+1 抽奖。）

## 安全边界

- 只读登录态，绝不打印 / 外传 `accessToken` / `refreshToken`。
- 写操作仅限四个已验证接口：`daily-checkin`、`growth/redeem`、`growth/buddy/travel/claim`、`growth/buddy/travel/depart`。
- 连登兑换仅在 `available` 时触发；旅行派遣前必查 `daily_limit_reached`。
- 绝不调用抽奖 `lottery/draw` 等未验证写接口。

## 署名与许可证

本项目是 **`totorosir-workbuddy-score`（WorkBuddy 积分助手）的二次开发（derivative work）**：

- **本项目作者**：菩提墨 —— 公众号「菩提树下学AI」
- **上游作者**：TOTORO（totorosir）—— 公众号「龙猫科技说」
- **上游许可证**：MIT-0
- **内置引擎**：`scripts/buddy_station.py` 为上游登录态解密引擎，按 MIT-0 **未改动**内置，见 `scripts/NOTICE.md`
- **本技能新增**：7/14/28 天连登自动兑换 + 单脚本每日编排

**本项目许可证**：MIT-0。

### 关注公众号

扫描二维码，关注公众号「菩提树下学AI」：

<img src="assets/wechat-qrcode.jpg" alt="公众号「菩提树下学AI」二维码" width="180">

## 免责声明

本技能调用的是 WorkBuddy 的内部、未公开接口（由桌面客户端与成长中心网页逆向所得），**不是**官方公开 API，可能随时变动或失效。本项目与腾讯 / WorkBuddy 无任何关联、亦非其官方背书。使用风险自负。
