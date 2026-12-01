#!/usr/bin/env python3
"""Fail if X promotion/after-event evidence is accidentally over-trusted."""
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import audit_x_evidence as a

t=a.tweet_time("https://x.com/next_ainavi/status/2127003646244315291")
assert t is not None
assert t.strftime("%Y-%m-%d %H:%M")=="2026-11-29 20:36"
tm=a.stamp_delta_hours("https://x.com/next_ainavi/status/2127003646244315291",
                       "2026-12-01T09:38:40+09:00")
assert tm>36,tm
assert 0<=a.stamp_delta_hours("https://x.com/slot_channel_/status/2127021583814553676",
                              "2026-11-29T21:49:33+09:00")<.2
assert a.tweet_time("https://www.sotwe.com/suicaa_melonn31") is None

report=json.loads((ROOT/"public"/"x_evidence_audit.json").read_text(encoding="utf8"))
assert report["schema"]==1
assert report["approved_store"]["archive_id"]==1223
assert report["rejected_store"]["archive_id"]==1102
assert report["top10_outcome"]["reliability"]=="quarantine"
assert report["top10_outcome"]["rotation_winner_label_usable"] is False
assert report["top10_outcome"]["setting_label_usable"] is False
assert report["top10_outcome"]["hours_between_claim_and_x_id"]>36
assert report["top10_outcome"]["observed_rows"]==10
assert len(report["programs"])==5
assert all(not x["trusted_pre_target_features_allowed"] for x in report["programs"])
assert report["reported_all_rainbow_days"]["date_count"]>=28
assert report["reported_all_rainbow_days"]["settings_verified_days"]==0
assert all(not x["settings_verified"] for x in report["photos"])
assert all(not x["forecast_input_allowed"] for x in report["photos"] if x["claim_type"]=="post_event_recap")
assert report["reported_columns"]["setting_verified_group_count"]==0
case=report["rainbow_case_study"]
assert case["count"]==4
assert case["internal_day_available"] is True
assert case["internal_machine_matches"]==4
assert case["internal_diff_matches"]==4
assert case["observed_strict_A_count"]==2
assert case["observed_negative_diff_count"]==1
assert case["setting_6_verified"] is False
assert case["rotation_winner_verified"] is False

print("PASS post ID time mismatch quarantined, wrong-store rejected, X reports excluded from true setting labels")
