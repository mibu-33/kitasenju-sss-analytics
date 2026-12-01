#!/usr/bin/env python3
"""Cross-check Nov1/24/30 primary/mirrored claims and 13 original manager links.

No setting label is ever inferred from positive results, rainbow emoji,
unsourced screenshots or an after-event model. Original manager text is
mirrored by a third party; timestamps decoded from exact author status IDs.
"""
from __future__ import annotations
from collections import Counter
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json
from scripts.train_slot_models import complete_daily_records
from scripts.predict_rotation_ensemble import canonical_machine
from scripts.audit_x_evidence import tweet_time

ROOT=Path(__file__).resolve().parents[1]
JST=timezone(timedelta(hours=9))
SOURCE="public/reference/november_2026_followup_sources.json"
MANAGER="public/reference/manager_x_original_links_2026_11.json"
OUTPUT="public/november_followup_results.json"

def load(p):
    return json.loads((ROOT/p).read_text(encoding="utf8"))

def selected_rows(record,nums):
    return [record[n] for n in nums if n in record]

def machine_check(rows,numbers,expected):
    observed=sorted(set(canonical_machine(x["machine"]) for x in rows))
    return {"expected_machine":expected,"observed_machines":observed,
            "numbers":numbers,"observed_number_count":len(rows),
            "machine_name_agrees":len(rows)==len(numbers) and observed==[expected]}

