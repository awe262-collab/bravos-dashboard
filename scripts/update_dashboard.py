#!/usr/bin/env python3
"""
Standalone daily updater for GitHub Pages (Bravos Dashboard).
Zero external dependencies (Python 3 stdlib only).
Reads:
  - data/excel_data_payload.json
  - data/bravos_official_signal.json
  - scripts/template_dashboard.html
Fetches live Yahoo Finance data up to the latest US trading day and writes:
  - index.html
"""
import base64
import datetime
import json
import math
import pathlib
import struct
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SCRIPTS_DIR = ROOT / "scripts"
BASE_PAYLOAD = DATA_DIR / "excel_data_payload.json"
TEMPLATE_HTML = SCRIPTS_DIR / "template_dashboard.html"
OUT_HTML = ROOT / "index.html"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

sys.path.insert(0, str(SCRIPTS_DIR))
import run_v44_p1_daily as v44


def is_na(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def fetch_etf_ohlc(sym, rng="6mo"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d&includeAdjustedClose=true"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    res = data["chart"]["result"][0]
    ts = res.get("timestamp", [])
    q = res["indicators"]["quote"][0]
    opens = q.get("open", [])
    closes = q.get("close", [])
    adjs = res["indicators"].get("adjclose", [{}])[0].get("adjclose", closes)
    meta = res.get("meta", {})
    out = {}
    for i, t in enumerate(ts):
        dt = datetime.datetime.fromtimestamp(t, datetime.timezone(datetime.timedelta(hours=-5))).strftime("%Y-%m-%d")
        c = closes[i] if i < len(closes) else None
        o = opens[i] if i < len(opens) else None
        a = adjs[i] if i < len(adjs) else None
        if c is None and i == len(ts) - 1 and meta.get("regularMarketPrice") is not None:
            rmt = meta.get("regularMarketTime")
            if rmt:
                rmt_dt = datetime.datetime.fromtimestamp(rmt, datetime.timezone(datetime.timedelta(hours=-5))).strftime("%Y-%m-%d")
                if rmt_dt == dt:
                    c = float(meta["regularMarketPrice"])
                    if a is None:
                        a = c
        if c is not None:
            out[dt] = {
                "o": float(o) if o is not None else float(c),
                "c": float(c),
                "a": float(a) if a is not None else float(c),
            }
    return out


def compute_v44_series():
    raw = {sym: v44.fetch_yf_close(sym, "2y") for sym in v44.ALL_18}
    dates = sorted(raw["^GSPC"].keys())
    dates = [d for d in dates if all(d in raw[s] for s in v44.CORE_16 if s != "^MOVE")]

    close_spx = [raw["^GSPC"][d] for d in dates]
    close_ndx = [raw["^NDX"][d] for d in dates]
    close_qqq = [raw["QQQ"][d] for d in dates]
    close_qqqe = [raw["QQQE"][d] for d in dates]
    close_rsp = [raw["RSP"][d] for d in dates]
    close_iwm = [raw["IWM"][d] for d in dates]
    close_vix = [raw["^VIX"][d] for d in dates]
    close_vix3m = [raw["^VIX3M"][d] for d in dates]
    close_vix9d = [raw["^VIX9D"][d] for d in dates]
    close_hyg = [raw["HYG"][d] for d in dates]
    close_jnk = [raw["JNK"][d] for d in dates]
    close_xly = [raw["XLY"][d] for d in dates]
    close_xlp = [raw["XLP"][d] for d in dates]
    close_dxy = [raw["DX-Y.NYB"][d] for d in dates]
    close_cper = [raw["CPER"][d] for d in dates]
    close_soxx = [raw["SOXX"].get(d, float("nan")) for d in dates]

    move_dates = sorted(raw["^MOVE"].keys())
    move_vals = [raw["^MOVE"][d] for d in move_dates]
    move_sma50 = v44.sma(move_vals, 50)
    move_vs50_own = [
        (move_vals[i] / move_sma50[i] - 1.0) if not is_na(move_sma50[i]) else float("nan")
        for i in range(len(move_dates))
    ]
    irx_dates = sorted(raw["^IRX"].keys())
    irx_vals = [raw["^IRX"][d] for d in irx_dates]

    move_t1, move_vs50_t1, irx_t1 = [], [], []
    mi, ii = -1, -1
    for d in dates:
        while mi + 1 < len(move_dates) and move_dates[mi + 1] < d:
            mi += 1
        while ii + 1 < len(irx_dates) and irx_dates[ii + 1] < d:
            ii += 1
        move_t1.append(move_vals[mi] if mi >= 0 else float("nan"))
        move_vs50_t1.append(move_vs50_own[mi] if mi >= 0 else float("nan"))
        irx_t1.append(irx_vals[ii] if ii >= 0 else float("nan"))

    n = len(dates)
    spx_200 = v44.sma(close_spx, 200)
    qqq_50 = v44.sma(close_qqq, 50)
    qqq_20 = v44.sma(close_qqq, 20)
    qqq_e20 = v44.ema(close_qqq, 20)
    qqq_rsi14 = v44.rsi_wilder(close_qqq, 14)
    qqq_rvol20 = v44.realized_vol(close_qqq, 20)
    vix_50 = v44.sma(close_vix, 50)
    hyg_50 = v44.sma(close_hyg, 50)
    hyg_20 = v44.sma(close_hyg, 20)
    jnk_50 = v44.sma(close_jnk, 50)
    rsp_50 = v44.sma(close_rsp, 50)
    iwm_50 = v44.sma(close_iwm, 50)
    qqqe_20 = v44.sma(close_qqqe, 20)
    xly_xlp = [close_xly[i] / close_xlp[i] for i in range(n)]
    xly_xlp_50 = v44.sma(xly_xlp, 50)
    dxy_50 = v44.sma(close_dxy, 50)
    dxy_200 = v44.sma(close_dxy, 200)
    cper_50 = v44.sma(close_cper, 50)
    ndx_spx = [close_ndx[i] / close_spx[i] for i in range(n)]
    soxx_qqq = [close_soxx[i] / close_qqq[i] for i in range(n)]
    sq_e10 = v44.ema(soxx_qqq, 10)
    sq_e60 = v44.ema(soxx_qqq, 60)

    def rel(v, m):
        return (v / m - 1.0) if (not is_na(v) and not is_na(m) and m != 0) else float("nan")

    rows, tot_raw_list, a_raw_list = [], [], []
    for i in range(n):
        spx_vs_200 = rel(close_spx[i], spx_200[i])
        qqq_vs_50 = rel(close_qqq[i], qqq_50[i])
        qqq_vs_20 = rel(close_qqq[i], qqq_20[i])
        qqq_vs_e20 = rel(close_qqq[i], qqq_e20[i])
        spx_dd60 = (close_spx[i] / max(close_spx[max(0, i - 59): i + 1]) - 1.0) if i >= 59 else float("nan")
        qqq_dd252 = (close_qqq[i] / max(close_qqq[max(0, i - 251): i + 1]) - 1.0) if i >= 251 else float("nan")
        rsi14 = qqq_rsi14[i]
        vr = close_vix[i] / close_vix3m[i] if close_vix3m[i] else float("nan")
        vix_vs_50 = rel(close_vix[i], vix_50[i])
        vix9d_vix = close_vix9d[i] / close_vix[i] if close_vix[i] else float("nan")
        rv20 = qqq_rvol20[i]
        mv_vs50 = move_vs50_t1[i]
        mv_t1 = move_t1[i]
        hyg_vs_50 = rel(close_hyg[i], hyg_50[i])
        jnk_vs_50 = rel(close_jnk[i], jnk_50[i])
        hyg_vs_20 = rel(close_hyg[i], hyg_20[i])
        rsp_vs_50 = rel(close_rsp[i], rsp_50[i])
        iwm_vs_50 = rel(close_iwm[i], iwm_50[i])
        qqqe_vs_20 = rel(close_qqqe[i], qqqe_20[i])
        xly_xlp_vs_50 = rel(xly_xlp[i], xly_xlp_50[i])
        dxy_vs_50 = rel(close_dxy[i], dxy_50[i])
        dxy_vs_200 = rel(close_dxy[i], dxy_200[i])
        cper_vs_50 = rel(close_cper[i], cper_50[i])
        ndx_spx_roc20 = (ndx_spx[i] / ndx_spx[i - 20] - 1.0) if i >= 20 else float("nan")

        p1 = (v44.ls(spx_vs_200, -0.020, 0.040, 4) + v44.ls(qqq_vs_50, -0.025, 0.030, 5) +
              v44.ls(qqq_vs_e20, -0.020, 0.020, 4) + v44.ls(spx_dd60, -0.060, -0.005, 5) +
              v44.ls(qqq_dd252, -0.100, -0.010, 5) + v44.ls(rsi14, 42.0, 62.0, 7))
        p2 = (v44.ls(vr, 0.99, 0.83, 10) + v44.ls(vix_vs_50, 0.16, -0.12, 4) +
              v44.ls(vix9d_vix, 1.04, 0.86, 3) + v44.ls(rv20, 0.30, 0.13, 4) +
              v44.ls(mv_vs50, 0.12, -0.08, 4) + v44.ls(mv_t1, 130.0, 80.0, 3))
        p3 = (v44.ls(hyg_vs_50, -0.015, 0.010, 6) + v44.ls(jnk_vs_50, -0.015, 0.010, 4) +
              v44.ls(hyg_vs_20, -0.010, 0.008, 4))
        p4 = (v44.ls(rsp_vs_50, -0.020, 0.025, 5) + v44.ls(iwm_vs_50, -0.030, 0.025, 3) +
              v44.ls(qqqe_vs_20, -0.020, 0.020, 3) + v44.ls(xly_xlp_vs_50, -0.025, 0.025, 4))
        p5 = (v44.ls(dxy_vs_50, 0.020, -0.015, 5) + v44.ls(dxy_vs_200, 0.045, -0.025, 3) +
              v44.ls(cper_vs_50, -0.045, 0.035, 2.5) + v44.ls(ndx_spx_roc20, -0.025, 0.025, 2.5))

        a_pts = (p1 + v44.ls(vr, 0.96, 0.82, 12) + v44.ls(rv20, 0.28, 0.13, 8) +
                 v44.ls(mv_vs50, 0.10, -0.08, 4) + v44.ls(mv_t1, 125.0, 78.0, 6) +
                 v44.ls(hyg_vs_50, -0.010, 0.010, 5) + v44.ls(rsp_vs_50, -0.015, 0.025, 5))
        tot_raw = p1 + p2 + p3 + p4 + p5
        a_raw = a_pts / 70.0 * 100.0
        tot_raw_list.append(tot_raw)
        a_raw_list.append(a_raw)

        rows.append({
            "date": dates[i],
            "SPX_vs_200": spx_vs_200, "QQQ_vs_50": qqq_vs_50, "QQQ_vs_20": qqq_vs_20,
            "QQQ_vs_E20": qqq_vs_e20, "RSI14": rsi14, "VIX": close_vix[i], "VR": vr,
            "RVol20": rv20, "HYG_vs_20": hyg_vs_20, "MOVE_T1": mv_t1, "IRX_T1": irx_t1[i],
            "TOT_Raw": tot_raw, "A_Raw": a_raw,
            "AggRS": "SOXL" if (not is_na(sq_e10[i]) and not is_na(sq_e60[i]) and sq_e10[i] >= sq_e60[i]) else "TQQQ",
            "SGOV_ON": (not is_na(irx_t1[i]) and irx_t1[i] >= 1.0),
        })

    tot_e2 = v44.ema(tot_raw_list, 2)
    a_e2 = v44.ema(a_raw_list, 2)
    for i in range(n):
        rows[i]["TOT_E2"] = tot_e2[i]
        rows[i]["A_E2"] = a_e2[i]

    prev, ob, sw, dsc = "Moderate", False, [], 99
    for i in range(n):
        r = rows[i]
        if is_na(r["SPX_vs_200"]) or is_na(r["TOT_E2"]):
            r["state"] = "Moderate"
            prev = "Moderate"
            continue
        rsw = sum(1 for x in sw if x >= i - 60)
        cb = (r["RSI14"] < 30.0 and r["VR"] >= 1.05 and r["QQQ_vs_20"] <= -0.05)
        hb = (r["SPX_vs_200"] <= (-0.010 if prev != "Cash" else 0.0)) and (not cb)
        tb_in = (r["SPX_vs_200"] > 0.0 and r["QQQ_vs_20"] > 0.0 and r["VIX"] < 21.5 and r["VR"] < 0.93 and r["HYG_vs_20"] > -0.005 and r["TOT_Raw"] >= 50.0)
        tb_stay = (r["SPX_vs_200"] > 0.0 and r["QQQ_vs_20"] > -0.010 and r["VIX"] < 23.5 and r["VR"] < 0.96 and r["HYG_vs_20"] > -0.010)
        if r["RSI14"] >= 78.0:
            ob = True
        elif ob and r["RSI14"] <= 70.0:
            ob = False
        cd_blk = (rsw >= 5) and (dsc < 5)
        sc_ok = (r["TOT_E2"] >= 56.0) and (not cd_blk)
        agg_enter = (r["TOT_E2"] >= 56.0 and r["A_E2"] >= 84.0 and r["SPX_vs_200"] > 0.0 and r["QQQ_vs_50"] > 0.0 and r["QQQ_vs_E20"] > 0.0 and r["RSI14"] >= 52.0 and r["RVol20"] <= 0.28 and (not ob))
        agg_stay = (r["TOT_E2"] >= 48.0 and r["A_E2"] >= 74.0 and r["SPX_vs_200"] > 0.0 and r["QQQ_vs_50"] > -0.015 and r["RSI14"] >= 47.0 and r["RVol20"] <= 0.33 and (not ob))
        if hb:
            st = "Cash"
        elif prev == "Cash":
            st = "Aggressive" if agg_enter else ("Moderate" if (sc_ok or cb or tb_in) else "Cash")
        elif prev == "Moderate":
            st = "Aggressive" if agg_enter else ("Cash" if (r["TOT_E2"] < 48.0 and not cb and not tb_stay) else "Moderate")
        else:
            st = "Cash" if (r["TOT_E2"] < 48.0 and not cb and not tb_stay) else ("Aggressive" if agg_stay else "Moderate")
        if st != prev:
            sw.append(i)
            dsc = 0 if st == "Cash" else dsc + 1
        else:
            dsc += 1
        prev = st
        r["state"] = st

    streak = 1
    last_st = rows[-1]["state"]
    for i in range(n - 2, -1, -1):
        if rows[i]["state"] == last_st:
            streak += 1
        else:
            break
    rows[-1]["streak"] = streak
    rows[-1]["prev_state"] = rows[-2]["state"]
    rows[-1]["prev_aggrs"] = rows[-2]["AggRS"]
    return {r["date"]: r for r in rows}, rows[-1]


def main():
    payload = json.loads(BASE_PAYLOAD.read_text(encoding="utf-8"))

    base_dates = payload["dates"]
    last_excel_date = base_dates[-1]
    v44_by_date, _ = compute_v44_series()
    new_dates = sorted([d for d in v44_by_date.keys() if d > last_excel_date])

    n_base = len(base_dates)
    raw_bytes = base64.b64decode(payload["retB64"])
    cols = [list(struct.unpack_from(f"<{n_base}f", raw_bytes, c * n_base * 4)) for c in range(57)]

    if new_dates:
        etf_syms = ["QQQ", "TQQQ", "QLD", "VOO", "TLT", "UPRO", "SOXL", "USD", "SGOV"]
        ohlc = {s: fetch_etf_ohlc(s, "6mo") for s in etf_syms}
        valid_new_dates = [d for d in new_dates if all(d in ohlc[s] for s in etf_syms)]

        sig_code = {"Cash": "0", "Moderate": "1", "Aggressive": "2"}
        prev_date = last_excel_date

        for d in valid_new_dates:
            r_etf = {}
            for s in etf_syms:
                prev_d = prev_date
                if prev_d not in ohlc[s]:
                    avail = [k for k in sorted(ohlc[s].keys()) if k < d]
                    prev_d = avail[-1]
                p0, p1 = ohlc[s][prev_d], ohlc[s][d]
                cc = (p1["a"] / p0["a"] - 1.0) if p0["a"] else 0.0
                adj_factor = (p1["a"] / p1["c"]) / (p0["a"] / p0["c"]) if (p1["c"] and p0["c"] and p0["a"]) else 1.0
                co = ((p1["o"] * adj_factor) / p0["c"] - 1.0) if p0["c"] else 0.0
                oc = (p1["c"] / p1["o"] - 1.0) if p1["o"] else 0.0
                r_etf[s] = (cc, co, oc)

            row_v44 = v44_by_date[d]
            prev_sgov_on = payload["sgovActive"][-1] == "1"
            prev_aggrs = payload["aggrsAsset"][-1]
            comb = lambda fn: tuple(fn(k) for k in range(3))

            series_vals = [
                comb(lambda k: -r_etf["QQQ"][k]),
                r_etf["QQQ"], r_etf["TQQQ"], r_etf["QLD"], r_etf["VOO"], r_etf["TLT"],
                r_etf["UPRO"], r_etf["SOXL"], r_etf["USD"],
                comb(lambda k: 0.5 * r_etf["QQQ"][k] + 0.5 * r_etf["TQQQ"][k]),
                comb(lambda k: 0.75 * r_etf["QQQ"][k] + 0.25 * r_etf["TQQQ"][k]),
                comb(lambda k: 0.5 * r_etf["UPRO"][k] + 0.5 * r_etf["QQQ"][k]),
                comb(lambda k: 0.5 * r_etf["VOO"][k] + 0.5 * r_etf["QQQ"][k]),
                comb(lambda k: 0.5 * r_etf["SOXL"][k]),
                comb(lambda k: 0.5 * r_etf["SOXL"][k] + 0.5 * r_etf["TQQQ"][k]),
                comb(lambda k: 0.75 * r_etf["SOXL"][k]),
                comb(lambda k: 0.75 * r_etf["SOXL"][k] + 0.25 * r_etf["TQQQ"][k]),
                r_etf["SGOV"] if prev_sgov_on else (0.0, 0.0, 0.0),
                r_etf["SOXL"] if prev_aggrs == "S" else r_etf["TQQQ"],
            ]
            for s_idx, tup in enumerate(series_vals):
                for k in range(3):
                    cols[s_idx * 3 + k].append(float(tup[k]))

            payload["dates"].append(d)
            v44_ch = sig_code[row_v44["state"]]
            for j in range(16):
                if j == 13:
                    payload["sigs"][j] += v44_ch
                else:
                    payload["sigs"][j] += payload["sigs"][j][-1]

            cur_ag = "S" if row_v44["AggRS"] == "SOXL" else "T"
            payload["aggrsAsset"] += cur_ag
            payload["aggrsSw"] += ("1" if cur_ag != prev_aggrs else "0")
            payload["sgovActive"] += ("1" if row_v44["SGOV_ON"] else "0")
            prev_date = d

        n_new = len(payload["dates"])
        buf = bytearray()
        for c in range(57):
            buf.extend(struct.pack(f"<{n_new}f", *cols[c]))
        payload["retB64"] = base64.b64encode(bytes(buf)).decode("ascii")

    latest_date = payload["dates"][-1]
    sig_row = v44_by_date[latest_date]
    st = sig_row["state"]
    sgov_on = sig_row["SGOV_ON"]
    aggrs = sig_row["AggRS"]

    if st == "Cash":
        pos_c25 = "100% SGOV" if sgov_on else "100% 現金"
        pos_c24 = pos_c25
        pos_c21 = "100% 現金"
    elif st == "Moderate":
        pos_c25 = pos_c24 = pos_c21 = "100% UPRO"
    else:
        pos_c25 = f"100% {aggrs}"
        pos_c24 = pos_c21 = "100% SOXL"

    changed = (st != sig_row["prev_state"]) or (st == "Aggressive" and aggrs != sig_row["prev_aggrs"])
    action_txt = (
        f"🚨 今日換倉：{sig_row['prev_state'].upper()} → {st.upper()}"
        if st != sig_row["prev_state"]
        else (f"🔄 AggRS 輪動：{sig_row['prev_aggrs']} → {aggrs}" if changed else f"⏸️ 維持不動（連持 {sig_row['streak']} 日）")
    )
    hkt_now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M HKT")

    payload["liveSignal"] = {
        "date": latest_date,
        "updatedHKT": hkt_now,
        "state": st.upper(),
        "action": action_txt,
        "changed": changed,
        "posC25": pos_c25,
        "posC24": pos_c24,
        "posC21": pos_c21,
        "totE2": round(sig_row["TOT_E2"], 1),
        "totRaw": round(sig_row["TOT_Raw"], 1),
        "aE2": round(sig_row["A_E2"], 1),
        "spx200": round(sig_row["SPX_vs_200"] * 100, 2),
        "aggrs": aggrs,
        "irx": round(sig_row["IRX_T1"], 3),
        "sgovOn": sgov_on,
        "vix": round(sig_row["VIX"], 2),
    }

    html = TEMPLATE_HTML.read_text(encoding="utf-8")
    html = html.replace("__LATEST_DATE__", latest_date)
    html = html.replace("__TOTAL_DAYS__", f"{len(payload['dates']):,}")
    final_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    OUT_HTML.write_text(html.replace("__DATA_PAYLOAD__", final_json), encoding="utf-8")
    print(f"Generated {OUT_HTML.name} ({OUT_HTML.stat().st_size/1024:.1f} KB) | Latest: {latest_date} | Signal: {st.upper()} ({pos_c25})")


if __name__ == "__main__":
    main()
