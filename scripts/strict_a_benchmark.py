#!/usr/bin/env python3
"""Strict-A seat forecast benchmark based on SSS V1/V2 and Mizumoto feature ideas.

Research design:
- July/August: model fitting for the September development comparison.
- September: ONLY pre-holdout model selection.
- October 1 - November 25: LOCKED retrospective holdout.
- October/November outcomes may refresh historical predictors for later days,
  but never set weights, hyperparameters, label thresholds, or model selection.
- A is an observed high-output proxy, NOT a verified setting 6.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scripts import train_slot_models as old
from scripts import train_slot_models_v2 as v2

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "strict_model_results.json"
LABELS = ((2000, 1000), (4000, 1500), (5000, 1500),
          (6000, 1500), (6000, 2000), (7000, 2000), (7000, 2500))
PRIMARY = (6000, 1500)  # fixed before examining holdout
TRAIN_EARLY_END = "2026-08-31"
TRAIN_END = "2026-09-30"
TEST_FROM, TEST_TO = "2026-10-01", "2026-11-25"
NON_AT = re.compile(
    r"ジャグラー|タコスロ|ディスクアップ|ハナビ|サンダー|アレックス|"
    r"不二子BT|クレアの秘宝伝|ケロット|うみねこ|A.?SLOT|"
    r"BONUS TRIGGER|SHAKE|ドッチ|HI-EVOLUTION ZERO TYPE.?ART",
    re.IGNORECASE,
)
CANDIDATES = (
    "prior",
    "v1_l2", "v2_l2",
    "mizumoto_l2", "mizumoto_l2_loose",
    "mizumoto_trees", "v2_trees",
)
RANK_K = (1, 3, 5, 10)
SOURCE = "data/records.json; 450-451 daily records; layout: verified seat-mapping where available"


def jst_today():
    return datetime.now(timezone(timedelta(hours=9))).date()


def condition(s):
    d = date.fromisoformat(s)
    if d.day % 10 == 5:
        return "5"
    if d.day % 10 == 9:
        return "9"
    return "weekend" if d.weekday() >= 5 else "weekday"


def is_eligible(machine):
    return bool(machine) and NON_AT.search(machine) is None


def read_layout():
    fp = ROOT / "data" / "floor_inventory.json"
    if not fp.exists():
        return {}
    raw = json.loads(fp.read_text(encoding="utf-8"))
    result = {}
    for item in raw.get("seats", []):
        number = int(item.get("number") or 0)
        if not number:
            continue
        # Do not treat unverified placement as a geographic island.
        if item.get("position_level") in ("on-site-row-order", "source-verified", "verified",
                                          "user-on-site-row-order"):
            block = str(item.get("corridor") or "").strip()
            if block:
                result[number] = block
    return result


def make_rows(source, layout, min_g, min_diff):
    """Create strictly pre-target-date features for each tested label definition."""
    history = defaultdict(list)
    machine_daily = defaultdict(list)
    mach_hits, mach_n, seat_hits, seat_n = Counter(), Counter(), Counter(), Counter()
    cond_hits, cond_n = Counter(), Counter()
    seat_cond_hits, seat_cond_n = Counter(), Counter()
    block_hits, block_n = Counter(), Counter()
    # Historic daily machine mean: relative-difference feature from Mizumoto.
    past_machine_day_avg = {}
    prior_size = {}
    global_hits = global_n = 0
    rows_by_day = {}
    latest_source = None
    for d, entries in source.items():
        actual = {}
        for num, raw in entries.items():
            row = dict(raw)
            row["A"] = int(row["games"] >= min_g and row["diff"] >= min_diff)
            row["date"] = d
            actual[num] = row
        target_condition = condition(d)
        group = []
        for num, today in actual.items():
            prior = history.get(num)
            if not prior:
                continue
            machine = prior[-1]["machine"]
            if not is_eligible(machine):
                continue
            base = v2.enhanced_features(
                num, d, history, mach_hits, mach_n, seat_hits, seat_n,
                global_hits, global_n, machine_daily, prior_size,
            )
            if base is None:
                continue
            global_rate = (global_hits + 2) / (global_n + 20) if global_n else .07
            mrate = (mach_hits[machine] + 15 * global_rate) / (mach_n[machine] + 15)
            ck = (machine, target_condition)
            sk = (num, target_condition)
            mc = (cond_hits[ck] + 12 * mrate) / (cond_n[ck] + 12)
            sc = (seat_cond_hits[sk] + 10 * global_rate) / (seat_cond_n[sk] + 10)
            block = layout.get(num)
            if block:
                br = (block_hits[block] + 20 * global_rate) / (block_n[block] + 20)
                observed_block = 1.0
            else:
                br = global_rate
                observed_block = 0.0
            prior7 = prior[-7:]
            last = prior[-1]
            last_mavg = past_machine_day_avg.get((last["date"], last["machine"]), 0.0)
            residual = old.bound((last["diff"] - last_mavg) / 5000, -1, 1)
            recent_residual = sum(old.bound(
                (a["diff"] - past_machine_day_avg.get((a["date"], a["machine"]), 0.0)) / 5000,
                -1, 1) for a in prior7) / len(prior7)
            machine_hist = machine_daily[machine]
            last7 = machine_hist[-7:]
            last28 = machine_hist[-28:]
            def smoothed_rate(observations, rate):
                h = sum(a for a, b in observations)
                n = sum(b for a, b in observations)
                return (h + 12 * rate) / (n + 12)
            m7 = smoothed_rate(last7, mrate)
            m28 = smoothed_rate(last28, mrate)
            diffs = [old.bound(x["diff"] / 5000, -1, 1) for x in prior7]
            # Water-style: condition, block, residual, trend, repeatability, risk.
            extras = [
                mc, sc, br, observed_block,
                residual, recent_residual, m7 - m28,
                sum(diffs) / len(diffs),
                sum(float(x["diff"] <= -2000) for x in prior7) / len(prior7),
                min(1., sum(x["games"] for x in prior7) / (8000 * len(prior7))),
                float(target_condition in ("5", "9")),
                float(target_condition == "weekend"),
            ]
            group.append({"number":num, "machine":machine, "x":base + extras,
                          "y":today["A"], "diff":today["diff"], "games":today["games"],
                          "last_diff":last["diff"], "last_games":last["games"]})
        rows_by_day[d] = group
        by_machine = defaultdict(lambda: [0, 0])
        today_size = Counter()
        today_sum = Counter()
        today_n = Counter()
        for num, row in actual.items():
            mach = row["machine"]
            y = row["A"]
            today_size[mach] += 1
            today_sum[mach] += row["diff"]
            today_n[mach] += 1
            history[num].append(row)
            mach_hits[mach] += y
            mach_n[mach] += 1
            seat_hits[num] += y
            seat_n[num] += 1
            global_hits += y
            global_n += 1
            by_machine[mach][0] += y
            by_machine[mach][1] += 1
            k = (mach, target_condition)
            cond_hits[k] += y
            cond_n[k] += 1
            sk = (num, target_condition)
            seat_cond_hits[sk] += y
            seat_cond_n[sk] += 1
            if num in layout:
                block_hits[layout[num]] += y
                block_n[layout[num]] += 1
        for mach, (hits, total) in by_machine.items():
            machine_daily[mach].append((hits, total))
        for mach, total in today_n.items():
            past_machine_day_avg[(d, mach)] = today_sum[mach] / total
        prior_size = today_size
        latest_source = actual

    # Forecast date follows the newest source date AND local current date.
    last_date = max(source)
    forecast_date = max(date.fromisoformat(last_date) + timedelta(days=1),
                        jst_today() + timedelta(days=1)).isoformat()
    live = []
    cond = condition(forecast_date)
    for num, last in (latest_source or {}).items():
        prior = history[num]
        mach = last["machine"]
        if not is_eligible(mach):
            continue
        base = v2.enhanced_features(
            num, forecast_date, history, mach_hits, mach_n, seat_hits, seat_n,
            global_hits, global_n, machine_daily, prior_size,
        )
        if base is None:
            continue
        global_rate = (global_hits + 2) / (global_n + 20)
        mr = (mach_hits[mach] + 15 * global_rate) / (mach_n[mach] + 15)
        ck = (mach, cond)
        sk = (num, cond)
        mc = (cond_hits[ck] + 12 * mr) / (cond_n[ck] + 12)
        sc = (seat_cond_hits[sk] + 10 * global_rate) / (seat_cond_n[sk] + 10)
        block = layout.get(num)
        br = ((block_hits[block] + 20 * global_rate) / (block_n[block] + 20)
              if block else global_rate)
        prior7 = prior[-7:]
        last_mavg = past_machine_day_avg.get((last_date, mach), 0.)
        residual = old.bound((last["diff"] - last_mavg) / 5000, -1, 1)
        recent_residual = sum(old.bound(
            (r["diff"] - past_machine_day_avg.get((r["date"], r["machine"]), 0.)) / 5000,
            -1, 1) for r in prior7) / len(prior7)
        m = machine_daily[mach]
        def smr(els):
            h = sum(a for a, b in els)
            n = sum(b for a, b in els)
            return (h + 12 * mr) / (n + 12)
        extras = [
            mc, sc, br, float(bool(block)),
            residual, recent_residual, smr(m[-7:]) - smr(m[-28:]),
            sum(old.bound(r["diff"] / 5000, -1, 1) for r in prior7) / len(prior7),
            sum(float(r["diff"] <= -2000) for r in prior7) / len(prior7),
            min(1., sum(r["games"] for r in prior7) / (8000 * len(prior7))),
            float(cond in ("5", "9")), float(cond == "weekend"),
        ]
        live.append({"number":num, "machine":mach, "x":base + extras,
                     "last_diff":last["diff"], "last_games":last["games"]})
    return rows_by_day, live, last_date, forecast_date


def candidate_prob(name, train_rows, test_rows):
    xs = np.asarray([r["x"] for r in test_rows], dtype=np.float64)
    if name == "prior":
        return np.clip(.65 * xs[:, 1] + .35 * xs[:, 2], 1e-5, 1 - 1e-5), None
    if name.startswith("v1"):
        dim = 9
    elif name.startswith("v2"):
        dim = len(v2.SEAT_FEATURES)
    else:
        dim = xs.shape[1]
    tx = np.asarray([r["x"][:dim] for r in train_rows], dtype=np.float64)
    target = np.asarray([r["y"] for r in train_rows], dtype=int)
    if len(set(target)) < 2:
        raise ValueError("Training labels have only one class")
    if name.endswith("trees"):
        model = HistGradientBoostingClassifier(
            learning_rate=.05, max_iter=80, max_leaf_nodes=8,
            max_depth=3, min_samples_leaf=60, l2_regularization=4.,
            early_stopping=False, random_state=17,
        )
    else:
        c = 1.0 if name == "mizumoto_l2_loose" else .25
        model = make_pipeline(StandardScaler(), LogisticRegression(
            C=c, max_iter=250, solver="lbfgs"))
    model.fit(tx, target)
    probs = model.predict_proba(xs[:, :dim])[:, 1]
    return np.clip(probs, 1e-5, 1-1e-5), model


def scores(by_day, probs):
    """No same-day outcomes are used in ranking. Label only for retrospective scoring."""
    daykeys = sorted(by_day)
    flat = [x for d in daykeys for x in by_day[d]]
    if not flat:
        raise ValueError("Missing evaluation rows")
    if len(flat) != len(probs):
        raise AssertionError("Prediction and observation lengths differ")
    y = np.asarray([x["y"] for x in flat], dtype=float)
    p = np.asarray(probs, dtype=float)
    p = np.clip(p, 1e-5, 1-1e-5)
    loss = float(np.mean(-(y*np.log(p)+(1-y)*np.log(1-p))))
    brier = float(np.mean((y-p)**2))
    totals = {k: {"hits":0, "picks":0, "diff":0., "deep_loss":0,
                  "expected_random":0.} for k in RANK_K}
    day_results = []
    offset = 0
    for d in daykeys:
        batch = by_day[d]
        count = len(batch)
        if not count:
            continue
        ranking = sorted(range(count), key=lambda i:(-p[offset+i], batch[i]["number"]))
        base_rate = sum(r["y"] for r in batch) / count
        day_summary = {"date":d, "base_rate":round(base_rate,5)}
        for k in RANK_K:
            chosen = [batch[i] for i in ranking[:k]]
            hits = sum(r["y"] for r in chosen)
            z = totals[k]
            z["hits"] += hits
            z["picks"] += len(chosen)
            z["diff"] += sum(r["diff"] for r in chosen)
            z["deep_loss"] += sum(r["diff"] <= -2000 for r in chosen)
            z["expected_random"] += len(chosen) * base_rate
            if k in (1,3,5):
                day_summary["top%d_hits" % k] = hits
        offset += count
        day_results.append(day_summary)
    out = {"days":len(day_results), "seat_predictions":len(flat),
           "base_rate_pct":round(100*float(np.mean(y)),2),
           "log_loss":round(loss,5), "brier":round(brier,5)}
    for k,z in totals.items():
        out["top%d" % k] = {
            "hits":int(z["hits"]), "picks":z["picks"],
            "precision_pct":round(100*z["hits"]/max(1,z["picks"]),2),
            "random_pct":round(100*z["expected_random"]/max(1,z["picks"]),2),
            "lift":round(z["hits"]/max(1e-8,z["expected_random"]),3),
            "mean_diff":round(z["diff"]/max(1,z["picks"]),1),
            "deep_loss_pct":round(100*z["deep_loss"]/max(1,z["picks"]),2),
        }
    out["objective"] = round(sum(w*out["top%d" % k]["precision_pct"]
                                 for k,w in ((1,.2),(3,.3),(5,.5))),4)
    out["day_details"] = day_results
    return out


def flatten(byday):
    return [r for day in sorted(byday) for r in byday[day]]


def take_dates(grouped, start, end):
    return {d:rows for d,rows in grouped.items() if start <= d <= end and rows}


def summarize(result):
    return {k:v for k,v in result.items() if k != "day_details"}


def run_label(source, layout, gmin, dmin):
    dayrows, live, last_day, forecast_day = make_rows(source, layout, gmin, dmin)
    early = take_dates(dayrows, "2026-07-08", TRAIN_EARLY_END)
    sep = take_dates(dayrows, "2026-09-01", TRAIN_END)
    hold = take_dates(dayrows, TEST_FROM, TEST_TO)
    early_rows = flatten(early)
    sep_rows = flatten(sep)
    hold_rows = flatten(hold)
    validation = {}
    for name in CANDIDATES:
        p, _ = candidate_prob(name, early_rows, sep_rows)
        validation[name] = scores(sep, p)
    # The selection metric is fixed prior to the October holdout.
    ordered = sorted(CANDIDATES, key=lambda n:(-validation[n]["objective"],
                                               validation[n]["log_loss"], n))
    winner = ordered[0]
    # A minimum gain protects against selecting added complexity on sparse Sept labels.
    if winner != "prior" and validation[winner]["objective"] < validation["prior"]["objective"] + 1.0:
        winner = "prior"
    train_all = early_rows + sep_rows
    test_results = {}
    # Report all model families on the locked holdout, never reselect on it.
    for name in CANDIDATES:
        p, _ = candidate_prob(name, train_all, hold_rows)
        test_results[name] = summarize(scores(hold, p))
    # Live deployment can use all past observations AFTER the locked comparison.
    # The retrospective test above still uses the Sep-frozen coefficients.
    live_train = flatten(take_dates(dayrows, "2026-07-08", last_day))
    live_p, _ = candidate_prob(winner, live_train, live)
    ranked = sorted(
        ({ "number":r["number"], "machine":r["machine"],
           "strict_A_probability":round(float(prob),5),
           "prior_day_diff":round(r["last_diff"]),
           "prior_day_games":round(r["last_games"])}
          for r,prob in zip(live, live_p)),
        key=lambda x:(-x["strict_A_probability"], x["number"]))
    # The test set has NEVER determined winner; only September.
    return {
        "label":{"min_games":gmin,"min_diff":dmin,
                 "description":"G >= %d and diff >= +%d (observed proxy, not confirmed high setting)" % (gmin,dmin)},
        "sampling":{"development_train_dates":len(early),
                    "validation_dates":len(sep),"holdout_dates":len(hold),
                    "development_positive_rate_pct":round(
                         100*sum(r["y"] for r in early_rows)/len(early_rows),2),
                    "holdout_positive_rate_pct":round(
                         100*sum(r["y"] for r in hold_rows)/len(hold_rows),2),
                    "candidate_filter":"AT-like only; excludes A-type/Juggler/technical play"},
        "selection":{"metric":"Sep: 0.2*Top1 + 0.3*Top3 + 0.5*Top5 precision; 1pt complexity guard",
                     "chosen":winner,
                     "validation":{k:summarize(v) for k,v in validation.items()}},
        "holdout":{"dates":[TEST_FROM,TEST_TO],
                   "models":test_results,
                   "selected_model":winner,
                   "selected_metrics":test_results[winner]},
        "forecast":{"date":forecast_day, "history_latest":last_day,
                    "live_refit_through":last_day, "hyperparameters_selected_through":TRAIN_END,
                    "top20":ranked[:20], "candidates":len(ranked)}
    }


def main():
    raw_source = old.complete_daily_records()
    # A scraped day can contain 450 valid seat IDs but bogus zero differences.
    # Such days are unknown labels, not 450 true negatives.
    quarantined = [d for d,rows in raw_source.items()
                   if sum(abs(r["diff"]) > 1e-9 for r in rows.values())
                      < max(25, int(.05 * len(rows)))]
    source = {d:rows for d,rows in raw_source.items() if d not in quarantined}
    if len(source) < 100 or any(len(x) < 400 for x in source.values()):
        raise ValueError("Incomplete store data not accepted for training")
    layout = read_layout()
    reports = {}
    for gmin,dmin in LABELS:
        label = "%dG_+%d" % (gmin,dmin)
        out = run_label(source,layout,gmin,dmin)
        reports[label] = out
        val = out["selection"]["validation"][out["selection"]["chosen"]]
        hold = out["holdout"]["selected_metrics"]
        print("STRICT_A_MATRIX",json.dumps({
            "label":label, "dev_positive_pct":out["sampling"]["development_positive_rate_pct"],
            "selected":out["selection"]["chosen"],
            "sep_top5_pct":val["top5"]["precision_pct"],
            "test_top1_pct":hold["top1"]["precision_pct"],
            "test_top3_pct":hold["top3"]["precision_pct"],
            "test_top5_pct":hold["top5"]["precision_pct"],
            "test_avg_diff_top5":hold["top5"]["mean_diff"],
            "test_random_top5_pct":hold["top5"]["random_pct"],
        },ensure_ascii=False))
    primary = "%dG_+%d" % PRIMARY
    doc = {
        "schema":1, "generated_at_jst":datetime.now(timezone(timedelta(hours=9))).isoformat(),
        "source":SOURCE,
        "original_days":len(raw_source),
        "usable_days":len(source), "quarantined_days":quarantined,
        "data_latest":max(source),
        "split":{"early_train_end":TRAIN_EARLY_END,"validation":"2026-09-01..2026-09-30",
                 "holdout":"2026-10-01..2026-11-25","locked":True},
        "primary":primary,"labels":reports,
        "method":{
          "model_families":"prior smoothed historical rates, SSS V1/V2 logistic, Mizumoto-style logistic, small gradient boosted trees",
          "extra_features":["5/9/weekend conditional machine/seat rates","verified block A rate",
                            "seat minus same-day model average difference",
                            "short vs long model trend","recent seat difference/games/loss risk"],
          "model_selection":"September only; October-November never used to select thresholds, models, hyperparameters, or fit weights",
          "strong_A":"fixed 6000G/+1500 coins primary; sensitivity matrix is diagnostic only",
          "warning":"A is observed output plus play volume, not a direct high-setting label; high-volume and volatile machines can be favored",
          "position":"Only verified corridor metadata used; unknown positions receive no speculative corridor feature",
          "current_forecast":"Holdout coefficients frozen at Sep 30; current forecast refits selected method on all available previous days with fixed hyperparameters"},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("STRICT_A_SELECTED",json.dumps({
        "primary":primary,
        "selected":reports[primary]["selection"]["chosen"],
        "holdout":reports[primary]["holdout"]["selected_metrics"],
        "next_date":reports[primary]["forecast"]["date"],
        "top5":reports[primary]["forecast"]["top20"][:5]
    },ensure_ascii=False))
    return doc


if __name__ == "__main__":
    main()