def verify():
    raw=complete_daily_records()
    source=load(SOURCE)
    mgr=load(MANAGER)
    results=[]
    for item in source["fact_checks"]:
        day=item["date"]
        today=raw.get(day)
        if item["kind"]=="machine_name_reconciliation":
            if not today:
                results.append({"id":item["id"],"date":day,"status":"missing_raw_data"});continue
            checked=machine_check(selected_rows(today,item["numbers"]),item["numbers"],"からくり")
            status="conflict_independently_confirmed" if checked["machine_name_agrees"] else "unresolved"
            results.append({"id":item["id"],"date":day,"kind":item["kind"],
                            "status":status,"observed":checked,
                            "original_monthly_report_name":item["claim_name"],
                            "original_raw_source":item["raw_source"],
                            "machine_name_fix_supported":status=="conflict_independently_confirmed",
                            "full_rainbow_claim_verified_as_setting":False,
                            "setting_6_proven":False})
        elif item["kind"]=="reported_all_rainbow_after_event":
            groups=[]
            for group in item["reported_machines"]:
                a,b=map(int,group["numbers"].split("-"))
                nums=list(range(a,b+1))
                if len(nums)!=group["expected_count"]:raise AssertionError("seat range typo")
                rows=selected_rows(today,nums) if today else []
                name=machine_check(rows,nums,group["canonical"])
                diff=sum(int(r["diff"]) for r in rows)
                positives=sum(r["diff"]>0 for r in rows)
                strict=sum(r["games"]>=6000 and r["diff"]>=1500 for r in rows)
                sum_gap=diff-group["claimed_total_diff"]
                all_agree=(name["machine_name_agrees"] and abs(sum_gap)<=150
                           and positives==group["claimed_positive_count"])
                groups.append({
                  "name":group["name"],"canonical":group["canonical"],
                  "seat_numbers":nums,
                  "claimed_total_diff":group["claimed_total_diff"],
                  "observed_total_diff":diff if len(rows)==len(nums) else None,
                  "diff_gap":sum_gap if len(rows)==len(nums) else None,
                  "claimed_positives":group["claimed_positive_count"],
                  "observed_positives":positives if len(rows)==len(nums) else None,
                  "observed_strict_A_proxy":strict if len(rows)==len(nums) else None,
                  "machine_name_agrees":name["machine_name_agrees"],
                  "observed_machine_names":name["observed_machines"],
                  "observed_number_count":len(rows),
                  "outcome_corroborated":all_agree,
                  "actual_setting_confirmed":False
                })
            good=all(g["outcome_corroborated"] for g in groups)
            results.append({
               "id":item["id"],"date":day,"kind":item["kind"],
               "status":"reported_output_corroborated_not_setting" if good else "reported_output_needs_review",
               "reported_groups":groups,"source_page":item["source_page"],
               "independent_output_pages":item["independent_output_pages"],
               "source_post_after_event":True,
               "reported_rainbow_setting_proven":False,
               "eligible_for_verified_setting_training":False,
               "all_three_outputs_agree_with_raw":good,
               "complete_daily_raw_seats":len(today) if today else 0,
               "note":"Publisher's full-rainbow report has independent payout corroboration, not verified high settings."
            })
        elif item["kind"]=="reported_after_event_category_groups_no_complete_raw":
            pool=load(item["supplemental_source_file"])
            original=next((x for x in pool["sources"] if x["id"]=="suika1130"),None)
            assert original and original["event_date"]==day
            groups=original["groups"]
            alerts=[]
            for g in groups:
                if g["category"]=="run_12" and len(g["numbers"])!=12:
                    alerts.append({"category":"claimed_run_size_mismatch","numbers":g["numbers"],
                                   "publisher_label":"12連番","actual_numeric_count":len(g["numbers"])})
            reported=next(g for g in groups if g["category"]=="full_rainbow")
            raw_available=bool(today and len(today)>=400)
            results.append({
              "id":item["id"],"date":day,"kind":item["kind"],
              "status":"third_party_outcome_uncorroborated_aggregate_conflict",
              "source_page":item["source_page"],
              "source_class":item["source_class"],
              "original_post_x_id_verified":False,
              "reported_full_rainbow_numbers":reported["numbers"],
              "reported_full_rainbow_machine":reported["machine_tokens"][0],
              "reported_group_count":len(groups),
              "reported_groups":[{"category":g["category"],"seat_numbers":g["numbers"],
                                   "machine_tokens":g["machine_tokens"],
                                   "setting_verified":False} for g in groups],
              "reported_store_total_diff":item["reported_store_sum_diff"],
              "alternate_site_reported_total_diff":item["independent_aggregate_claim_sum_diff"],
              "aggregate_difference_coins":item["reported_store_sum_diff"]-item["independent_aggregate_claim_sum_diff"],
              "aggregates_conflict":True,
              "full_venue_raw_data_available":raw_available,
              "raw_seat_count":len(today) if today else 0,
              "count_errors":alerts,
              "rainbow_setting_verified":False,
              "eligible_for_verified_setting_training":False,
              "note":"Same venue/date two incompatible aggregate claims. Neither verified setting nor complete independently audited total."
            })
        elif item["kind"]=="partial_daily_outcome":
            results.append({
              "id":item["id"],"date":day,"kind":item["kind"],
              "status":"partial_2F_only",
              "reported_floor":item["observed_floor"],
              "reported_floor_seats":item["reported_seats"],
              "reported_floor_sum_diff":item["reported_total_diff"],
              "reported_floor_positive_seats":item["reported_positive_seats"],
              "reported_floor_mean_games":item["reported_mean_games"],
              "source":item["source"],
              "complete_full_venue_day":bool(today and len(today)>=400),
              "full_venue_raw_seat_count":len(today) if today else 0,
              "setting_6_proven":False,
              "note":"Cannot compare the 2F report with a 451-seat daily total; 1F not sourced."
            })
    managers=[]
    for post in mgr["posts"]:
        status=tweet_time(post["status_url"])
        expected=post["posted_at_jst"]
        delta=abs((status-datetime.fromisoformat(expected)).total_seconds())
        before=status.date().isoformat()<post["target_date"]
        managers.append({
          "target_date":post["target_date"],
          "original_x_status_url":post["status_url"],
          "mirror":post["mirror_url"],
          "source_text_topic":post["topic"],
          "decoded_published_at_jst":status.isoformat(timespec="seconds"),
          "source_time_claimed_jst":expected,
          "timestamp_exact_id_consistent":delta<=1,
          "before_target_day":before,
          "author_status_text_mirror_verified":post["author_status_and_text_mirrored"],
          "original_media_verified":False,
          "ssS_only":False,
          "hint_machine_verified":False,
          "time_evidence_class":"B" if before and delta<=1 else "D",
        })
    result={
      "schema":1,
      "generated_at_jst":datetime.now(JST).isoformat(timespec="seconds"),
      "venue":"ピーアーク北千住SSS",
      "source_references":[SOURCE,MANAGER],
      "checks":results,
      "manager_posts":managers,
      "summary":{
        "machine_name_conflicts_confirmed":sum(c["status"]=="conflict_independently_confirmed" for c in results),
        "post_event_report_groups_payout_correlated":sum(g.get("outcome_corroborated",False) for c in results for g in c.get("reported_groups",[])),
        "post_event_report_groups_checked":sum(len([g for g in c.get("reported_groups",[]) if "outcome_corroborated" in g]) for c in results),
        "additional_unverified_publisher_category_groups":sum(len([g for g in c.get("reported_groups",[]) if "outcome_corroborated" not in g]) for c in results),
        "manager_author_status_mirrors_with_precise_pregame_time":sum(x["before_target_day"] and x["timestamp_exact_id_consistent"] and x["author_status_text_mirror_verified"] for x in managers),
        "manager_media_images_verified":0,
        "nov30_aggregate_conflicts":sum(x.get("aggregates_conflict",False) for x in results),
        "new_setting_labels_confirmed":0,
      },
      "rules":{
        "never_interpret_full_rainbow_as_setting_six":True,
        "never_infer_1F_outcomes_from_2F_summary":True,
        "never_backfill_manager_machine_clues_from_result":True,
        "public_mirror_is_not_primary_X_API":True,
        "distinguish_event_day_and_date_posted":True,
      },
    }
    path=ROOT/OUTPUT
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("FOLLOWUP",json.dumps(result["summary"],ensure_ascii=False))
    print("REPORTS",[(x["id"],x["status"]) for x in results])
    for c in results:
        for g in c.get("reported_groups",[]):
            if "outcome_corroborated" in g:
                print("MACHINE",g["name"],g["outcome_corroborated"],g["observed_total_diff"],g["claimed_total_diff"])
            else:
                print("REPORTED_GROUP_UNVERIFIED",g["category"],len(g["seat_numbers"]))
if __name__=="__main__":verify()
