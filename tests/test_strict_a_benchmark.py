#!/usr/bin/env python3
"""Regression tests for locked, pre-October strict-A model research."""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.strict_a_benchmark import LABELS, PRIMARY, CANDIDATES

doc=json.loads((ROOT/"public"/"strict_model_results.json").read_text(encoding="utf-8"))
assert doc["split"]["early_train_end"]=="2026-08-31"
assert doc["split"]["validation"]=="2026-09-01..2026-09-30"
assert doc["split"]["holdout"]=="2026-10-01..2026-11-25"
assert doc["split"]["locked"] is True
assert doc["primary"]=="%dG_+%d"%PRIMARY
assert len(doc["labels"])==len(LABELS)
for (g,d),item in zip(LABELS,doc["labels"].values()):
    assert item["label"]["min_games"]==g
    assert item["label"]["min_diff"]==d
    assert item["sampling"]["development_train_dates"]>=35
    assert item["sampling"]["validation_dates"]>=25
    assert item["sampling"]["holdout_dates"]>=30
    assert item["selection"]["chosen"] in CANDIDATES
    assert set(item["selection"]["validation"])==set(CANDIDATES)
    assert set(item["holdout"]["models"])==set(CANDIDATES)
    assert item["holdout"]["selected_metrics"]==item["holdout"]["models"][item["selection"]["chosen"]]
    assert item["forecast"]["history_latest"]<=item["forecast"]["date"]
    assert len(item["forecast"]["top20"])==20
    scores=[r["strict_A_probability"] for r in item["forecast"]["top20"]]
    assert scores==sorted(scores,reverse=True)
    assert len({r["number"] for r in item["forecast"]["top20"]})==20
    for key in CANDIDATES:
        m=item["holdout"]["models"][key]
        assert m["days"]>=30
        assert m["seat_predictions"]>5000
        assert 0<=m["base_rate_pct"]<=100
        assert 0<=m["top5"]["precision_pct"]<=100
        assert m["top5"]["picks"]==5*m["days"]
# Tight labels cannot have more positive observations than the legacy label.
base=doc["labels"]["2000G_+1000"]
strict=doc["labels"][doc["primary"]]
assert strict["sampling"]["holdout_positive_rate_pct"]<=base["sampling"]["holdout_positive_rate_pct"]
assert strict["sampling"]["development_positive_rate_pct"]<=base["sampling"]["development_positive_rate_pct"]
assert "not a direct high-setting label" in doc["method"]["warning"]
print("PASS strict-A holdout lock, non-leakage date contract, label monotonicity, candidate coverage")
