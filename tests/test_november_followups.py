#!/usr/bin/env python3
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import verify_november_followups as v
from scripts.audit_x_evidence import tweet_time

d=json.loads((ROOT/"public/november_followup_results.json").read_text(encoding="utf8"))
assert d["schema"]==1
assert len(d["checks"])==4
assert d["checks"][0]["id"]=="nov1-karakuri-name-discrepancy"
assert d["checks"][0]["machine_name_fix_supported"]
assert d["checks"][0]["observed"]["observed_number_count"]==7
assert d["checks"][0]["full_rainbow_claim_verified_as_setting"] is False
assert d["summary"]["manager_author_status_mirrors_with_precise_pregame_time"]==14
assert len(d["manager_posts"])==14
assert all(x["before_target_day"] and x["timestamp_exact_id_consistent"] for x in d["manager_posts"])
assert all(not x["original_media_verified"] and not x["hint_machine_verified"] for x in d["manager_posts"])
v24=d["checks"][1]
assert v24["date"]=="2026-11-24"
assert len(v24["reported_groups"])==3
assert sum(len(g["seat_numbers"]) for g in v24["reported_groups"])==33
assert all(not g["actual_setting_confirmed"] for g in v24["reported_groups"])
assert not v24["eligible_for_verified_setting_training"]
assert v24["complete_daily_raw_seats"]>=400
v30=d["checks"][2]
assert v30["kind"]=="partial_daily_outcome"
assert v30["reported_floor"]=="2F"
assert v30["reported_floor_seats"]==185
assert v30["complete_full_venue_day"] is False
assert d["summary"]["nov30_aggregate_conflicts"]==1
v30full=d["checks"][3]
assert v30full["kind"]=="reported_after_event_category_groups_no_complete_raw"
assert v30full["status"]=="third_party_outcome_uncorroborated_aggregate_conflict"
assert v30full["reported_full_rainbow_numbers"]==[136,137,138,139,140]
assert v30full["reported_full_rainbow_machine"]=="スーパーブラックジャック"
assert v30full["aggregate_difference_coins"]==334686
assert v30full["full_venue_raw_data_available"] is False
assert any(x["actual_numeric_count"]==13 for x in v30full["count_errors"])
assert all(not g["setting_verified"] for g in v30full["reported_groups"])
assert d["manager_posts"][-1]["target_date"]=="2026-11-30"
assert d["manager_posts"][-1]["decoded_published_at_jst"].startswith("2026-11-29T20:00:38")
assert d["summary"]["new_setting_labels_confirmed"]==0
assert d["rules"]["never_backfill_manager_machine_clues_from_result"] is True
print("PASS verified 14 pregame X author posts, Nov24 33 referenced payouts and Nov30 2F-only caution")
