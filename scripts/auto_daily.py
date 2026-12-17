#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
菩提WorkBuddy积分助手 —— 单脚本完成「每日签到 + 连登奖励兑换(7/14/28) + 派猫猫旅行闭环」。

三项能力：
  1) 每日自动签到领积分（幂等）
  2) 派猫猫旅行：早上派出，4 小时后领取旅行积分（先领后派闭环）
  3) 检查当月连续登录天数，达到 7 / 14 / 28 天档位且服务端标记 available 时自动兑换奖励

安全边界：
  - 只读本机登录态，绝不打印 / 外传 accessToken / refreshToken。
  - 写操作仅限四个已验证接口：daily-checkin（幂等）、growth/redeem（连登兑换）、
    growth/buddy/travel/claim、growth/buddy/travel/depart。
  - 连登兑换仅在服务端返回 available 时触发；旅行派遣前必查 daily_limit_reached。
  - 登录态解密与基础接口由内置引擎 vendor/buddy_station.py 完成（源自
    totorosir-workbuddy-score，作者 TOTORO，MIT-0，见 scripts/vendor/NOTICE.md），
    本脚本只在其上新增「连登兑换」能力并做编排，不重复实现加密解密。

用法：
  python3 auto_daily.py --mode daily     # 签到 + 连登兑换 + 旅行(先领后派)   ← 早间任务
  python3 auto_daily.py --mode collect   # 连登兑换 + 旅行(仅领取，不派遣)     ← 4 小时后任务
  python3 auto_daily.py --json           # 机器可读 JSON 输出
