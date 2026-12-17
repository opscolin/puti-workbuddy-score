# 菩提WorkBuddy积分助手 (Puti WorkBuddy Score)

A WorkBuddy skill that fully automates your daily credit harvesting: **auto check-in**, **Buddy travel loop**, and — the new capability — **automatic redemption of the 7/14/28-day streak rewards**.

> ⚠️ **Personal use only**
>
> This is the author's **personal** automation script, **not distributed through the official WorkBuddy skill marketplace**. It was rejected by the official security engine because it reads/decrypts the local login credential and performs automated write operations (auto check-in / redemption).
>
> Run it **only on your own device with your own account**, at your own risk. Do not use it on other people's accounts.

[中文说明](README.zh.md)

---

## Features

1. **Daily auto check-in** — calls the idempotent `daily-checkin` API. Re-running never double-credits.
2. **Buddy travel loop** — dispatches your Buddy in the morning and automatically claims the travel reward ~4 hours later (claim-then-depart). Arrived rewards persist and are back-filled, so nothing is ever lost.
3. **Streak reward auto-redemption (7d / 14d / 28d)** — checks your current-month consecutive-login count and, when the server marks a tier `available`, automatically redeems it. **This is the capability the upstream skill does not have** (it only displays the tiers read-only and deliberately avoids the redeem endpoint).

## Why this skill exists

WorkBuddy's "Buddy 加油站" (Buddy Gas Station) gives ~100 credits/day for check-in, 5–10 credits per Buddy trip, plus streak milestone rewards at 7 / 14 / 28 consecutive days. Manually keeping up with all of it is easy to forget. This skill collapses check-in + travel + streak redemption into a single script you can schedule once or twice a day.

## Installation

**Prerequisites**: Logged in to the WorkBuddy desktop client (a local login-state file `workbuddy-desktop.info` must exist); Python 3.8+ (standard library only, no third-party dependencies).

**Option A — git clone (recommended)**

```bash
mkdir -p ~/.workbuddy/skills
git clone https://github.com/opscolin/puti-workbuddy-score.git ~/.workbuddy/skills/puti-workbuddy-score
```

**Option B — download ZIP**

On GitHub, go to "Code → Download ZIP", extract it, and place the `puti-workbuddy-score/` folder under `~/.workbuddy/skills/` (make sure `SKILL.md` sits directly in that folder).

> The login-state decryption engine (`scripts/buddy_station.py`) is **vendored** from the upstream skill, so this skill is self-contained and does not require `totorosir-workbuddy-score` to be installed.

## Usage

```bash
# Daily routine: check-in + streak redemption + travel (claim-then-depart)
python3 scripts/auto_daily.py --mode daily

# Collect routine: streak redemption + travel claim only (no dispatch)
python3 scripts/auto_daily.py --mode collect

# Machine-readable output
python3 scripts/auto_daily.py --mode daily --json
```

Sample output:

```
== 菩提WorkBuddy积分助手 · 2026-12-17 08:00（每日任务） ==
【签到】✅ 签到成功
【连登】连登兑换：7 天 已兑换 | 14 天 已兑换 | 28 天 未解锁（下一档 28 天 还差 11 天）
【旅行】派猫猫：🚀 已派出 Buddy 前往【咖啡馆】
```

## Scheduling (recommended)

Use WorkBuddy's built-in recurring automation (no cron / launchd needed):

| Time  | Command          | Purpose                                 |
| ----- | ---------------- | --------------------------------------- |
| 08:00 | `--mode daily`   | check-in + streak redemption + dispatch |
| 12:05 | `--mode collect` | claim travel reward + streak redemption |

The `collect` run is optional — arrived travel rewards persist and are back-filled by the next `daily` run, so dropping it only delays same-day collection, it never loses credits.

## The streak redemption API

Streak rewards are counted by **current-month consecutive-login days** (`streak.days`, resets monthly). Three tiers: `7d`, `14d`, `28d`.

- **Query** — `GET https://www.workbuddy.cn/activity/growth/streak`
  - `streak.days`, `streak.next_tier`, `streak.next_tier_remaining`
  - `redemption_status.tier_7d_status / tier_14d_status / tier_28d_status` (`available` / `claimed` / `locked`)
  - `redemption_status.tiers[]` (`tier`, `days`, `credit`, `energy`, `cards`, `chances`)
- **Redeem** — `POST https://www.workbuddy.cn/activity/growth/redeem`  
  |  |  |  |  
  | --- | --- | --- |
  - body: `{"tier": "7d"|"14d"|"28d", "client_token": "<random uuid>"}`
  - **`client_token` is required** — omitting it returns `400 invalid redemption request` (a common pitfall).
  - returns `credit_granted`, `energy_granted`, `cards_granted`, `cards_overflow`, `chances_granted`.

The script only redeems a tier when its status is `available`; after redemption the server flips it to `claimed`, so the operation is naturally idempotent.

> Tier reward values change between seasons; the script reads them from the API rather than hardcoding. (Season 10 observed: 7d = 0 credit + 2 energy + 1 card + 1 draw; 14d = 50 credit + 3 energy + 1 card + 1 draw; 28d = 150 credit + 5 energy + 1 card + 1 draw.)

## Safety boundaries

- Only reads the local login state; never prints or leaks `accessToken` / `refreshToken`.
- Write operations are limited to four verified endpoints: `daily-checkin`, `growth/redeem`, `growth/buddy/travel/claim`, `growth/buddy/travel/depart`.
- Streak redemption fires only when a tier is `available`; travel dispatch checks `daily_limit_reached` first.
- Never calls lottery (`lottery/draw`) or other unverified write endpoints.

## Attribution & License

This project is a **derivative work** of `totorosir-workbuddy-score` (WorkBuddy 积分助手, available in the WorkBuddy skill marketplace):

- **This project's author**: 菩提墨 (Putimo) — 公众号「菩提树下学AI」
- **Upstream author**: TOTORO (totorosir) — 公众号「龙猫科技说」
- **Upstream license**: MIT-0
- **Vendored engine**: `scripts/buddy_station.py` is the upstream login-state decryption engine, included **unmodified** under MIT-0. See `scripts/NOTICE.md`.
- **New in this skill**: automatic 7/14/28-day streak redemption + single-script daily orchestration.

**This project**: MIT-0.

### Follow the official account

Scan the QR code to follow the WeChat official account 「菩提树下学AI」:

<img src="assets/wechat-qrcode.jpg" alt="WeChat official account 菩提树下学AI QR code" width="180">

## Disclaimer

This skill calls WorkBuddy's internal, undocumented APIs (reverse-engineered from the desktop client and the growth-center web app). They are **not** an official public API and may change or break at any time without notice. This project is not affiliated with, endorsed by, or sponsored by Tencent or WorkBuddy. Use at your own risk.
