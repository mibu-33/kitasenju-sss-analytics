#!/usr/bin/env python3
"""Forecast multi-seat high-output machine clusters from all daily SSS seat records.

Unlike sparse Suika post-event full-rainbow reports, this proxy uses 144 days
of independent, observed daily seat outcomes. The target is NOT setting 6:
a machine cluster counts when >=2 seats and >=40% of installed seats satisfy
6000 G and +1500 coins on the same day.

July-Aug fitting -> September validation selects model -> October-November 25
locked test. Same-day data are NEVER features, source machine names from the
previous day only. Live model may refit on all available previous dates.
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

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"public"/"machine_cluster_results.json"
TRAIN_END="2026-08-31"
VALIDATION_FROM,VALIDATION_TO="2026-09-01","2026-09-30"
HOLDOUT_FROM,HOLDOUT_TO="2026-10-01","2026-11-25"
MIN_G,MIN_DIFF=6000,1500
NON_AT=re.compile(
    r"ジャグラー|タコスロ|ディスクアップ|ハナビ|サンダー|アレックス|"
    r"不二子BT|クレアの秘宝伝|ケロット|うみねこ|A.?SLOT|"
    r"BONUS TRIGGER|SHAKE|ドッチ|バーサス|HI.?EVOLUTION ZERO TYPE.?ART",re.I)
MODEL_NAMES=("frequency","recent14","l2_c02","l2_c10","hgb_depth2","hgb_depth3")
KS=(1,3,5,10)

def day_group(rows):
    by=defaultdict(list)
    for row in rows.values():
        name=str(row.get("machine") or "").strip()
        if not name or NON_AT.search(name):
            continue
        by[name].append(row)
    out={}
    for name,group in by.items():
        if len(group)<2:
            continue
        games=[float(z["games"]) for z in group]
        diffs=[float(z["diff"]) for z in group]
        pos=sum(a>=MIN_G and b>=MIN_DIFF for a,b in zip(games,diffs))
        n=len(group)
        out[name]={"n":n,"hits":pos,"cluster":int(pos>=2 and pos/n>=.4),
                   "hit_rate":pos/n, "avg_games":sum(games)/n,
                   "avg_diff":sum(diffs)/n,
                   "min_games":min(games),
                   "bad":sum(x<=-2000 for x in diffs)/n}
    return out

def features(day,history,previous):
    recent=history[-7:]
    medium=history[-21:]
    def safe(xs):
        return sum(xs)/len(xs) if xs else 0.
    baseline=(sum(z["cluster"] for z in history)+1)/(len(history)+10)
    last=history[-1]
    last_gap=next((int((date.fromisoformat(day)-date.fromisoformat(z["date"])).days)
                   for z in reversed(history) if z["cluster"]),35)
    weekday=date.fromisoformat(day).weekday()
    weekday_hist=[z for z in history if date.fromisoformat(z["date"]).weekday()==weekday]
    same_mod=[z for z in history if int(z["date"][-2:])%10==int(day[-2:])%10]
    return [
        baseline,
        (sum(z["cluster"] for z in recent)+2*baseline)/(len(recent)+2),
        (sum(z["cluster"] for z in medium)+6*baseline)/(len(medium)+6),
        (sum(z["cluster"] for z in weekday_hist)+3*baseline)/(len(weekday_hist)+3),
        (sum(z["cluster"] for z in same_mod)+3*baseline)/(len(same_mod)+3),
        float(last["cluster"]),
        last["hit_rate"],
        safe([z["hit_rate"] for z in recent]),
        safe([z["avg_diff"] for z in recent])/5000,
        last["avg_diff"]/5000,
        min(1.,last["avg_games"]/8000),
        min(1.,safe([z["avg_games"] for z in recent])/8000),
        safe([z["bad"] for z in recent]),
        min(1.,last_gap/35),
        min(1.,len(history)/60),
        min(1.,previous["n"]/25),
        float(weekday>=5),
        float(int(day[-2:])%10==5),
        float(int(day[-2:])%10==9),
        float(int(day[-2:])%10==0),
        float(int(day[-2:])%10==6),
    ]

def prepared_records():
    raw=old.complete_daily_records()
    excluded=[d for d,rows in raw.items() if sum(abs(x["diff"])>0 for x in rows.values())<max(25,int(.05*len(rows)))]
    source={d:rows for d,rows in raw.items() if d not in excluded}
    histories=defaultdict(list)
    prior=None
    groups={}
    forecast=None
    for day,entries in source.items():
        current=day_group(entries)
        candidates=[]
        if prior:
            for name,last in sorted(prior.items()):
                if name not in current or len(histories[name])<2:
                    continue
                fx=features(day,histories[name],last)
                candidates.append({"date":day,"machine":name,"x":fx,
                                   "y":current[name]["cluster"],
                                   "size":last["n"],
                                   "outcome":current[name]})
        groups[day]=candidates
        for name,stats in current.items():
            histories[name].append({"date":day,**stats})
        prior=current
    last=max(source)
    tomorrow=max(date.fromisoformat(last)+timedelta(days=1),
                 datetime.now(timezone(timedelta(hours=9))).date()+timedelta(days=1)).isoformat()
    forecast=[]
    for name,last_stats in sorted(prior.items()):
        if len(histories[name])>=2:
            forecast.append({"date":tomorrow,"machine":name,"x":features(tomorrow,histories[name],last_stats),
                             "size":last_stats["n"]})
    return source,groups,forecast,excluded

def flat(grouped,lo,hi):
    return [r for day,rows in grouped.items() if lo<=day<=hi for r in rows]

def predict(model_name,train,rows):
    if not rows:
        raise ValueError("Empty evaluation rows")
    X=np.asarray([r["x"] for r in rows])
    if model_name=="frequency":
        return np.clip(X[:,0],1e-5,1-1e-5)
    if model_name=="recent14":
        return np.clip(X[:,1],1e-5,1-1e-5)
    train_x=np.asarray([r["x"] for r in train])
    y=np.asarray([r["y"] for r in train])
    if len(set(y))<2:
        raise ValueError("Only one train class")
    if model_name=="l2_c02":
        pipe=make_pipeline(StandardScaler(),LogisticRegression(C=.2,max_iter=350))
    elif model_name=="l2_c10":
        pipe=make_pipeline(StandardScaler(),LogisticRegression(C=1.0,max_iter=350))
    else:
        depth=2 if model_name=="hgb_depth2" else 3
        pipe=HistGradientBoostingClassifier(learning_rate=.05,max_iter=80,
                     max_depth=depth,max_leaf_nodes=8,min_samples_leaf=20,
                     l2_regularization=5.,random_state=42,early_stopping=False)
    pipe.fit(train_x,y)
    return np.clip(pipe.predict_proba(X)[:,1],1e-5,1-1e-5)

def summarize(rows,p,with_detail=False):
    if len(rows)!=len(p):
        raise ValueError("Rows/probability count mismatch")
    buckets=defaultdict(list)
    for r,score in zip(rows,p):
        buckets[r["date"]].append((float(score),r))
    labels=np.asarray([r["y"] for r in rows],dtype=float)
    scores=np.clip(np.asarray(p,dtype=float),1e-5,1-1e-5)
    loss=float(np.mean(-labels*np.log(scores)-(1-labels)*np.log(1-scores)))
    brier=float(np.mean((labels-scores)**2))
    byk={k:{"hits":0,"picks":0,"expected":0.} for k in KS}
    daily=[]
    for day,group in sorted(buckets.items()):
        group.sort(key=lambda t:(-t[0],t[1]["machine"]))
        true_rate=sum(r["y"] for _,r in group)/len(group)
        obs={"date":day,"positive_machine_groups":sum(r["y"] for _,r in group),
             "eligible_machine_groups":len(group)}
        for k in KS:
            chosen=group[:k]
            z=byk[k]; z["hits"]+=sum(r["y"] for _,r in chosen)
            z["picks"]+=len(chosen);z["expected"]+=len(chosen)*true_rate
            if with_detail and k in (1,3,5):
                obs["top%d"%k]=[{"machine":r["machine"],"probability":round(score,4),
                                "target":r["y"]} for score,r in chosen]
        if with_detail:daily.append(obs)
    out={"days":len(buckets),"predictions":len(rows),
         "positive_rate_pct":round(100*float(np.mean(labels)),2),
         "log_loss":round(loss,5),"brier":round(brier,5),
         "ranking":{str(k):{"hits":v["hits"],"picks":v["picks"],
                        "precision_pct":round(100*v["hits"]/v["picks"],2),
                        "random_pct":round(100*v["expected"]/v["picks"],2),
                        "lift":round(v["hits"]/v["expected"],3) if v["expected"] else None}
                    for k,v in byk.items()}}
    out["objective"]=round(sum(w*out["ranking"][str(k)]["precision_pct"]
                           for k,w in ((1,.2),(3,.3),(5,.5))),3)
    if with_detail:out["daily"]=daily
    return out

def main():
    source,grouped,live,excluded=prepared_records()
    early=flat(grouped,"2026-07-08",TRAIN_END)
    validation=flat(grouped,VALIDATION_FROM,VALIDATION_TO)
    holdout=flat(grouped,HOLDOUT_FROM,HOLDOUT_TO)
    if len(early)<500 or len(validation)<300 or len(holdout)<500:
        raise ValueError("Not enough chronological machine groups")
    valid_scores={}
    for name in MODEL_NAMES:
        preds=predict(name,early,validation)
        valid_scores[name]=summarize(validation,preds)
    selected=max(MODEL_NAMES,key=lambda name:(valid_scores[name]["objective"],
                                              -valid_scores[name]["log_loss"],-MODEL_NAMES.index(name)))
    if selected not in ("frequency","recent14") and valid_scores[selected]["objective"] < valid_scores["frequency"]["objective"]+1.5:
        selected="frequency"
    train_all=early+validation
    tests={}
    for name in MODEL_NAMES:
        pp=predict(name,train_all,holdout)
        tests[name]=summarize(holdout,pp,with_detail=name==selected)
    current_rows=[r for day,rs in grouped.items() for r in rs if day<=max(source)]
    pp=predict(selected,current_rows,live)
    forecast=sorted(
        ({"machine":r["machine"],"seat_count":r["size"],
          "cluster_proxy_probability":round(float(pr),5),
          "index":round(100*float(pr),2)}
         for r,pr in zip(live,pp)),key=lambda x:(-x["cluster_proxy_probability"],x["machine"]))
    out={
      "schema":1,"generated_at_jst":datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
      "definition":{"min_games":MIN_G,"min_diff":MIN_DIFF,
                    "cluster_rule":"At least 2 seats AND at least 40% of installed seats have >=6000G and +1500 diff that day",
                    "truth":"same-day observed machine-group output proxy, NOT confirmed all-rainbow or setting 6"},
      "source":{"total_days":len(source),"source_last":max(source),
                "excluded_days":excluded,"candidate_machine":"previous-day known machine with >=2 seats; missing target-day installation excluded"},
      "split":{"train_through":TRAIN_END,"validation":[VALIDATION_FROM,VALIDATION_TO],
               "holdout":[HOLDOUT_FROM,HOLDOUT_TO],"locked":True,
               "model_selection":"September objective 0.2 Top1 + 0.3 Top3 + 0.5 Top5, >=1.5pp guard for added complexity"},
      "validation":{"chosen":selected,"metrics":valid_scores},
      "holdout":{"selected":tests[selected],"models":tests},
      "forecast":{"date":live[0]["date"],"latest_source":max(source),
                  "refit_through":max(source),"top20":forecast[:20],
                  "ranked_all":forecast,
                  "all_machine_count":len(forecast)},
      "warnings":["This predicts high-output machine CLUSTERS; cannot certify full-6 or all-rainbow.",
                  "Past performance on source reports must be evaluated separately.",
                  "Model selection uses only September; holdout not optimized on Oct-Nov.",
                  "Live coefficients may refit through the newest day after frozen holdout reporting."]
    }
    OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("MACHINE_CLUSTER_RESULT",json.dumps({
        "selected":selected,
        "validation":valid_scores[selected]["ranking"],
        "holdout":{k:v for k,v in tests[selected].items() if k!="daily"},
        "forecast":forecast[:8],"date":live[0]["date"]},ensure_ascii=False))

if __name__=="__main__":
    main()