"""

import os
import sys
import json
import uuid
import glob
from datetime import datetime

# ---------------------------------------------------------------------------
# 引擎发现：优先用内置 vendor/buddy_station.py（自包含），兜底用本机已安装的 totorosir-workbuddy-score
# ---------------------------------------------------------------------------

def find_engine():
    env = os.environ.get("WORKBUDDY_SCORE_ENGINE")
    if env and os.path.isfile(env):
        return env
    # 1) 本技能内置引擎（自包含，优先）
    vendored = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "buddy_station.py")
    if os.path.isfile(vendored):
        return vendored
    # 2) 兜底：本机已安装的 totorosir-workbuddy-score 引擎（可选）
    home = os.path.expanduser("~")
    for name in ("totorosir-workbuddy-score", "totorosir-workbuddy-score__skillhub"):
        p = os.path.join(home, ".workbuddy", "skills", name, "scripts", "buddy_station.py")
        if os.path.isfile(p):
            return p
    for c in sorted(glob.glob(os.path.join(
            home, ".workbuddy", "skills", "*totorosir-workbuddy-score*", "scripts", "buddy_station.py"))):
        return c
    return None


_engine = find_engine()
if not _engine:
    sys.stderr.write("错误：未找到积分引擎 buddy_station.py（技能包可能不完整，缺少 scripts/vendor/）\n")
    sys.exit(1)
sys.path.insert(0, os.path.dirname(_engine))
import buddy_station as bs  # noqa: E402

GROWTH_DOMAIN = "www.workbuddy.cn"
STREAK_PATH = "/activity/growth/streak"     # GET  连登状态（含 7d/14d/28d 档位）
REDEEM_PATH = "/activity/growth/redeem"     # POST 兑换连登档位 {"tier":"7d","client_token":"<uuid>"}


# ---------------------------------------------------------------------------
# 三项任务
# ---------------------------------------------------------------------------

def task_checkin(domain, token):
    """每日签到（幂等）。返回 bs.do_checkin 的结果字典。"""
    return bs.do_checkin(domain, token)


def task_streak(token):
    """连登奖励检查与兑换（7/14/28 天档位）。只在服务端标记 available 时兑换。"""
    out = {
        "available": False,
        "streak_days": None,
        "next_tier": None,
        "next_tier_remaining": None,
        "tiers": [],
        "redeemed": [],
    }
    st, body = bs.api_call(GROWTH_DOMAIN, token, STREAK_PATH, method="GET")
    if st != 200 or not isinstance(body, dict) or body.get("code") != 0:
        out["error"] = "查询连登状态失败（HTTP %s）" % st
        return out
    data = body.get("data") or {}
    out["available"] = True
    streak = data.get("streak") or {}
    out["streak_days"] = streak.get("days")
    out["next_tier"] = streak.get("next_tier")
    out["next_tier_remaining"] = streak.get("next_tier_remaining")
    rs = data.get("redemption_status") or {}
    for t in (rs.get("tiers") or []):
        tier = t.get("tier")
        status = rs.get("tier_%s_status" % tier)
        entry = {
            "tier": tier,
            "status": status,
            "credit": t.get("credit"),
            "energy": t.get("energy"),
            "cards": t.get("cards"),
            "chances": t.get("chances"),
        }
        if status == "available":
            ct = str(uuid.uuid4())
            st2, body2 = bs.api_call(GROWTH_DOMAIN, token, REDEEM_PATH, method="POST",
                                     payload={"tier": tier, "client_token": ct})
            if st2 == 200 and isinstance(body2, dict) and body2.get("code") == 0:
                entry["redeemed"] = True
                entry["granted"] = body2.get("data") or {}
                out["redeemed"].append(tier)
            else:
                entry["redeemed"] = False
                entry["error"] = body2.get("msg") if isinstance(body2, dict) else "HTTP %s" % st2
        out["tiers"].append(entry)
    return out


def task_travel(token, allow_depart):
    """派猫猫旅行闭环。allow_depart=False 时仅领取（4 小时后任务用）。"""
    return bs.travel_auto(token, location_id=None, allow_depart=allow_depart, allow_claim=True)


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------

TIER_LABEL = {"7d": "7 天", "14d": "14 天", "28d": "28 天"}
STATUS_LABEL = {"available": "可兑换", "claimed": "已兑换", "locked": "未解锁"}


def fmt_checkin(c):
    if c.get("action") == "checked_in":
        return "✅ 签到成功"
    if c.get("action") == "skipped":
        return "⏭️ 今日已签到，跳过"
    return "❌ 签到失败：%s" % c.get("message")


def fmt_streak(s):
    if not s.get("available"):
        return "连登兑换：查询失败（%s）" % s.get("error", "未知")
    parts = []
    for t in s["tiers"]:
        tier = t["tier"]
        label = TIER_LABEL.get(tier, tier)
        st = t["status"]
        st_label = STATUS_LABEL.get(st, st)
        if t.get("redeemed"):
            g = t.get("granted") or {}
            gain = []
            if g.get("credit_granted"):
                gain.append("+%s积分" % g["credit_granted"])
            if g.get("energy_granted"):
                gain.append("+%s能量" % g["energy_granted"])
            if g.get("chances_granted"):
                gain.append("+%s抽奖" % g["chances_granted"])
            if g.get("cards_granted"):
                gain.append("+%s补登卡" % g["cards_granted"])
            parts.append("%s 已兑换(%s)" % (label, "、".join(gain) if gain else "已到账"))
        else:
            parts.append("%s %s" % (label, st_label))
    extra = ""
    if s.get("next_tier") and s.get("next_tier_remaining"):
        extra = "（下一档 %s 还差 %s 天）" % (TIER_LABEL.get(s["next_tier"], s["next_tier"]), s["next_tier_remaining"])
    return "连登兑换：%s%s" % (" | ".join(parts), extra)


def fmt_travel(t):
    if not t.get("available"):
        return "派猫猫：查询失败"
    log = t.get("log") or []
    if not log:
        state = t.get("state")
        return "派猫猫：%s" % ({"idle": "空闲", "traveling": "旅行中", "arrived": "已到达待领取"}.get(state, state or "未知"))
    return "派猫猫：" + "；".join(log)


def render_human(res, mode):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    mode_label = "每日任务" if mode == "daily" else "领取任务"
    lines = ["== 菩提WorkBuddy积分助手 · %s（%s） ==" % (now, mode_label)]
    if "checkin" in res:
        lines.append("【签到】" + fmt_checkin(res["checkin"]))
    if "streak" in res:
        lines.append("【连登】" + fmt_streak(res["streak"]))
    if "travel" in res:
        lines.append("【旅行】" + fmt_travel(res["travel"]))
    return "\n".join(lines)


def main():
    args = sys.argv[1:]
    mode = "daily"
    use_json = "--json" in args
    # 解析 --mode <x> 与 --mode=x
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--mode" and i + 1 < len(args):
            mode = args[i + 1]
            i += 2
            continue
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1]
        i += 1
    if mode not in ("daily", "collect"):
        sys.stderr.write("mode 仅支持 daily / collect\n")
        sys.exit(1)

    p = bs.find_login_state()
    if not p:
        msg = "未找到本机登录态，请先在 WorkBuddy 客户端登录"
        if use_json:
            print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
        else:
            print(msg)
        sys.exit(1)

    try:
        token, domain = bs.load_credentials(p)
    except Exception as exc:  # noqa: BLE001
        msg = "读取登录态失败：%s" % exc
        if use_json:
            print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
        else:
            print(msg)
        sys.exit(1)

    res = {"mode": mode, "time": datetime.now().strftime("%Y-%m-%dT%H:%M:%S%z")}

    if mode == "daily":
        res["checkin"] = task_checkin(domain, token)

    try:
        res["streak"] = task_streak(token)
    except Exception as exc:  # noqa: BLE001
        res["streak"] = {"available": False, "error": str(exc)}

    try:
        res["travel"] = task_travel(token, allow_depart=(mode == "daily"))
    except Exception as exc:  # noqa: BLE001
        res["travel"] = {"available": False, "error": str(exc)}

    if use_json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(render_human(res, mode))


if __name__ == "__main__":
    main()
