#!/usr/bin/env python3
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import verify_november_followups as v
from scripts.audit_x_evidence import tweet_time

d=json.loads((ROOT/"public/november_followup_results.json").read_text(encoding="utf8"))
assert d["schema"]==1
assert len(d["checks"])==3
assert d["checks"][0]["id"]=="nov1-karakuri-name-discrepancy"
assert d["checks"][0]["machine_name_fix_supported"]
assert d["checks"][0]["observed"]["observed_number_count"]==7
assert d["checks"][0]["full_rainbow_claim_verified_as_setting"] is False
assert d["summary"]["manager_author_status_mirrors_with_precise_pregame_time"]==13
assert len(d["manager_posts"])==13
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
assert d["summary"]["new_setting_labels_confirmed"]==0
assert d["rules"]["never_backfill_manager_machine_clues_from_result"] is True
print("PASS verified 13 pregame X author posts, Nov24 33 referenced payouts and Nov30 2F-only caution")
