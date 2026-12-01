#!/usr/bin/env python3
"""Three-layer SSS rotation, column and run research forecast.

All historical features are causal: same-day after-the-fact labels are not read
until AFTER that day's forecast has been scored. An unseen published group is
counted as a miss, never silently omitted from evaluation.

This is exploratory source-report prediction, not verified setting prediction.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"public"/"rotation_model_results.json"
RANKS=(1,3,5)
MACHINE_VARIANTS=("frequency","recent","weekly","rotation_blend")
COLUMN_VARIANTS=("frequency","recent","date_condition","rotation_blend")
# Select variant on early dates ONLY; do not select using the November holdout.
MACHINE_VALIDATE=("2026-11-08","2026-11-14")
MACHINE_TEST=("2026-11-15","2026-11-28")
COLUMN_VALIDATE=("2026-09-22","2026-10-31")
COLUMN_TEST=("2026-11-01","2026-11-29")
NON_AT=re.compile(r"ジャグラー|タコスロ|ディスクアップ|ハナビ|サンダー|アレックス|不二子BT|クレアの秘宝伝|ケロット|うみねこ|A.?SLOT|BONUS TRIGGER|SHAKE|ドッチ|バーサス|HI.?EVOLUTION ZERO TYPE.?ART",re.I)
ALIAS=(
 ("からくり2",r"からくりサーカス2"),
 ("からくり",r"(?:^Lからくりサーカス$|(?<!2)からくりサーカス$)"),
 ("青ブタ",r"青春ブタ野郎"),
 ("吉宗",r"真打.?吉宗"),
 ("東リベ",r"東京リベンジャーズ"),
 ("戦コレ6",r"戦国コレクション6"),
 ("化物語",r"化物語"),
 ("防振り",r"痛いのは嫌なので"),
 ("かのかり",r"彼女、お借りします"),
 ("やじきた",r"やじきた道中記"),
 ("リオ2",r"スーパーリオエース2"),
 ("ゾンサガ",r"ゾンビランドサガ"),
 ("とんスキ",r"とんでもスキル"),
 ("新鬼3",r"新鬼武者3"),
 ("ライズ",r"モンスターハンターライズ(?!:サンブレイク)"),
 ("レビュスタ",r"レヴュースタァライト"),
 ("かぐや",r"かぐや様は告らせたい"),
 ("七つま",r"七つの魔剣"),
 ("とある2",r"とある魔術の禁書目録2"),
 ("獣王",r"獣王"),
 ("パリピ",r"パリピ孔明"),
 ("マイVI",r"マイジャグラーVI"),
 ("マイV",r"マイジャグラーV$"),
 ("ワタスタ",r"ワールドダイスター"),
 ("喰霊零",r"喰霊"),
 ("アズレン",r"アズールレーン"),
 ("攻殻",r"攻殻機動隊"),
)
def load(path):
    return json.loads((ROOT/path).read_text(encoding="utf-8"))
def round2(n):
    return round(float(n),2)
def diffdays(a,b):
    return (date.fromisoformat(a)-date.fromisoformat(b)).days
def condition(s):
    d=date.fromisoformat(s)
    return (str(d.day%10),str(d.weekday()))
def sigmoid_rank(x):
    return max(0.,min(100.,x))
def canonical_machine(name):
    name=str(name).strip()
    for label,pat in ALIAS:
        if re.search(pat,name):
            return label
    return name
def machine_dates():
    obj=load("public/reference/suika_rainbow_2026_11.json")
    result={}
    for item in obj.get("reports",[]):
        result[item["date"]]=sorted(set(item.get("machine_labels",[])))
    return dict(sorted(result.items())),obj
def placement_dates():
    raw=load("data/placement_evidence.json")
    dates=defaultdict(list);registry={}
    for x in raw.get("reported_arrangements",[]):
        nums=tuple(sorted(set(int(n) for n in x["machine_numbers"])))
        # Group ID is strict, no hindsight-based merging based on label text.
        gid=x["kind"]+":"+ ",".join(str(n) for n in nums)
        if not nums:
            continue
        dates[x["date"]].append(gid)
        if gid not in registry:
            registry[gid]={"id":gid,"kind":x["kind"],"zone":x.get("zone",""),
                           "floor":x.get("floor",""),
                           "label":x.get("label",""),
                           "numbers":list(nums),"source_url":x.get("source_url"),
                           "physical_seat_order_verified":False}
    return {k:sorted(set(v)) for k,v in sorted(dates.items())},registry

def score_history(name,hist,day,model,family="machine"):
    if not hist:
        return 0.
    past=[x for x in hist if x<day]
    if not past:
        return 0.
    n=len(past)
    age=diffdays(day,past[-1])
    recent=sum(.5**(diffdays(day,x)/7) for x in past)
    frequency=math.log1p(n)
    recent_score=recent*1.7
    last_week=sum(.5**(abs(diffdays(day,x)-7)/2.) for x in past[-4:])
    same_dow=sum(x[-2:] == day[-2:] for x in []) # Do not compare day-of-month strings
    day_weekday=date.fromisoformat(day).weekday()
    weekly=sum(1.0 for x in past if date.fromisoformat(x).weekday()==day_weekday)
    month_end=str(int(day[-2:])%10)
    matching=sum(1 for x in past if str(int(x[-2:])%10)==month_end)
    # These hypotheses are fixed ahead of the 11/15-28 test.
    gap_bonus=0.0
    gaps=[diffdays(b,a) for a,b in zip(past,past[1:])]
    if gaps:
        typical=max(1,sorted(gaps)[len(gaps)//2])
        gap_bonus=math.exp(-abs(age-typical)/7)
    # 7-day cadence is a hypothesis, but reporting days may have been chosen selectively.
    week_cadence=max(.0,1.-abs(age-7)/7)
    if model=="frequency":
        return frequency
    if model=="recent":
        return recent_score
    if model=="weekly":
        return weekly + 0.6*matching + 0.1*frequency
    if model=="date_condition":
        return matching + 0.15*frequency
    if model=="rotation_blend":
        return (0.65*frequency+0.65*recent_score+0.45*weekly+
                0.4*matching+0.35*gap_bonus+0.3*week_cadence)
    raise ValueError(model)

def predict_seen(histories,day,variant,family):
    ranked=[{"key":name,"score":round2(score_history(name,h,day,variant,family)),
             "history_count":len(h),"last_report_date":h[-1],
             "gap_days":diffdays(day,h[-1])}
            for name,h in histories.items() if h and h[-1]<day]
    ranked.sort(key=lambda z:(-z["score"],z["key"]))
    return ranked

def eval_walkforward(observations,from_day,to_day,variants,family):
    history=defaultdict(list)
    results={v:{"dates":0,"hits":Counter(),"reported":0,"seen_reported":0,
                "new_reported":0,"mrr_sum":0.,"first_correct_dates":0,
                "daily":[]} for v in variants}
    for day,actual in sorted(observations.items()):
        unique=set(actual)
        for v in variants:
            ranking=predict_seen(history,day,v,family)
            keys=[r["key"] for r in ranking]
            if from_day<=day<=to_day:
                res=results[v]
                res["dates"]+=1
                res["reported"]+=len(unique)
                present=len(unique.intersection(keys))
                res["seen_reported"]+=present
                res["new_reported"]+=len(unique)-present
                res["first_correct_dates"]+=int(bool(keys and keys[0] in unique))
                for k in RANKS:
                    res["hits"][k]+=len(set(keys[:k])&unique)
                res["mrr_sum"]+=sum(1./(keys.index(x)+1) for x in unique if x in keys)
                res["daily"].append({"date":day,"reports":len(unique),
                                      "known_labels":present,
                                      "unseen_labels":len(unique)-present,
                                      "top1":keys[0] if keys else None,
                                      "top3":keys[:3], "actual":sorted(unique)})
        for name in unique:
            history[name].append(day)
    formatted={}
    for v,r in results.items():
        if not r["dates"]:
            raise RuntimeError("No observation dates in evaluation "+family)
        total=max(1,r["reported"])
        formatted[v]={
            "test_dates":r["dates"],"reported_targets":r["reported"],
            "seen_targets":r["seen_reported"],"unseen_targets":r["new_reported"],
            "candidate_coverage_pct":round2(100*r["seen_reported"]/total),
            "top1_correct_days":r["first_correct_dates"],
            "top1_day_hit_pct":round2(100*r["first_correct_dates"]/r["dates"]),
            "top_k_target_recall_pct":{str(k):round2(100*r["hits"][k]/total) for k in RANKS},
            "mean_reciprocal_rank_per_target":round(r["mrr_sum"]/total,4),
            "daily":r["daily"],
        }
    return formatted

def choose_model(validations,family):
    # A validation window with just 1-2 dates can support only a research comparison.
    # Model complexity penalty requires at least two additional correct targets to
    # displace the conservative frequency baseline.
    baseline=validations["frequency"]
    choice="frequency"
    leader=max(validations.items(),key=lambda x:(x[1]["top_k_target_recall_pct"]["5"],
                                                  x[1]["mean_reciprocal_rank_per_target"],x[0]))
    if leader[0]!="frequency":
        n=baseline["reported_targets"]
        leader_hits=leader[1]["top_k_target_recall_pct"]["5"]*n/100.
        base_hits=baseline["top_k_target_recall_pct"]["5"]*n/100.
        if leader_hits >= base_hits+2:
            choice=leader[0]
    return choice

def full_history(observations):
    hist=defaultdict(list)
    for day,names in sorted(observations.items()):
        for name in set(names):
            hist[name].append(day)
    return hist

def candidate_floor_machines():
    floor=load("data/floor_inventory.json")
    bymachine=defaultdict(list)
    for seat in floor.get("seats",[]):
        machine=str(seat.get("machine") or "")
        if not machine or NON_AT.search(machine):
            continue
        label=canonical_machine(machine)
        bymachine[label].append(int(seat["number"]))
    return dict(bymachine),floor

def x_announced_rotation(target,bymachine):
    """Only apply explicitly dated pre-target promotion, never month-end backfilled posts."""
    f=ROOT/"public/reference/x_rotation_announcements_2026.json"
    if not f.exists():
        return {"active":False,"groups":[],"machine_group_ids":{},"seat_group_ids":{},"photos":[]}
    src=load("public/reference/x_rotation_announcements_2026.json")
    previous=(date.fromisoformat(target)-timedelta(days=1)).isoformat()
    periods=[x for x in src.get("periods",[]) if x["start"]<=target<=x["end"]
             and x.get("available_from") and x["available_from"]<=previous]
    if not periods:
        return {"active":False,"groups":[],"machine_group_ids":{},"seat_group_ids":{},
                "photos":[],"note":"No independently timestamped historical promo is admitted"}
    selected=periods[-1]
    wanted=set(selected["group_ids"])
    bynum={int(n):m for m,nums in bymachine.items() for n in nums}
    all_seats=load("data/floor_inventory.json")["seats"]
    num_machine={int(s["number"]):canonical_machine(s["machine"]) for s in all_seats}
    areas=load("data/areas.json")
    zones=defaultdict(set)
    for a in areas:
        if a.get("zone") in ("blue","purple"):
            zones[a["zone"]].add(int(a["number"]))
    results=[]
    machine_groups=defaultdict(list)
    seat_groups=defaultdict(list)
    for group in src["rotation_groups"]:
        if group["id"] not in wanted:
            continue
        if "match_machine" in group:
            nums=sorted(bymachine.get(group["match_machine"],[]))
            # Can be empty if the current inventory has changed since X was posted.
        else:
            zone=group["match_zone"]
            nums=sorted(zones.get(zone,set()) & set(num_machine))
        for num in nums:
            seat_groups[num].append(group["id"])
            if num in bynum:
                machine_groups[bynum[num]].append(group["id"])
        results.append({
            "id":group["id"],"name":group["name"],
            "kind":"named_machine" if "match_machine" in group else "area_pool",
            "numbers":nums,"seat_count":len(nums),
            "not_guaranteed_winner":True,
        })
    photo=[x for x in src.get("photo_evidence",[])
           if x.get("category") in ("daily_recommendations","rotation_advertisement")
           and (not x.get("published_at_jst") or x["published_at_jst"][:10]<=previous)]
    return {
        "active":True,"primary_x_roster_verified":bool(selected.get("original_x_post_url_verified") and selected.get("six_group_roster_primary_image_verified")),
        "roster_evidence_class":selected.get("roster_evidence_class","unclassified"),
        "campaign":selected["name"],"campaign_from":selected["start"],
        "campaign_through":selected["end"],"available_from":selected["available_from"],
        "groups":results,
        "machine_group_ids":{k:sorted(set(v)) for k,v in machine_groups.items()},
        "seat_group_ids":{str(k):sorted(set(v)) for k,v in seat_groups.items()},
        "photos":[{"id":x["id"],"image_url":x["image_url"],
                   "kind":x["category"],"source_post":x.get("source_post")}
                  for x in photo],
        "note":"ROSTER candidates only: none of these groups is guaranteed to be a daily winning target; 11/30 posters do not retroactively enter old tests"
    }


def physical_runs():
    rows=load("data/areas.json")
    corridors=defaultdict(list)
    for row in rows:
        if row.get("confidence")!="user-on-site-row-order":
            continue
        if not row.get("corridor") or not isinstance(row.get("order"),int):
            continue
        key=(str(row["floor"]),str(row["corridor"]),str(row.get("side")))
        corridors[key].append(row)
    out=[]
    for key,entries in corridors.items():
        xs=sorted(entries,key=lambda x:x["order"])
        # All rows were first physically observed on November 4, not the earlier
        # inferred-from result 'from' dates in inconsistent legacy areas metadata.
        if len(xs)<3:continue
        for width in (2,3,5):
            for i in range(len(xs)-width+1):
                window=xs[i:i+width]
                # Enforce consecutive physical orders, not consecutive seat IDs.
                if any(b["order"]!=a["order"]+1 for a,b in zip(window,window[1:])):
                    continue
                out.append({"length":width,"numbers":[x["number"] for x in window],
                            "floor":key[0],"corridor":key[1],
                            "geometry_verified_from":"2026-11-04",
                            "physical_order_source":"user on-site 2026-11-04"})
    return out

def roundtable_top():
    obj=load("public/model_results.json") if (ROOT/"public/model_results.json").exists() else None
    if not obj:
        return {"available":False,"notes":"Roundtable forecasts are published in the separate legacy model result"}
    try:
        x=obj["roundtable"]["forecast"]["best_per_group"]
        return {"available":True,"picks":x}
    except KeyError:
        return {"available":False}

def main():
    obs_m,suika=machine_dates()
    obs_c,registry=placement_dates()
    machine_val=eval_walkforward(obs_m,*MACHINE_VALIDATE,MACHINE_VARIANTS,"machine")
    column_val=eval_walkforward(obs_c,*COLUMN_VALIDATE,COLUMN_VARIANTS,"column")
    machine_choice=choose_model(machine_val,"machine")
    column_choice=choose_model(column_val,"column")
    # Only after validation selection: inspect the held-out dates.
    machine_test=eval_walkforward(obs_m,*MACHINE_TEST,MACHINE_VARIANTS,"machine")
    column_test=eval_walkforward(obs_c,*COLUMN_TEST,COLUMN_VARIANTS,"column")
    hist_m=full_history(obs_m)
    hist_c=full_history(obs_c)
    bymachine,floor=candidate_floor_machines()
    strict=load("public/strict_model_results.json")
    strong=strict["labels"][strict["primary"]]
    target=strong["forecast"]["date"]
    last_data=floor.get("data_date")
    if target<=last_data:
        raise ValueError("Forecast target must follow latest floor snapshot")
    strict_top=strong["forecast"]["top20"]
    strict_map={int(r["number"]):float(r["strict_A_probability"]) for r in strict_top}
    smax=max(strict_map.values(),default=.2)

    # Stage 1: rank reported full-rainbow machine candidates.
    machine_ranks=predict_seen(hist_m,target,machine_choice,"machine")
    seen_m={r["key"]:r for r in machine_ranks}
    # Use all-daily machine cluster proxy when its report is available.
    # Model selection was frozen on September. The relative 70/25/5 blend was
    # chosen for prospective RESEARCH after reviewing prior reports and must
    # never be marketed as independently holdout-validated.
    proxy_file=ROOT/"public"/"machine_cluster_results.json"
    proxy_data=load("public/machine_cluster_results.json") if proxy_file.exists() else None
    proxy_by_label={}
    if proxy_data and proxy_data.get("forecast",{}).get("date")==target:
        for item in proxy_data["forecast"].get("ranked_all",proxy_data["forecast"]["top20"]):
            label=canonical_machine(item["machine"])
            proxy_by_label[label]=max(proxy_by_label.get(label,0.),
                                     float(item["cluster_proxy_probability"]))
    proxy_values=sorted(proxy_by_label.values())
    def proxy_percentile(label):
        if not proxy_values or label not in proxy_by_label:
            return 0.
        return 100.*sum(x<=proxy_by_label[label] for x in proxy_values)/len(proxy_values)
    seen_values=sorted(x["score"] for x in machine_ranks)
    def report_percentile(label):
        if not seen_values or label not in seen_m:
            return 0.
        return 100.*sum(x<=seen_m[label]["score"] for x in seen_values)/len(seen_values)
    announcement=x_announced_rotation(target,bymachine)
    announced_m=announcement["machine_group_ids"]
    stage1=[]
    for name,nums in bymachine.items():
        if len(nums)<2:continue
        previous=seen_m.get(name)
        base=float(previous["score"]) if previous else 0.
        strong_overlap=max((strict_map.get(num,0.)/smax for num in nums),default=0)
        if proxy_by_label:
            # A missing full-machine source report is not a known negative.
            idx=sigmoid_rank(.70*proxy_percentile(name)+
                             .25*report_percentile(name)+5.*strong_overlap)
        else:
            idx=sigmoid_rank(17*base+(3 if previous else 0)+12*strong_overlap)
        announced=announced_m.get(name,[])
        # Hypothesis-only prospective bonus, NOT calibrated or validated on prior data:
        # named machine is stronger evidence of eligibility than a broad area.
        # A secondary/month-end compiled roster is displayed as a candidate
        # but cannot receive a causal pre-event X-confirmation bonus.
        promo_bonus=(
            18. if any(g in ("vvv","vvv2","karakuri","karakuri2") for g in announced)
            else 8. if announced else 0.
        ) if announcement.get("primary_x_roster_verified") else 0.
        idx=sigmoid_rank(idx+promo_bonus)
        stage1.append({"machine_label":name,"seat_count":len(nums),"numbers":sorted(nums),
                       "score_index":round2(idx),
                       "x_announced_rotation_group_ids":announced,
                       "x_roster_bonus":promo_bonus,
                       "machine_cluster_proxy_probability":round(proxy_by_label[name],5) if name in proxy_by_label else None,
                       "prior_report_count":len(hist_m.get(name,[])),
                       "latest_report":hist_m[name][-1] if hist_m.get(name) else None,
                       "days_since_report":diffdays(target,hist_m[name][-1]) if hist_m.get(name) else None,
                       "known_from_current_inventory":True,
                       "source":"Daily historical machine-cluster proxy + reported rainbow rotation; relative index, NOT a probability"})
    stage1.sort(key=lambda x:(-x["score_index"],x["machine_label"]))

    # Stage 2: only previously reported column GROUPS (no unseen future groups).
    colranks=predict_seen(hist_c,target,column_choice,"column")
    stage2=[]
    for row in colranks:
        info=registry[row["key"]]
        nums=info["numbers"]
        avg_strict=sum(strict_map.get(num,0.) for num in nums)/len(nums)
        idx=sigmoid_rank(16*row["score"]+20*avg_strict/max(.1,smax))
        stage2.append({**info, "score_index":round2(idx),
                       "prior_report_count":row["history_count"],
                       "latest_report":row["last_report_date"],
                       "days_since_report":row["gap_days"],
                       "confidence":"Previously reported number set; location orientation is unverified"})
    stage2.sort(key=lambda r:(-r["score_index"],r["id"]))
    # Stage 3: candidate physically adjacent windows, limited to confirmed silver corridors.
    machinescore={row["machine_label"]:row["score_index"] for row in stage1}
    seat_machine={int(s["number"]):canonical_machine(s.get("machine")) for s in floor.get("seats",[])}
    recent_score={int(s["number"]):float(s.get("diff") or 0) for s in floor.get("seats",[])}
    runs=[]
    for item in physical_runs():
        nums=item["numbers"]
        if not all(seat_machine.get(n) in bymachine for n in nums):
            continue
        at_fraction=sum(not NON_AT.search(str(seat_machine.get(n,""))) for n in nums)/len(nums)
        if at_fraction<1.:continue
        mscore=sum(machinescore.get(seat_machine.get(n),0.) for n in nums)/len(nums)
        strictly=sum(strict_map.get(n,0.) for n in nums)/max(.2,len(nums)*smax)
        yesterday=sum(max(-6000.,min(6000.,recent_score.get(n,0.))) for n in nums)/(len(nums)*6000)
        score=sigmoid_rank(.46*mscore+29*strictly+8*yesterday)
        runs.append({**item,"score_index":round2(score),
                     "machines":sorted(set(seat_machine.get(n) for n in nums)),
                     "strict_top20_overlap_count":sum(n in strict_map for n in nums),
                     "basis":"physical order verified; index not calibrated; publisher run labels available on two days only"})
    runs.sort(key=lambda x:(-x["score_index"],x["length"],x["numbers"]))

    # Final: integrated seat score, NOT a calibrated probability or validated expected value.
    sc_by_seat={}
    c_score={}
    for col in stage2:
        for n in col["numbers"]:
            c_score[n]=max(c_score.get(n,0.),col["score_index"])
    run_score={}
    for run in runs:
        for n in run["numbers"]:
            run_score[n]=max(run_score.get(n,0.),run["score_index"])
    for s in floor.get("seats",[]):
        n=int(s["number"])
        mach=canonical_machine(s.get("machine"))
        if mach not in bymachine or len(bymachine[mach])<2:continue
        mscore=machinescore.get(mach,0.)
        # Non-normalized missing strict-map scores must NOT be interpreted as zero probability.
        strictidx=100*strict_map[n]/smax if n in strict_map else None
        colidx=c_score.get(n)
        runidx=run_score.get(n)
        # Higher rank from the 20-pick strict model is the primary input.
        # Missing strict inputs are neutral, not negative, because only Top20 are published.
        score=(.55*(strictidx if strictidx is not None else 22.)+
               .27*mscore+
               .12*(colidx if colidx is not None else 0.)+
               .06*(runidx if runidx is not None else 0.))
        sc_by_seat[n]={"number":n,"machine":s.get("machine"),
                        "relative_score":round2(score),
                        "strict_A_probability":strict_map.get(n),
                        "machine_index":round2(mscore),
                        "column_index":round2(colidx) if colidx is not None else None,
                        "run_index":round2(runidx) if runidx is not None else None,
                        "prior_day_diff":int(s.get("diff") or 0),
                        "prior_day_games":int(s.get("games") or 0),
                        "note":"Research-only rank, not calibrated high-setting probability"}
    integrated=sorted(sc_by_seat.values(),key=lambda x:(-x["relative_score"],x["number"]))
    # The restricted rank can be compared independently of the store-wide rank.
    # Some singleton variety seats have no trainable machine model and are listed
    # as an unranked part of the announced POOL, not assigned invented scores.
    advertised_ids=set(int(n) for n in announcement["seat_group_ids"])
    x_machine_rank=[r for r in stage1 if r["x_announced_rotation_group_ids"]]
    x_seat_rank=[r for r in integrated if r["number"] in advertised_ids]
    x_unranked=sorted(advertised_ids-set(r["number"] for r in x_seat_rank))
    doc={
        "schema":1,"generated_at_jst":datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "target_date":target,"data_latest":last_data,
        "labels":{"machine":"publisher all-rainbow report; NOT confirmed setting 6",
                  "column":"secondary publication reported column, NOT confirmed setting 6",
                  "runs":"physically adjacent window; reported runs observed on ONLY TWO published dates",
                  "strict":"6000 G and +1500 coins observed, NOT setting 6"},
        "validation":{"machine":machine_val,"column":column_val,
                      "chosen_machine_model":machine_choice,"chosen_column_model":column_choice,
                      "selection_windows":{"machine":MACHINE_VALIDATE,"column":COLUMN_VALIDATE},
                      "selection_rule":"Prior-window top5 target recall. A more complex variant needs >=2 extra targets vs frequency; otherwise keep frequency."},
        "holdout":{"machine":machine_test,"column":column_test,
                   "windows":{"machine":MACHINE_TEST,"column":COLUMN_TEST},
                   "chosen_machine":machine_test[machine_choice],
                   "chosen_column":column_test[column_choice],
                   "notes":"Historical source report recall, not a prediction of actual settings. Cold-start source targets count as misses."},
        "machine_cluster_proxy_evaluation":{
            "available":bool(proxy_data),
            "proxy_label":"At least 2 seats and >=40% of machine seats reach 6000G and +1500 coins; not all-rainbow",
            "chosen":proxy_data["validation"]["chosen"] if proxy_data else None,
            "holdout_days":proxy_data["holdout"]["selected"]["days"] if proxy_data else None,
            "top1_pct":proxy_data["holdout"]["selected"]["ranking"]["1"]["precision_pct"] if proxy_data else None,
            "top3_pct":proxy_data["holdout"]["selected"]["ranking"]["3"]["precision_pct"] if proxy_data else None,
            "top5_pct":proxy_data["holdout"]["selected"]["ranking"]["5"]["precision_pct"] if proxy_data else None,
            "random_top5_pct":proxy_data["holdout"]["selected"]["ranking"]["5"]["random_pct"] if proxy_data else None,
            "note":"Independent output-proxy ranking test, not a validated test of the final blended rotation ranking"
        },
        "forecast":{
            "x_announcement":{
                "active":announcement["active"],
                "primary_x_roster_verified":announcement.get("primary_x_roster_verified",False),
                "roster_evidence_class":announcement.get("roster_evidence_class"),
                "campaign":announcement.get("campaign"),
                "campaign_from":announcement.get("campaign_from"),
                "campaign_through":announcement.get("campaign_through"),
                "groups":announcement["groups"],
                "photos":announcement["photos"],
                "note":announcement["note"],
                "ranking_bonus_policy":"UNVERIFIED source: no bonus. If exact pre-target original X roster is independently verified in the source registry, named group +18 and area +8 exploratory points become eligible (still uncalibrated).",
            },
            "machine_top20":stage1[:20],
            "x_rotation_pool_top20_machines":x_machine_rank[:20],
            "x_rotation_pool_top20_seats":x_seat_rank[:20],
            "x_rotation_pool_seats_total":len(advertised_ids),
            "x_rotation_pool_ranked_seats":len(x_seat_rank),
            "x_rotation_pool_unranked_seat_numbers":x_unranked,
            "column_top20":stage2[:20],
            "physical_run_top20":runs[:20],
            "machine_cluster_proxy_available":bool(proxy_by_label),
            "integrated_seat_top20":integrated[:20],
            "counts":{"known_reported_machine_labels":len(hist_m),
                      "current_multi_seat_AT_machines":len(stage1),
                      "known_column_groups":len(stage2),
                      "verified_run_windows":len(runs),
                      "integrated_seats":len(integrated)},
            "method":"Fixed causal mixture of source rotation, historical columns, verified adjacency and preexisting strict A top20. Scores are relative indices and have NO calibrated probability interpretation.",
        },
        "limitations":[
            "All source labels are post-event and not independently verified settings.",
            "November full-rainbow source history is only 28 days; many new target machines have no prior labeled example.",
            "Column reports cover only 13 dates; absence of report is unknown, not a negative example.",
            "Physical adjacency is only verified for 1F silver rows observed November 4; column numbers elsewhere are not assumed adjacent.",
            "The strict-A model published only Top20; missing strict-A probability is neutral and ranking cannot be treated as a full calibrated ensemble.",
            "The prospective 70/25/5 cluster/rotation/strict blend was designed after older reported holdouts and has NOT been independently evaluated.",
            "Machine and column model selection used very few validation dates. Holdout is exploratory, and independent December testing is required.",
            "X rotation pool is evidence of eligibility, not proof of per-day selection. Promo bonuses applied prospectively and have NOT been backtested.",
            "X-roster restricted ranking is a research subset, not an independently backtested day-specific winner prediction.",
            "Six-group X roster is currently secondary-compiled without the exact original X image timestamp. It is displayed as context only, with ZERO prediction score bonus until verified."
        ],
        "provenance":["public/reference/suika_rainbow_2026_11.json",
                      "public/machine_cluster_results.json",
                      "public/reference/x_rotation_announcements_2026.json",
                      "data/placement_evidence.json",
                      "data/floor_inventory.json","data/areas.json",
                      "public/strict_model_results.json"]
    }
    OUT.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ROTATION_ENSEMBLE",json.dumps({
        "machine_selected":machine_choice,
        "machine_holdout":{k:v for k,v in machine_test[machine_choice].items() if k!="daily"},
        "column_selected":column_choice,
        "column_holdout":{k:v for k,v in column_test[column_choice].items() if k!="daily"},
        "forecast_date":target,
        "machines":stage1[:5], "columns":stage2[:5],
        "runs":runs[:5], "integrated":integrated[:8]
    },ensure_ascii=False))
    return doc

if __name__=="__main__":
    main()
