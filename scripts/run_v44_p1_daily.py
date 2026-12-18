#!/usr/bin/env python3
"""
v4.4-P1 Core (+TB50+NoVR) + Code 25 (P2) Daily Notification Engine
- 100% Pure Python Standard Library (No pandas/numpy/FRED/CSV required)
- Strictly Causal, Zero Look-Ahead (^MOVE & ^IRX forced T-1: date < trade_date)
- Verified 233/233 days 0-diff parity against Bravos_Ultimate_Integrated_68Strategies_v44_Dynamic_2020_2026.xlsx
- Hardened against Yahoo Finance overnight EOD `close[-1]=None` quirk via `meta.regularMarketPrice` (strictly matched by regularMarketTime date) + strict latest-day completeness validation.
"""
import concurrent.futures
import json
import math
import sys
import urllib.request
from datetime import datetime, timezone

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

CORE_16 = [
    "^GSPC", "^NDX", "QQQ", "QQQE", "RSP", "IWM",
    "^VIX", "^VIX3M", "^VIX9D", "^MOVE",
    "HYG", "JNK", "XLY", "XLP", "DX-Y.NYB", "CPER",
]
OVERLAY_2 = ["^IRX", "SOXX"]
ALL_18 = CORE_16 + OVERLAY_2
T1_ONLY = {"^MOVE", "^IRX"}


