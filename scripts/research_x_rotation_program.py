#!/usr/bin/env python3
"""Retrospective source-aware six-roster program analysis for P-ARK Kita-Senju SSS.

The monthly X post archive reproduces candidate machine/area groupings, but
historical upload timestamps have not been individually authenticated.
Therefore: DO NOT call any November group evaluation a live forecast result.

Labels are proxies: high-output G>=6000 and diff>=1500. A reported "456" or
rainbow is not directly observable here. Zone coordinates are inferred from
dated mapping and may be stale after machine swaps.

Always use prior days ONLY for ranking each event day. A promoter roster is
not a verified list of winning machines or exact physical adjacency.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import date,datetime,timezone,timedelta
from pathlib import Path
import json
import math

from scripts.train_slot_models import complete_daily_records
from scripts.predict_rotation_ensemble import canonical_machine

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/"public"/"x_rotation_program_results.json"
GROUPS=("vvv","vvv2","karakuri","karakuri2","purple","blue")
MIN_G=6000
MIN_DIFF=1500

def load(path):
    return json.loads((ROOT/path).read_text(encoding="utf-8"))

def floor_zones():
    data=load("data/areas.json")
    by_seat={}
    uncertain=0
    for item in data:
        zone=item.get("zone")
        if zone not in ("blue","purple"):
            continue
        n=int(item["number"])
        if n in by_seat and by_seat[n]!=zone:
            uncertain+=1
        by_seat[n]=zone
    if uncertain:
        raise ValueError("Conflicting area labels: cannot use color zone")
    return by_seat

def group_metrics(rows,zone_by_number):
    g=defaultdict(list)
    for n,seat in rows.items():
        machine=canonical_machine(seat["machine"])
        if machine in ("革命機ヴァルヴレイヴ","革命機ヴァルヴレイヴ2","からくり","からくり2"):
            name={"革命機ヴァルヴレイヴ":"vvv","革命機ヴァルヴレイヴ2":"vvv2",
                  "からくり":"karakuri","からくり2":"karakuri2"}[machine]
            g[name].append(seat)
        zone=zone_by_number.get(n)
        if zone in ("purple","blue"):
            g[zone].append(seat)
    result={}
    for name in GROUPS:
        items=g.get(name,[])
        if not items:
            result[name]={"valid":False,"seats":0,"strict":None,"strict_share":None,
                          "mean_games":None,"mean_diff":None,"positive_pct":None}
            continue
        h=sum(item["games"]>=MIN_G and item["diff"]>=MIN_DIFF for item in items)
        n=len(items)
        result[name]={"valid":True,"seats":n,"strict":h,
                      "strict_share":round(h/n,4),
                      "mean_games":round(sum(item["games"] for item in items)/n,1),
                      "mean_diff":round(sum(item["diff"] for item in items)/n,1),
                      "positive_pct":round(100*sum(item["diff"]>0 for item in items)/n,2)}
    return result

def roster_for(d,periods):
    for period in periods:
        if period["start"]<=d<=period["end"] and set(GROUPS).issubset(period["group_ids"]):
            return period
    return None

def history_score(history,target,variant,kind=None):
    hist=[x for x in history if x["date"]<target and x["metrics"]["valid"]]
    if not hist:
        return 0.
    if kind:
        pr=[x for x in hist if x.get("program")==kind]
        if len(pr)>=4:
            hist=pr
    if variant=="frequency":
        return (sum(x["metrics"]["strict"] for x in hist)+.7)/(sum(x["metrics"]["seats"] for x in hist)+18)
    if variant=="recent":
        hist=hist[-7:]
        total_hits=total_seats=0.
        for row in hist:
            gap=(date.fromisoformat(target)-date.fromisoformat(row["date"])).days
            weight=math.exp(-gap/10)
            total_hits+=weight*row["metrics"]["strict"]
            total_seats+=weight*row["metrics"]["seats"]
        return (total_hits+.7)/(total_seats+18)
    if variant=="last_avoid":
        base=history_score(history,target,"frequency",kind)
        return base-(0.01 if hist[-1]["metrics"]["strict_share"]>=.35 else 0.)
    raise ValueError(variant)

def eligible_observation(day,source,periods):
    label=roster_for(day,periods)
    return bool(label and day in source)

def compile_report():
    evidence=load("public/reference/x_rotation_announcements_2026.json")
    periods=evidence["periods"]
    zone_by_number=floor_zones()
    rows_by_day=complete_daily_records()
    metrics_all={day:group_metrics(rows,zone_by_number) for day,rows in rows_by_day.items()}
    histories={k:[] for k in GROUPS}
    evals={name:{"days":0,"top1":0,"top3":0,"eligible_days":0,"expected_top1":0.,"observations":[]} for name in ("frequency","recent","last_avoid")}
    programs=defaultdict(lambda:{"dates":0,"eligible_dates":0,"winners":defaultdict(int),"groups":defaultdict(lambda:{"seat_days":0,"strict":0,"diff_sum":0.0,"top_days":0})})
    timeline=[]
    for day,stats in sorted(metrics_all.items()):
        period=roster_for(day,periods)
        ranked={}
        if period:
            for variant in evals:
                ranked[variant]=sorted(GROUPS,key=lambda g:(-history_score(histories[g],day,variant,period["name"]),g))
            usable=[g for g in GROUPS if stats[g]["valid"]]
            highest=max((stats[g]["strict_share"] for g in usable),default=0.)
            # A day without ANY strict-A seat does not have an observable winner.
            tied=[g for g in usable if highest>0 and stats[g]["strict_share"]==highest]
            row={
                "date":day,"event":period["name"],"event_start":period["start"],
                "evidence_temporal_status":period.get("availability_for_historical_backtest"),
                "groups":stats,"proxy_best_groups":tied,"proxy_highest_strict_share":round(highest,4),
                "past_only_top3":{name:rr[:3] for name,rr in ranked.items()},
                "ranking_is_live_validated":False
            }
            if "2026-11-02"<=day<="2026-11-29":
                timeline.append(row)
                prog=programs[period["name"]]
                prog["dates"]+=1
                for group in GROUPS:
                    m=stats[group]
                    if m["valid"]:
                        prog["groups"][group]["seat_days"]+=m["seats"]
                        prog["groups"][group]["strict"]+=m["strict"]
                        prog["groups"][group]["diff_sum"]+=m["mean_diff"]
                    prog["groups"][group]["top_days"]+=int(group in tied)
                for g in tied:prog["winners"][g]+=1
                if tied:prog["eligible_dates"]+=1
                for name,rr in ranked.items():
                    rec=evals[name]
                    rec["days"]+=1
                    if tied:
                        rec["eligible_days"]+=1
                        rec["top1"]+=int(rr[0] in tied)
                        rec["top3"]+=int(any(x in tied for x in rr[:3]))
                        rec["expected_top1"]+=len(tied)/max(1,len(usable))
                    rec["observations"].append({"date":day,"selected":rr[0],
                                                "top3":rr[:3],
                                                "best":tied,"eligible":bool(tied)})
        for g in GROUPS:
            histories[g].append({"date":day,"metrics":stats[g],
                                 "program":period["name"] if period else None})

    summary={}
    for event,vals in programs.items():
        grp={}
        for k,s in vals["groups"].items():
            grp[k]={"seat_days":s["seat_days"],"strict_A_seats":s["strict"],
                    "strict_A_seat_rate_pct":round(100*s["strict"]/s["seat_days"],2) if s["seat_days"] else None,
                    "proxy_best_days":s["top_days"]}
        summary[event]={"calendar_days":vals["dates"],"days_with_any_proxy_signal":vals["eligible_dates"],
                        "proxy_best_group_count":dict(vals["winners"]),
                        "group_output":grp}

    tests={}
    for name,val in evals.items():
        den=val["eligible_days"]
        # No retrospective tuning of model choice after these observations.
        tests[name]={
            "days":val["days"],"evaluated_days":den,
            "top1_successes":val["top1"],"top1_success_rate_pct":round(100*val["top1"]/den,2) if den else None,
            "top3_successes":val["top3"],"top3_success_rate_pct":round(100*val["top3"]/den,2) if den else None,
            "random_top1_reference_pct":round(100*val["expected_top1"]/den,2) if den else None,
            "daily":val["observations"]
        }

    # Tomorrow (or unchanged earlier forecast target) uses source data only
    # up to latest complete G/diff observations; no future source in ranking.
    top_prev=max(rows_by_day)
    published=load("public/rotation_model_results.json")
    target=published["target_date"]
    if target<=top_prev:
        target=(date.fromisoformat(top_prev)+timedelta(days=1)).isoformat()
    active=roster_for(target,periods)
    future=histories  # Preserve historical event type for prospective same-program prior.
    scores={}
    if active:
        scores={g:history_score(future[g],target,"frequency",active["name"]) for g in GROUPS}
    ranked=sorted(scores,key=lambda g:(-scores[g],g))
    output={
        "schema":1,"generated_at_jst":datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "target_date":target,"last_daily_source_date":top_prev,
        "source":"public/reference/x_rotation_announcements_2026.json and same-day historical G/diff per seat",
        "definitions":{"strict_A":">=6000 games and >=1500 coins",
                       "proxy_best":"Highest strict-A seat RATE among six advertised groups. The label is NOT a verified 456, rainbow, or exact event winner.",
                       "zone_geometry":"Current recorded seat-to-color map; historical mapping may be imperfect.",
                       "days":"2026-11-02 through 2026-11-29; day reported only where >=400 slot seats and roster period was documented",
                       "research_status":"RETROSPECTIVE: original image timestamps have not been fully verified"},
        "campaign_calendar":[{"start":p["start"],"end":p["end"],"name":p["name"],
                              "source_url":p.get("source_url"),
                              "historical_advance_timestamp_verified":p.get("availability_for_historical_backtest")=="pre_target_from_december_1_only"}
                             for p in periods],
        "historical_days":timeline,"program_summary":summary,
        "past_only_diagnostics":tests,
        "forecast":{
            "date":target,"campaign":active["name"] if active else None,
            "program_calendar_reported_before_target":bool(active and active.get("available_from") and active["available_from"]<target),
            "source_is_available_before_target":bool(active and active.get("available_from") and active["available_from"]<target and active.get("original_x_post_url_verified") and active.get("six_group_roster_primary_image_verified")),
            "roster_integrity":"secondary_repost_unverified_original_x_timestamp",
            "groups":[{"id":g,"score_index":round(100*score,3),
                       "prior_day_strict_rate_pct":round(100*score,2),
                       "kind":"expected seat-level strict A rate, no event setting calibration"}
                       for g,score in sorted(scores.items(),key=lambda r:(-r[1],r[0]))],
            "algorithm":"Fixed smoothed frequency of strict-A seats from prior days, small-sample smoothing. Not selected on historical source labels."},
        "warnings":[
            "X candidate pool groups are not all promised winners every day.",
            "Advertised 6-group program does not prove an announced rotation winner on any given date.",
            "These historical November results are RETROSPECTIVE, not a validated pre-event announcement walk-forward.",
            "Even the future campaign roster is presently only secondary-compiled; do not treat as time-verified until original X poster is found.",
            "Do not treat strict-A proxy, best group or model score as setting 6/456 proof.",
            "Higher slot count can yield more hits; ranking uses per-seat observed hit RATES.",
            "2F purple and 1F blue zones follow existing seat-color table, not verified November seating geometry.",
            "Promo campaign and event types remain distinct even when list of six groups is identical.",
        ],
    }
    OUTPUT.write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("X_ROTATION_PROGRAM",json.dumps({
        "calendar":len(output["campaign_calendar"]),
        "days":len(timeline),
        "periods":{k:v["calendar_days"] for k,v in summary.items()},
        "models":{k:{kk:vv for kk,vv in v.items() if kk!="daily"} for k,v in tests.items()},
        "latest":top_prev,"tomorrow":target,
        "rank":output["forecast"]["groups"]},ensure_ascii=False))

if __name__=="__main__":
    compile_report()
