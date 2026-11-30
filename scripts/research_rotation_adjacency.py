#!/usr/bin/env python3
"""Source-aware research on SSS reported rotation and physical neighboring seats.

This is DESCRIPTIVE research. Reports are not verified setting-6 labels, and
post-event answer checks must never be used as same-day forecast features.
Never treat consecutive seat numbers as physical neighbors unless the
user-observed floor-map corridor and order are explicitly recorded.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

from scripts import train_slot_models as base

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "rotation_adjacent_results.json"
STRICT_G, STRICT_DIFF = 6000, 1500
LOOSE_G, LOOSE_DIFF = 4000, 1500

def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))

def short(n, k=2):
    return round(float(n), k)

def fall(n, k):
    if n < k:
        return 0
    x=1
    for i in range(k):
        x*=n-i
    return x

def expected_all(n, k, width):
    return (n-width+1) * fall(k,width) / fall(n,width) if n>=width else 0.

def expected_atleast(n,k,width,minimum):
    if n<width:
        return 0.
    z=0.
    for hits in range(minimum, width+1):
        if hits>k or width-hits>n-k:
            continue
        z+=math.comb(k,hits)*math.comb(n-k,width-hits)
    return (n-width+1) * z / math.comb(n,width)

def event_type(d):
    day=int(d[-2:])
    if day%10==0:
        return "0の日"
    if day%10==6:
        return "6の日"
    if day%10==5:
        return "5の日"
    if day%10==9:
        return "9の日"
    return "その他"

def verified_corridors():
    entries=load("data/areas.json")
    groups=defaultdict(list)
    for x in entries:
        if x.get("confidence") != "user-on-site-row-order":
            continue
        if not x.get("corridor") or not isinstance(x.get("order"),int):
            continue
        k=(x.get("floor"),x.get("zone"),x.get("corridor"),x.get("side"))
        groups[k].append(x)
    result=[]
    for key,vals in sorted(groups.items()):
        ordered=sorted(vals,key=lambda x:x["order"])
        nums=[x["number"] for x in ordered]
        assert len(nums)==len(set(nums)), key
        # only claim adjacency within the same explicitly observed row
        result.append({"id":"|".join(str(k) for k in key),
                       "numbers":nums,
                       "from_date":max(v.get("from") or "9999-12-31" for v in vals),
                       "source":"on-site corridor order, not inferred from seat number"})
    return result

def machine_rotations(suika):
    reports=sorted(suika["reports"],key=lambda x:x["date"])
    dates=defaultdict(list)
    per_day={}
    for report in reports:
        d=report["date"]
        per_day[d]=sorted(set(report.get("machine_labels",[])))
        for m in per_day[d]:
            dates[m].append(d)
    last_date=max(per_day)
    counts=[]
    for name,d in sorted(dates.items(),key=lambda x:(-len(x[1]),x[0])):
        gaps=[(date.fromisoformat(b)-date.fromisoformat(a)).days
              for a,b in zip(d,d[1:])]
        counts.append({"machine_label":name,"dates":d,"count":len(d),
                       "gap_days":gaps,"last_reported":d[-1],
                       "days_since_last":(date.fromisoformat(last_date)-
                                          date.fromisoformat(d[-1])).days})
    repeat=[]
    consecutive=0
    for a,b in zip(reports,reports[1:]):
        if (date.fromisoformat(b["date"])-date.fromisoformat(a["date"])).days!=1:
            continue
        consecutive+=1
        shared=sorted(set(per_day[a["date"]])&set(per_day[b["date"]]))
        if shared:
            repeat.append({"previous":a["date"],"date":b["date"],"machines":shared})
    return {"days":len(reports),"from":reports[0]["date"],"to":last_date,
            "distinct_machine_labels":len(dates),
            "machine_histories":counts, "adjacent_comparable_dates":consecutive,
            "same_machine_next_day_cases":repeat,
            "caveat":"Reported all-rainbow machines, NOT confirmed setting 6. The candidate installation universe is not known on every date."}

def reported_arrangements(placements, valid_days):
    grouped=defaultdict(list)
    results=[]
    by_kind=Counter()
    dates=set()
    for x in placements["reported_arrangements"]:
        d=x["date"]
        kind=x["kind"]
        nums=sorted(set(int(n) for n in x.get("machine_numbers",[])))
        if not nums:
            continue
        by_kind[kind]+=1
        dates.add(d)
        gid=(kind,",".join(str(n) for n in nums))
        grouped[gid].append(d)
        day=valid_days.get(d,{})
        present=[day[n] for n in nums if n in day]
        strict=sum(r["games"]>=STRICT_G and r["diff"]>=STRICT_DIFF for r in present)
        results.append({"date":d,"kind":kind,"floor":x.get("floor"),"zone":x.get("zone"),
                        "label":x.get("label"),"numbers":nums,
                        "seat_count":len(nums),"observed_seats":len(present),
                        "strict_A_count":strict,
                        "strict_A_rate_pct":short(100*strict/len(present)) if present else None,
                        "average_diff":short(sum(r["diff"] for r in present)/len(present),1) if present else None,
                        "source_url":x.get("source_url"),
                        "source_type":x.get("provenance"),
                        "physical_order_verified":x.get("physical_seat_order_verified") is True})
    repeated=[{"kind":k[0],"numbers":[int(x) for x in k[1].split(",")],
               "dates":sorted(set(v)), "count":len(set(v)),
               "elapsed_days":[(date.fromisoformat(b)-date.fromisoformat(a)).days
                               for a,b in zip(sorted(set(v)),sorted(set(v))[1:])]}
              for k,v in grouped.items() if len(set(v))>=2]
    repeated.sort(key=lambda x:(-x["count"],x["numbers"]))
    return {"reports":len(results),"report_dates":len(dates),
            "kind_counts":dict(by_kind),"same_group_reappearances":repeated,
            "date_by_date":results,
            "caveat":"These are third-party selected result reports, not a randomly sampled list or independent proof of a setting distribution. Exact physical seat order is not validated."}

def suika_seat_runs(suika,valid_days):
    events=[]
    lengths={"two_run":2,"three_run":3,"five_run":5}
    for day in suika.get("individually_reported",[]):
        date_s=day["date"]
        source_day=valid_days.get(date_s,{})
        for cat in day.get("categories",[]):
            kind=cat.get("kind")
            if kind not in lengths:
                continue
            width=lengths[kind]
            nums=cat["numbers"]
            assert len(nums)%width==0, (date_s,kind,len(nums),width)
            for i in range(0,len(nums),width):
                group=[int(n) for n in nums[i:i+width]]
                assert all(b==a+1 for a,b in zip(group,group[1:])), (date_s,group)
                samples=[source_day[n] for n in group if n in source_day]
                events.append({"date":date_s,"kind":kind,"numbers":group,
                               "source_url":day.get("source_url"),
                               "source_type":"publisher-numbered-post-event-answer-check",
                               "observed_seats":len(samples),
                               "strict_A_count":sum(r["games"]>=STRICT_G and r["diff"]>=STRICT_DIFF for r in samples),
                               "average_diff":short(sum(r["diff"] for r in samples)/len(samples),1) if samples else None})
    return {"source_classification":"publisher post-event reported sets; not independently confirmed settings",
            "groups":events,"counts":dict(Counter(v["kind"] for v in events))}

def physical_neighbor_test(corridors, daily, threshold):
    g,diff=threshold
    totals={r:{"windows":0,"actual_all":0,"expected_all":0.,
               "actual_majority":0,"expected_majority":0.} for r in (2,3,5)}
    event_summary=defaultdict(lambda:{"corridor_days":0,"all2":0,"expected2":0.})
    observed=0
    dates=set()
    for day,rows in daily.items():
        for corridor in corridors:
            if day < corridor["from_date"]:
                continue
            nums=corridor["numbers"]
            # If any observed row seat is missing, discard rather than infer a neighbor.
            if not all(n in rows for n in nums):
                continue
            labels=[int(rows[n]["games"]>=g and rows[n]["diff"]>=diff) for n in nums]
            k=sum(labels);n=len(labels)
            observed+=1;dates.add(day)
            ev=event_summary[event_type(day)]
            ev["corridor_days"]+=1
            for r in totals:
                windows=n-r+1
                if windows<=0:
                    continue
                full=sum(sum(labels[i:i+r])==r for i in range(windows))
                majority=sum(sum(labels[i:i+r]) >= (r//2+1) for i in range(windows))
                expect_full=expected_all(n,k,r)
                expect_majority=expected_atleast(n,k,r,(r//2+1))
                z=totals[r]
                z["windows"]+=windows
                z["actual_all"]+=full
                z["expected_all"]+=expect_full
                z["actual_majority"]+=majority
                z["expected_majority"]+=expect_majority
                if r==2:
                    ev["all2"]+=full
                    ev["expected2"]+=expect_full
    matrix={}
    for width,v in totals.items():
        z={key:short(val,3) if isinstance(val,float) else val for key,val in v.items()}
        z["all_vs_shuffled_ratio"]=short(v["actual_all"]/v["expected_all"],3) if v["expected_all"]>0 else None
        z["majority_vs_shuffled_ratio"]=short(v["actual_majority"]/v["expected_majority"],3) if v["expected_majority"]>0 else None
        matrix[str(width)]=z
    by_event={key:{"corridor_days":v["corridor_days"],
                   "actual_2run":v["all2"],"expected_2run":short(v["expected2"],3)}
              for key,v in sorted(event_summary.items())}
    return {"threshold":{"min_games":g,"min_diff":diff},"observed_corridor_days":observed,
            "observed_dates":len(dates),"tested_corridors":len(corridors),
            "windows":matrix,"by_event_type":by_event,
            "null_model":"Shuffle labels WITHIN each verified corridor/day, preserving its number of hits. Analytic expected overlapping windows; NO significance claim.",
            "caveat":"Only physically ordered 1F silver on-site rows are eligible; incomplete physical layout cannot be used to generalize to 451 seats. A is output proxy, not setting 6."}

def main():
    suika=load("public/reference/suika_rainbow_2026_11.json")
    placements=load("data/placement_evidence.json")
    roundtable=load("data/roundtable_targets.json")
    source=base.complete_daily_records()
    invalid=[d for d,rows in source.items() if sum(abs(r["diff"])>0 for r in rows.values())<max(25,int(.05*len(rows)))]
    valid={d:rows for d,rows in source.items() if d not in invalid}
    corridors=verified_corridors()
    report={
       "schema":1,
       "generated_at_jst":datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
       "source_days":len(source),"accepted_days":len(valid),
       "excluded_source_days":invalid,"last_source_date":max(valid),
       "strict_A":{"min_games":STRICT_G,"min_diff":STRICT_DIFF,
                   "definition":"Same-day output proxy; no setting 6 certification"},
       "reported_machine_rotation":machine_rotations(suika),
       "reported_columns":reported_arrangements(placements,valid),
       "publisher_numbered_runs":suika_seat_runs(suika,valid),
       "physically_verified_corridors":corridors,
       "physical_neighbor_strict":physical_neighbor_test(corridors,valid,(STRICT_G,STRICT_DIFF)),
       "physical_neighbor_loose":physical_neighbor_test(corridors,valid,(LOOSE_G,LOOSE_DIFF)),
       "roundtable_reference":{"source":roundtable.get("sources"),
                               "daily_report_days":len(roundtable.get("days",[])),
                               "metrics":roundtable.get("metrics"),
                               "interpretation":"Independent four small-group number selection; do not combine with same-day all-rainbow labels as confirmed settings"},
       "provenance":{
        "suika":"public/reference/suika_rainbow_2026_11.json",
        "arrangements":"data/placement_evidence.json",
        "row_geometry":"data/areas.json",
        "seat_daily":"data/records.json",
        "sources":["https://www.sotwe.com/suicaa_melonn31",
                   "https://note.com/akb_sss_shisa/n/n41e9c59526b7",
                   "https://www.triplex777.com/detail/index.php?id=1223"],
       },
       "limitations":[
           "Same-day post-event reports are NOT prospective predictions and may suffer result selection bias.",
           "No global physical adjacency is inferred from consecutive machine numbers.",
           "Observed strong A or 'rainbow' mention is not proof of high or maximum setting.",
           "Need independently documented target-free candidate universe and pre-event hints for true rotation prediction backtests.",
       ]
    }
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ROTATION_RESEARCH",json.dumps({
      "days":report["accepted_days"],
      "suika_days":report["reported_machine_rotation"]["days"],
      "published_groups":report["reported_columns"]["reports"],
      "verified_corridors":len(corridors),
      "publisher_numbered":report["publisher_numbered_runs"]["counts"],
      "repeat_groups":len(report["reported_columns"]["same_group_reappearances"]),
      "strict_two_run":report["physical_neighbor_strict"]["windows"]["2"],
      "loose_two_run":report["physical_neighbor_loose"]["windows"]["2"],
    },ensure_ascii=False))

if __name__=="__main__":
    main()
