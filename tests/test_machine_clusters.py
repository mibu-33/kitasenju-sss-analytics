#!/usr/bin/env python3
"""Fixed split and proxy semantics for machine cluster research."""
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import predict_machine_clusters as m

assert m.TRAIN_END=="2026-08-31"
assert m.VALIDATION_FROM=="2026-09-01"
assert m.HOLDOUT_FROM=="2026-10-01"
assert m.HOLDOUT_TO=="2026-11-25"
def group(n,hits):
    return {str(i):{"machine":"Mock","games":7000 if i<hits else 1000,
                    "diff":2500 if i<hits else -100} for i in range(n)}
assert not m.day_group(group(5,1))["Mock"]["cluster"]
assert m.day_group(group(5,2))["Mock"]["cluster"]
assert not m.day_group(group(10,3))["Mock"]["cluster"]
assert m.day_group(group(10,4))["Mock"]["cluster"]
d=json.loads((ROOT/"public"/"machine_cluster_results.json").read_text(encoding="utf-8"))
assert d["split"]["locked"] is True
assert d["validation"]["chosen"] in m.MODEL_NAMES
assert d["holdout"]["selected"]==d["holdout"]["models"][d["validation"]["chosen"]]
assert d["forecast"]["date"]>d["forecast"]["latest_source"]
assert d["definition"]["min_games"]==6000
assert d["definition"]["min_diff"]==1500
assert d["source"]["total_days"]>=140
assert d["holdout"]["selected"]["days"]>=50
assert len(d["forecast"]["top20"])==20
assert d["forecast"]["top20"]==sorted(d["forecast"]["top20"],key=lambda x:(-x["cluster_proxy_probability"],x["machine"]))
print("PASS machine-cluster proxy thresholds, chronological contract and 20-seat forecast")