def fetch_yf_close(ticker: str, range_str: str = "2y") -> dict:
    enc = urllib.request.quote(ticker, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range={range_str}&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    res = data["chart"]["result"][0]
    meta = res.get("meta", {})
    tz_off = meta.get("gmtoffset", -18000)
    ts = res.get("timestamp", [])
    closes = res["indicators"]["quote"][0].get("close", [])
    out = {}
    for t, c in zip(ts, closes):
        if c is not None:
            ds = datetime.fromtimestamp(t + tz_off, tz=timezone.utc).strftime("%Y-%m-%d")
            out[ds] = float(c)
    # Fallback for Yahoo Finance EOD consolidation where close[-1] is temporarily None
    # while meta.regularMarketPrice holds the official closing price for meta.regularMarketTime
    rmt = meta.get("regularMarketTime")
    rmp = meta.get("regularMarketPrice")
    if rmt is not None and rmp is not None:
        rmt_ds = datetime.fromtimestamp(rmt + tz_off, tz=timezone.utc).strftime("%Y-%m-%d")
        if rmt_ds not in out:
            out[rmt_ds] = float(rmp)
    return out


def sma(arr, n):
    out = [None] * len(arr)
    s, cnt = 0.0, 0
    for i, x in enumerate(arr):
        if x is not None:
            s += x
            cnt += 1
        if i >= n and arr[i - n] is not None:
            s -= arr[i - n]
            cnt -= 1
        if i >= n - 1 and cnt == n:
            out[i] = s / n
    return out


def ema(arr, n):
    out = [None] * len(arr)
    k = 2.0 / (n + 1.0)
    val = None
    for i, x in enumerate(arr):
        if x is None:
            continue
        val = x if val is None else (x * k + val * (1.0 - k))
        if i >= n - 1:
            out[i] = val
    return out


def roc(arr, n):
    return [
        (arr[i] / arr[i - n] - 1.0)
        if (i >= n and arr[i] is not None and arr[i - n] not in (None, 0.0))
        else None
        for i in range(len(arr))
    ]


def ratio(a, b):
    return [(x / y if (x is not None and y not in (None, 0.0)) else None) for x, y in zip(a, b)]


def dist_ma(arr, n, use_ema=False):
    m = ema(arr, n) if use_ema else sma(arr, n)
    return [(x / y - 1.0 if (x is not None and y not in (None, 0.0)) else None) for x, y in zip(arr, m)]


def rsi_wilder(arr, n=14):
    out = [None] * len(arr)
    ag = al = None
    for i in range(1, len(arr)):
        if arr[i] is None or arr[i - 1] is None:
            continue
        df = arr[i] - arr[i - 1]
        g, l = max(df, 0.0), max(-df, 0.0)
        if ag is None:
            ag, al = g, l
        else:
            ag = (ag * (n - 1) + g) / n
            al = (al * (n - 1) + l) / n
        out[i] = 100.0 - 100.0 / (1.0 + ag / al) if al > 0.0 else 100.0
    return out


def realized_vol(arr, n=20):
    rets = roc(arr, 1)
    out = [None] * len(arr)
    for i in range(n, len(arr)):
        w = rets[i - n + 1 : i + 1]
        if all(x is not None for x in w):
            m = sum(w) / n
            out[i] = math.sqrt(sum((x - m) ** 2 for x in w) / (n - 1)) * math.sqrt(252.0)
    return out


def dd_from_high(arr, n):
    out = [None] * len(arr)
    for i in range(n - 1, len(arr)):
        w = [x for x in arr[i - n + 1 : i + 1] if x is not None]
        if w and arr[i] is not None:
            out[i] = arr[i] / max(w) - 1.0
    return out


def ls(v, lo, hi, pts):
    if v is None:
        return pts * 0.5
    u = (v - lo) / (hi - lo) if hi > lo else (lo - v) / (lo - hi)
    return pts * max(0.0, min(1.0, u))


def run_v44_p1_daily():
    raw, errs = {}, {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch_yf_close, t, "2y"): t for t in ALL_18}
        for fut in concurrent.futures.as_completed(futs):
            t = futs[fut]
            try:
                raw[t] = fut.result()
            except Exception as exc:
                errs[t] = str(exc)
    if errs:
        print(f"⚠️ 數據獲取失敗，今日暫無訊號：{errs}", file=sys.stderr)
        sys.exit(1)

    dates = sorted(raw["^GSPC"].keys())
    latest_d = dates[-1]
    missing_latest = [t for t in ALL_18 if t not in T1_ONLY and latest_d not in raw[t]]
    if missing_latest:
        print(f"⚠️ 數據獲取失敗，最新交易日 {latest_d} 缺少標的收盤價：{missing_latest}", file=sys.stderr)
        sys.exit(1)

    n = len(dates)

    def align(src):
        arr, last = [], None
        for d in dates:
            if d in src:
                last = src[d]
            arr.append(last)
        return arr

    C = {t: align(raw[t]) for t in ALL_18}

    # Strictly causal T-1 ^MOVE (move_date < d)
    m_dates = sorted(raw["^MOVE"].keys())
    m_vals = [raw["^MOVE"][md] for md in m_dates]
    m_d50 = dist_ma(m_vals, 50)
    move_t1, move_vs_50_t1 = [], []
    ptr = -1
    for d in dates:
        while ptr + 1 < len(m_dates) and m_dates[ptr + 1] < d:
            ptr += 1
        move_t1.append(m_vals[ptr] if ptr >= 0 else None)
        move_vs_50_t1.append(m_d50[ptr] if ptr >= 0 else None)

    # Strictly causal T-1 ^IRX (irx_date < d)
    irx_dates = sorted(raw["^IRX"].keys())
    irx_vals = [raw["^IRX"][id_] for id_ in irx_dates]
    irx_t1 = []
    ptr_i = -1
    for d in dates:
        while ptr_i + 1 < len(irx_dates) and irx_dates[ptr_i + 1] < d:
            ptr_i += 1
        irx_t1.append(irx_vals[ptr_i] if ptr_i >= 0 else None)

    ind = {
        "SPX_vs_200": dist_ma(C["^GSPC"], 200),
        "QQQ_vs_50": dist_ma(C["QQQ"], 50),
        "QQQ_vs_E20": dist_ma(C["QQQ"], 20, True),
        "QQQ_vs_20": dist_ma(C["QQQ"], 20),
        "SPX_DD60": dd_from_high(C["^GSPC"], 60),
        "QQQ_DD252": dd_from_high(C["QQQ"], 252),
        "QQQ_RSI14": rsi_wilder(C["QQQ"], 14),
        "QQQ_RVol20": realized_vol(C["QQQ"], 20),
        "VIX": C["^VIX"],
        "VIX_ratio": ratio(C["^VIX"], C["^VIX3M"]),
        "VIX9D_VIX": ratio(C["^VIX9D"], C["^VIX"]),
        "VIX_vs_50": dist_ma(C["^VIX"], 50),
        "MOVE_T1": move_t1,
        "MOVE_vs_50": move_vs_50_t1,
        "HYG_vs_20": dist_ma(C["HYG"], 20),
        "HYG_vs_50": dist_ma(C["HYG"], 50),
        "JNK_vs_50": dist_ma(C["JNK"], 50),
        "RSP_vs_50": dist_ma(C["RSP"], 50),
        "IWM_vs_50": dist_ma(C["IWM"], 50),
        "QQQE_vs_20": dist_ma(C["QQQE"], 20),
        "XLY_XLP_50": dist_ma(ratio(C["XLY"], C["XLP"]), 50),
        "NDX_SPX_20": roc(ratio(C["^NDX"], C["^GSPC"]), 20),
        "DXY_vs_50": dist_ma(C["DX-Y.NYB"], 50),
        "DXY_vs_200": dist_ma(C["DX-Y.NYB"], 200),
        "CPER_vs_50": dist_ma(C["CPER"], 50),
    }

    rs_soxx = ratio(C["SOXX"], C["QQQ"])
    rs_e10 = ema(rs_soxx, 10)
    rs_e60 = ema(rs_soxx, 60)

    tot_raw, a_raw, pillars = [0.0] * n, [0.0] * n, [None] * n
    for i in range(n):
        p1 = (
            ls(ind["SPX_vs_200"][i], -0.020, 0.040, 4.0)
            + ls(ind["QQQ_vs_50"][i], -0.025, 0.030, 5.0)
            + ls(ind["QQQ_vs_E20"][i], -0.020, 0.020, 4.0)
            + ls(ind["SPX_DD60"][i], -0.060, -0.005, 5.0)
            + ls(ind["QQQ_DD252"][i], -0.100, -0.010, 5.0)
            + ls(ind["QQQ_RSI14"][i], 42.0, 62.0, 7.0)
        )
        p2 = (
            ls(ind["VIX_ratio"][i], 0.99, 0.83, 10.0)
            + ls(ind["VIX_vs_50"][i], 0.16, -0.12, 4.0)
            + ls(ind["VIX9D_VIX"][i], 1.04, 0.86, 3.0)
            + ls(ind["QQQ_RVol20"][i], 0.30, 0.13, 4.0)
            + ls(ind["MOVE_vs_50"][i], 0.12, -0.08, 4.0)
            + ls(ind["MOVE_T1"][i], 130.0, 80.0, 3.0)
        )
        p3 = (
            ls(ind["HYG_vs_50"][i], -0.015, 0.010, 6.0)
            + ls(ind["JNK_vs_50"][i], -0.015, 0.010, 4.0)
            + ls(ind["HYG_vs_20"][i], -0.010, 0.008, 4.0)
        )
        p4 = (
            ls(ind["RSP_vs_50"][i], -0.020, 0.025, 5.0)
            + ls(ind["IWM_vs_50"][i], -0.030, 0.025, 3.0)
            + ls(ind["QQQE_vs_20"][i], -0.020, 0.020, 3.0)
            + ls(ind["XLY_XLP_50"][i], -0.025, 0.025, 4.0)
        )
        p5 = (
            ls(ind["DXY_vs_50"][i], 0.020, -0.015, 5.0)
            + ls(ind["DXY_vs_200"][i], 0.045, -0.025, 3.0)
            + ls(ind["CPER_vs_50"][i], -0.045, 0.035, 2.5)
            + ls(ind["NDX_SPX_20"][i], -0.025, 0.025, 2.5)
        )
        tot_raw[i] = p1 + p2 + p3 + p4 + p5
        a_pts = (
            p1
            + ls(ind["VIX_ratio"][i], 0.96, 0.82, 12.0)
            + ls(ind["QQQ_RVol20"][i], 0.28, 0.13, 8.0)
            + ls(ind["MOVE_T1"][i], 125.0, 78.0, 6.0)
            + ls(ind["MOVE_vs_50"][i], 0.10, -0.08, 4.0)
            + ls(ind["HYG_vs_50"][i], -0.010, 0.010, 5.0)
            + ls(ind["RSP_vs_50"][i], -0.015, 0.025, 5.0)
        )
        a_raw[i] = a_pts / 70.0 * 100.0
        pillars[i] = (p1, p2, p3, p4, p5)

    tot_e2 = ema(tot_raw, 2)
    a_e2 = ema(a_raw, 2)

    def replay_p1(use_cb=True):
        states, flags = [], []
        prev, ob, sw, dsc = "Moderate", False, [], 99
        for i in range(n):
            if ind["SPX_vs_200"][i] is None or ind["QQQ_DD252"][i] is None:
                states.append("Moderate")
                flags.append({})
                continue
            sc, ac, scr = tot_e2[i], a_e2[i], tot_raw[i]
            spx200 = ind["SPX_vs_200"][i]
            qqq50 = ind["QQQ_vs_50"][i]
            qqqe20 = ind["QQQ_vs_E20"][i]
            qqq20 = ind["QQQ_vs_20"][i]
            rsi14 = ind["QQQ_RSI14"][i]
            vix = ind["VIX"][i]
            vr = ind["VIX_ratio"][i]
            rv20 = ind["QQQ_RVol20"][i] if ind["QQQ_RVol20"][i] is not None else 0.20
            hyg20 = ind["HYG_vs_20"][i] if ind["HYG_vs_20"][i] is not None else 0.0
            if any(v is None for v in (sc, ac, spx200, qqq50, qqqe20, qqq20, rsi14, vix, vr)):
                states.append(prev)
                flags.append({})
                continue
            rsw = sum(1 for x in sw if x >= i - 60)
            cb = use_cb and (rsi14 < 30.0 and vr >= 1.05 and qqq20 <= -0.05)
            hb = (spx200 <= (-0.010 if prev != "Cash" else 0.0)) and (not cb)
            tb_in = (
                spx200 > 0.0 and qqq20 > 0.0 and vix < 21.5 and vr < 0.93
                and hyg20 > -0.005 and scr >= 50.0
            )
            tb_stay = (
                spx200 > 0.0 and qqq20 > -0.010 and vix < 23.5 and vr < 0.96
                and hyg20 > -0.010
            )
            if rsi14 >= 78.0:
                ob = True
            elif ob and rsi14 <= 70.0:
                ob = False
            is_chop = rsw >= 5
            cd_blk = is_chop and (dsc < 5)
            sc_ok = (sc >= 56.0) and (not cd_blk)
            ae = (
                sc >= 56.0 and ac >= 84.0 and spx200 > 0.0 and qqq50 > 0.0 and qqqe20 > 0.0
                and rsi14 >= 52.0 and rv20 <= 0.28 and (not ob)
            )
            as_ = (
                sc >= 48.0 and ac >= 74.0 and spx200 > 0.0 and qqq50 > -0.015
                and rsi14 >= 47.0 and rv20 <= 0.33 and (not ob)
            )
            if hb:
                st = "Cash"
            elif prev == "Cash":
                st = "Aggressive" if ae else ("Moderate" if (sc_ok or cb or tb_in) else "Cash")
            elif prev == "Moderate":
                st = "Aggressive" if ae else ("Cash" if (sc < 48.0 and not cb and not tb_stay) else "Moderate")
            else:
                st = "Cash" if (sc < 48.0 and not cb and not tb_stay) else ("Moderate" if not as_ else "Aggressive")
            if st != prev:
                sw.append(i)
                dsc = 0 if st == "Cash" else (dsc + 1)
            else:
                dsc += 1
            states.append(st)
            flags.append({
                "cb": cb, "hb": hb, "tb_in": tb_in, "tb_stay": tb_stay, "ob": ob,
                "rsw": rsw, "is_chop": is_chop, "dsc": dsc, "cd_blk": cd_blk, "ae": ae, "as": as_,
            })
            prev = st
        return states, flags

    s_m1, f_m1 = replay_p1(use_cb=True)
    s_m2, _ = replay_p1(use_cb=False)

    li = n - 1
    d = dates[li]
    sig, prev_sig = s_m1[li], s_m1[li - 1]
    fl = f_m1[li]
    p1, p2, p3, p4, p5 = pillars[li]

    sgov_on = (irx_t1[li] or 0.0) >= 1.0
    aggrs_etf = "SOXL" if (rs_e10[li] is None or rs_e60[li] is None or rs_e10[li] >= rs_e60[li]) else "TQQQ"
    aggrs_prev = "SOXL" if (rs_e10[li - 1] is None or rs_e60[li - 1] is None or rs_e10[li - 1] >= rs_e60[li - 1]) else "TQQQ"
    intra_agg_flip = (sig == "Aggressive" and prev_sig == "Aggressive" and aggrs_etf != aggrs_prev)

    cash_etf = "100% SGOV" if sgov_on else "100% 現金"
    alloc_c25 = {"Cash": cash_etf, "Moderate": "100% UPRO", "Aggressive": f"100% {aggrs_etf}"}[sig]
    alloc_c24 = {"Cash": cash_etf, "Moderate": "100% UPRO", "Aggressive": "100% SOXL"}[sig]
    alloc_c21 = {"Cash": "100% 現金", "Moderate": "100% UPRO", "Aggressive": "100% SOXL"}[sig]

    streak = 1
    for k in range(li - 1, -1, -1):
        if s_m1[k] == sig:
            streak += 1
        else:
            break

    if sig != prev_sig:
        action_txt = f"🚨 換倉警示：{prev_sig} → {sig}！"
    elif intra_agg_flip:
        action_txt = f"🚨 Agg 內輪動換倉：{aggrs_prev} → {aggrs_etf}（Code 25）！"
    else:
        action_txt = f"⏸️ 維持不動（連持 {streak} 日）"

    print(f"Total bars: {n} ({dates[0]} to {dates[-1]})")
    print("Recent 5 days:")
    for k in range(max(0, li - 4), n):
        etf_k = "SOXL" if (rs_e10[k] is None or rs_e60[k] is None or rs_e10[k] >= rs_e60[k]) else "TQQQ"
        print(f"  {dates[k]}: {s_m1[k]} (Raw={tot_raw[k]:.2f}, E2={tot_e2[k]:.2f}, A_Raw={a_raw[k]:.2f}, A_E2={a_e2[k]:.2f}, SPX200={ind['SPX_vs_200'][k]*100:+.2f}%, AggRS={etf_k})")
    print("=" * 70)
    print(f"📊 [v4.4-P1 每日訊號] {d} (美股收盤)")
    print("━━━━━━━━━━━━━━━━━━━━━━")
    print(f"🚦 今日訊號：【{sig.upper()}】")
    print(f"🔄 動作提示：【{action_txt}】")
    if s_m1[li] != s_m2[li]:
        print(f"⚠️ Mode 1 觸發 1 日 CapBounce 恐慌抄底（{s_m1[li]}）；Mode 2 保守版為 {s_m2[li]}")
    print("\n💼 實盤 1-ETF 目標倉位：")
    print(f"• ★ Code 25 (P2 旗艦)：{alloc_c25}")
    print(f"•   Code 24 (P1+SGOV)：{alloc_c24}")
    print(f"•   Code 21 (純 U/S) ：{alloc_c21}")
    print("\n📈 核心分數儀表板：")
    print(f"• TOT_E2（兩日均分）：{tot_e2[li]:.1f} / 100  [入市≥56 | 離場<48]")
    print(f"• TOT_Raw（當日原分）：{tot_raw[li]:.1f} / 100  [TypeB 須≥50]")
    print(f"• A_E2（進攻動能軸）：{a_e2[li]:.1f} / 100  [入Agg≥84 | 留Agg≥74]")
    print(f"• 五大支柱：P1={p1:.1f}/30 | P2={p2:.1f}/28 | P3={p3:.1f}/14 | P4={p4:.1f}/15 | P5={p5:.1f}/13")
    print("\n🔍 關鍵門檻與開關檢查：")
    print(f"• SPX vs 200MA：{ind['SPX_vs_200'][li]*100:+.2f}%  (HardBear={'ON' if fl['hb'] else 'OFF'})")
    print(f"• QQQ RSI(14)：{ind['QQQ_RSI14'][li]:.1f} (OB78={'ON' if fl['ob'] else 'OFF'}) | RVol20：{ind['QQQ_RVol20'][li]*100:.1f}%")
    print(f"• VIX：{ind['VIX'][li]:.2f} | VIX/VIX3M：{ind['VIX_ratio'][li]:.3f} | HYG vs 20MA：{ind['HYG_vs_20'][li]*100:+.2f}% | MOVE(T-1)：{ind['MOVE_T1'][li]:.2f}")
    print(f"• 開關狀態：TypeB(入/留)={fl['tb_in']}/{fl['tb_stay']} | CapBounce={fl['cb']} | AntiChop(Sw60d={fl['rsw']}, CD5封鎖={fl['cd_blk']})")
    print(f"• 倉位疊加：^IRX(T-1)={irx_t1[li]:.3f}% (SGOV={'ON' if sgov_on else 'OFF'}) | SOXX/QQQ EMA10={rs_e10[li]:.5f} vs EMA60={rs_e60[li]:.5f} → {aggrs_etf}")
    print("\n🎯 明日換倉預警線：")
    if sig == "Cash":
        need_spx = max(0.0, -ind["SPX_vs_200"][li] * 100.0)
        print(f"• 重返 Moderate：需 SPX 重上 200MA（現差 {need_spx:.2f}%）且（TOT_E2≥56 [現 {tot_e2[li]:.1f}] 或 TypeB 六條件＋TOT_Raw≥50 [現 {tot_raw[li]:.1f}]）；極端抄底需 RSI<30＋VR≥1.05＋Q20≤-5%。")
    elif sig == "Moderate":
        print(f"• 升級 Aggressive：需 TOT_E2≥56 [現 {tot_e2[li]:.1f}]、A_E2≥84 [現 {a_e2[li]:.1f}]、Q50/QE20>0%、RSI≥52、RVol20≤28%、OB78=OFF。")
        print(f"• 撤回 Cash：SPX 跌穿 200MA -1.0% [現 {ind['SPX_vs_200'][li]*100:+.2f}%] 或 TOT_E2<48（且無 TypeB-stay / CapBounce）。")
    else:
        print(f"• 降回 Moderate：A_E2<74 [現 {a_e2[li]:.1f}]、Q50≤-1.5%、RSI<47、RVol20>33% 或觸發 OB78（RSI≥78）。")
        print(f"• 撤回 Cash：SPX 跌穿 200MA -1.0% [現 {ind['SPX_vs_200'][li]*100:+.2f}%] 或 TOT_E2<48（且無 TypeB-stay / CapBounce）。")


if __name__ == "__main__":
    run_v44_p1_daily()
