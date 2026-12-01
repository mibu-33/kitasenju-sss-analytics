#!/usr/bin/env python3
"""Chronological no-lookahead checks for machine/column/neighbor ensemble."""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import predict_rotation_ensemble as m

# Synthetic chronology: initial unseen target must count as a miss.
obs={"2026-11-01":["A"],"2026-11-02":["B"],
     "2026-11-03":["A"],"2026-11-04":["B"]}
v=m.eval_walkforward(obs,"2026-11-02","2026-11-04",("frequency",),"machine")["frequency"]
assert v["test_dates"]==3
assert v["unseen_targets"]==1
assert v["seen_targets"]==2
assert v["daily"][0]["unseen_labels"]==1
assert "B" not in v["daily"][0]["top3"], "No future target can appear in candidate set"
assert "B" in v["daily"][1]["top3"], "After known date it may become eligible"
assert m.canonical_machine("からくりサーカス2")=="からくり2"
assert m.canonical_machine("Lからくりサーカス")=="からくり"
assert m.canonical_machine("マイジャグラーVI")=="マイVI"
# A compiled November archive cannot retroactively change a November backtest.
mock={"からくり":[678,679,680,681,682],
      "からくり2":[694,695,696,697,698],
      "革命機ヴァルヴレイヴ":[66],
      "革命機ヴァルヴレイヴ2":[614]}
assert m.x_announced_rotation("2026-11-15",mock)["active"] is False
announced=m.x_announced_rotation("2026-12-01",mock)
assert announced["active"] is True
assert len(announced["groups"])==6
assert m.x_announced_rotation("2026-12-07",mock)["active"] is False
# We cannot declare physical adjacency from the source's number arithmetic alone.
windows=m.physical_runs()
assert windows
assert all(x["geometry_verified_from"]=="2026-11-04" for x in windows)
assert all(x["length"]==len(x["numbers"]) for x in windows)

report=json.loads((ROOT/"public"/"rotation_model_results.json").read_text(encoding="utf-8"))
assert report["schema"]==1
assert report["target_date"]>report["data_latest"]
assert report["validation"]["chosen_machine_model"] in m.MACHINE_VARIANTS
assert report["validation"]["chosen_column_model"] in m.COLUMN_VARIANTS
assert report["holdout"]["windows"]["machine"]==list(m.MACHINE_TEST)
assert report["holdout"]["windows"]["column"]==list(m.COLUMN_TEST)
assert report["holdout"]["chosen_machine"]==report["holdout"]["machine"][report["validation"]["chosen_machine_model"]]
assert report["holdout"]["chosen_column"]==report["holdout"]["column"][report["validation"]["chosen_column_model"]]
for k in ("machine","column"):
    test=report["holdout"]["chosen_"+k]
    assert test["reported_targets"]==test["unseen_targets"]+test["seen_targets"]
    assert 0<=test["candidate_coverage_pct"]<=100
    assert test["test_dates"]>0
assert report["forecast"]["x_announcement"]["active"] is True
assert len(report["forecast"]["x_announcement"]["groups"])==6
assert report["forecast"]["x_rotation_pool_seats_total"] >= 100
assert report["forecast"]["x_rotation_pool_ranked_seats"] <= report["forecast"]["x_rotation_pool_seats_total"]
advertised=set(n for group in report["forecast"]["x_announcement"]["groups"] for n in group["numbers"])
assert report["forecast"]["x_rotation_pool_seats_total"]==len(advertised)
assert all(row["number"] in advertised for row in report["forecast"]["x_rotation_pool_top20_seats"])
assert all(row["x_announced_rotation_group_ids"] for row in report["forecast"]["x_rotation_pool_top20_machines"])

assert report["forecast"]["x_announcement"]["primary_x_roster_verified"] is False
assert all(x["x_roster_bonus"]==0 for x in report["forecast"]["machine_top20"]), "Unverified X roster must never boost prediction rankings"
assert report["forecast"]["machine_top20"]
assert report["forecast"]["column_top20"]
assert report["forecast"]["physical_run_top20"]
assert report["forecast"]["integrated_seat_top20"]
numbers=[x["number"] for x in report["forecast"]["integrated_seat_top20"]]
assert len(set(numbers))==len(numbers)
assert all(x["strict_A_probability"] is None or 0<=x["strict_A_probability"]<=1
           for x in report["forecast"]["integrated_seat_top20"])
assert all(x["score_index"]>=0 for x in report["forecast"]["machine_top20"])
print("PASS causal source-report benchmark, distinct machine aliases, physical adjacency and ranking contract")
