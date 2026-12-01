#!/usr/bin/env python3
"""X rotation-program grouping and retrospective safety tests."""
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import research_x_rotation_program as x

def mk(n,hit,machine):
    return {1000+i:{"number":1000+i,"machine":machine,
                     "games":7000 if i<hit else 500,
                     "diff":2000 if i<hit else -200} for i in range(n)}
a=x.group_metrics(mk(5,2,"Lからくりサーカス"),{})
assert a["karakuri"]["strict"]==2
assert a["karakuri"]["strict_share"]==.4
assert a["karakuri2"]["valid"] is False

obs=[
    {"date":"2026-11-01","metrics":{"valid":True,"strict":1,"seats":5,"strict_share":.2}},
    {"date":"2026-11-03","metrics":{"valid":True,"strict":2,"seats":5,"strict_share":.4}}
]
s=x.history_score(obs,"2026-11-02","frequency")
assert abs(s-1.7/23)<1e-7, s
assert x.history_score(obs,"2026-11-04","frequency")>s
assert x.history_score([],"2026-11-03","recent")==0.

d=json.loads((ROOT/"public"/"x_rotation_program_results.json").read_text(encoding="utf-8"))
assert d["schema"]==1
assert d["target_date"]>d["last_daily_source_date"]
assert d["forecast"]["program_calendar_reported_before_target"] is True
assert d["forecast"]["source_is_available_before_target"] is False
assert d["forecast"]["roster_integrity"]=="secondary_repost_unverified_original_x_timestamp"
assert d["campaign_calendar"][-1]["end"]=="2026-12-06"
assert len(d["campaign_calendar"])==5
assert len(d["historical_days"])>=25
assert "週刊りみっとくん" in d["program_summary"]
assert "七珍万宝7Days" in d["program_summary"]
assert len(d["forecast"]["groups"])==6
for model in d["past_only_diagnostics"].values():
    assert model["evaluated_days"]<=model["days"]
    assert len(model["daily"])==model["days"]
    assert 0<=model["top1_successes"]<=model["evaluated_days"]
for day in d["historical_days"]:
    assert day["ranking_is_live_validated"] is False
    assert day["proxy_highest_strict_share"]>=0
    assert set(day["groups"])==set(x.GROUPS)
    assert day["evidence_temporal_status"]=="not_verified"
print("PASS source-aware campaign timeline, proxy labels, causal rank and historical evidence restrictions")
