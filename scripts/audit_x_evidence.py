#!/usr/bin/env python3
"""Cautious provenance audit for P-ARK Kita-Senju SSS X promo/result evidence.

Never invent validation or silently treat a repost as a first-party setting report.
A tweet Snowflake timestamp is strong *integrity* evidence for a link only, not
proof the image/text came from that tweet or that the claim is true.

No live network: all referenced pages are manually confirmed and stored with
explicit source class. Recompute raw seat-day matches when available.
"""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from pathlib import Path
from collections import Counter
import json
import re
from scripts import train_slot_models as base
from scripts.predict_rotation_ensemble import canonical_machine

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"public"/"x_evidence_audit.json"
JST=timezone(timedelta(hours=9))
X_EPOCH=1288834974657
X_RE=re.compile(r"(?:x\.com|twitter\.com)/[^/]+/status/(\d+)",re.I)
BAD_STORE_RE=re.compile(r"(?<!\d)id=1102(?!\d)")

def load(rel):
    return json.loads((ROOT/rel).read_text(encoding="utf8"))

def tweet_time(link):
    m=X_RE.search(link or "")
    if not m: return None
    stamp=((int(m.group(1)) >> 22)+X_EPOCH)/1000.
    return datetime.fromtimestamp(stamp,timezone.utc).astimezone(JST)

def iso(dt):
    return dt.isoformat(timespec="seconds") if dt else None

def stamp_delta_hours(link,posted):
    d=tweet_time(link)
    if not d or not posted:return None
    try:
        p=datetime.fromisoformat(posted).astimezone(JST)
    except ValueError:
        return None
    return round(abs((p-d).total_seconds())/3600,3)

def audit_photo(rec):
    src=rec.get("source_post")
    hours=stamp_delta_hours(src,rec.get("published_at_jst"))
    original=bool(src and tweet_time(src))
    store_ok=not any(BAD_STORE_RE.search(str(rec.get(k) or "")) for k in ("source_post","source_archive"))
    conditions=[]
    if not store_ok:conditions.append("wrong_store_url")
    if not original:conditions.append("post_is_not_exact_url")
    if hours is not None and hours>6:conditions.append("timestamp_mismatch_over_6h")
    if not rec.get("image_url"):conditions.append("no_image")
    if rec["category"]=="post_event_recap":
        conditions.append("month_end_recaps_cannot_be_used_before_original_publication")
    class_name=("reject" if not store_ok else
                "quarantine" if ("timestamp_mismatch_over_6h" in conditions) else
                "context_only" if not original or rec["category"]=="post_event_recap" else
                "dated_promotion_repost")
    return {
      "id":rec["id"],"kind":"x_poster","event_day":rec.get("date_applies"),
      "claim_type":rec["category"],"source":src,"image":rec.get("image_url"),
      "archive":rec.get("source_archive"),"account":rec.get("source_account"),
      "archive_or_claimed_time":rec.get("published_at_jst"),
      "x_id_time":iso(tweet_time(src)),"timestamp_offset_hours":hours,
      "reliability":class_name,
      "image_content_independently_verified":False,
      "settings_verified":False,
      "forecast_input_allowed":False if rec["category"]=="post_event_recap" else
          (class_name=="dated_promotion_repost" and rec["category"]=="daily_recommendations"),
      "warnings":conditions,
      "note":"X link time consistency does NOT verify settings, poster visual or machine eligibility."
    }

def audit_programs(data):
    rows=[]
    for row in data["periods"]:
        original_verified=bool(row.get("original_x_post_url_verified"))
        correct_store=not any(BAD_STORE_RE.search(str(row.get(k) or "")) for k in ("source_url","schedule_url","crosscheck_url","secondary_source_url"))
        warnings=[]
        if not correct_store:warnings.append("wrong_store_1102")
        if not original_verified:warnings.append("original_per_day_x_roster_not_verified")
        if row.get("availability_for_historical_backtest")=="not_verified":
            warnings.append("historical_publication_time_unknown")
        rows.append({
          "id":row["start"]+":"+row["name"],"kind":"rotation_roster",
          "start":row["start"],"end":row["end"],"program":row["name"],
          "roster_group_count":len(set(row["group_ids"])),
          "original_x_post_verified":original_verified,
          "reported_before_target":bool(row.get("available_from")),
          "trusted_pre_target_features_allowed":bool(original_verified and correct_store),
          "reliability":"context_only" if correct_store else "reject",
          "warnings":warnings,
          "source":row.get("source_url"),"schedule":row.get("schedule_url"),
          "note":"Promotion schedule and a six-group pool are NOT confirmation of a daily target."
        })
    return rows

def audit_result(data,full_days):
    claimed=data["posted_at_jst"]
    url=data["source_post"]
    hours=stamp_delta_hours(url,claimed)
    day=data["result_date"]
    complete=full_days.get(day)
    status="quarantine" if hours is None or hours>6 else "unverified"
    observed=[]
    for row in data["results"]:
        n=int(row["number"])
        actual=complete.get(n) if complete else None
        match={"rank":row["rank"],"number":n,
               "claimed_diff":row["diff"],"claimed_machine":row["machine"],
               "full_day_match":"unavailable" if actual is None else "unverified"}
        if actual is not None:
            machine_match=canonical_machine(actual["machine"])==canonical_machine(row["machine"])
            diff_gap=abs(actual["diff"]-row["diff"])
            match.update({"actual_machine":actual["machine"],"actual_diff":actual["diff"],
                          "machine_match":machine_match,"diff_abs_gap":diff_gap})
            match["full_day_match"]="agrees" if machine_match and diff_gap<=100 else "conflicts"
        observed.append(match)
    agreed=sum(r["full_day_match"]=="agrees" for r in observed)
    conflicts=sum(r["full_day_match"]=="conflicts" for r in observed)
    if conflicts:status="quarantine"
    # Even 10/10 agreement cannot resolve a linked-tweet provenance contradiction.
    if hours is not None and hours>6:status="quarantine"
    return {
      "id":"2026-11-30-top10","kind":"after_event_selected_top10",
      "event_day":day,"alleged_posted_at":claimed,
      "linked_x_status_timestamp":iso(tweet_time(url)),
      "hours_between_claim_and_x_id":hours,
      "source":url,"archive":data["source_archive"],
      "images":data["image_urls"],"observed_rows":len(observed),
      "full_day_source_available":bool(complete),
      "full_day_row_matches":agreed,"full_day_row_conflicts":conflicts,
      "rows":observed,"reliability":status,
      "setting_label_usable":False,
      "rotation_winner_label_usable":False,
      "usable_for_day_of_forecast":False,
      "warnings":[
         "Linked X status Snowflake timestamp does not match the archive's alleged post time" if hours and hours>6 else None,
         "Only a selected top10; unreported other machines are not negatives",
         "累計スタート is not directly comparable to total-G for strict-A",
         "No independent seat-day comparison yet" if not complete else None,
      ],
    }

def audit_rainbow_case(case,full_days):
    """Independently corroborate a published machine claim against raw G/diff.

    This verifies machine mapping and output only. Settings remain unknown.
    """
    day=case["result_date"]
    daily=full_days.get(day,{})
    expected={int(x["number"]):x for x in case["seats"]}
    reported_numbers=set(map(int,case["claimed_numbers"]))
    assert set(expected)==reported_numbers, "Source claim numbers do not match comparison table"
    matched_machine=matched_payout=0
    entries=[]
    for number in sorted(expected):
        source_row=expected[number]
        internal=daily.get(number)
        machine_ok=bool(internal and canonical_machine(internal["machine"])==
                        canonical_machine(source_row["machine"]))
        payout_ok=bool(internal and abs(internal["diff"]-source_row["diff"])<=100)
        matched_machine+=int(machine_ok)
        matched_payout+=int(payout_ok)
        strict=source_row["games"]>=6000 and source_row["diff"]>=1500
        entries.append({"number":number,"external_machine":source_row["machine"],
                        "external_games":source_row["games"],"external_diff":source_row["diff"],
                        "is_strict_A_proxy":strict,
                        "internal_day_available":internal is not None,
                        "machine_corresponds":machine_ok,
                        "difference_corresponds_within_100":payout_ok,
                        "internal_games":internal["games"] if internal else None,
                        "internal_diff":internal["diff"] if internal else None})
    n=len(entries)
    return {
      "id":day+"-reported-all-rainbow-world-dai-star",
      "claim":"Publisher alleged all-rainbow for four World Dai Star seats 70-73",
      "publisher_claim_url":case["claim_source"],
      "external_daily_source_url":case["independent_data_source"],
      "event_day":day,
      "seats":entries,
      "count":n,
      "confirmed_machine_from_independent_output_site":n,
      "internal_day_available":bool(daily),
      "internal_machine_matches":matched_machine,
      "internal_diff_matches":matched_payout,
      "observed_strict_A_count":sum(x["is_strict_A_proxy"] for x in entries),
      "observed_positive_diff_count":sum(x["external_diff"]>0 for x in entries),
      "observed_negative_diff_count":sum(x["external_diff"]<0 for x in entries),
      "reliability":"output_corroborated_not_setting" if matched_payout==n else "partial_corroboration",
      "claimed_all_rainbow_verified_as_setting":False,
      "setting_6_verified":False,
      "rotation_winner_verified":False,
      "notes":"Two high-output strict A seats and one negative seat among four reported. Neither positive nor negative payout establishes the actual setting."
    }

def main():
    sources=load("public/reference/x_rotation_announcements_2026.json")
    top10=load("public/reference/x_top10_outcome_2026_11_30.json")
    rainbow_case=load("public/reference/x_rainbow_crosscheck_2026_11_25.json")
    suika=load("public/reference/suika_rainbow_2026_11.json")
    placements=load("data/placement_evidence.json")
    full_days=base.complete_daily_records()
    photos=[audit_photo(p) for p in sources["photo_evidence"]]
    programs=audit_programs(sources)
    top=audit_result(top10,full_days)
    rainbow_crosscheck=audit_rainbow_case(rainbow_case,full_days)
    count=Counter(p["reliability"] for p in photos+programs+[top])
    report={
      "schema":1,
      "generated_at_jst":datetime.now(JST).isoformat(timespec="seconds"),
      "approved_store":{"name":"ピーアーク北千住SSS","archive_id":1223,"address":"東京都足立区千住旭町3-5"},
      "rejected_store":{"name":"ピーアーク北千住","archive_id":1102,"address":"東京都足立区千住3丁目92 ミルディスI番館1階"},
      "source_hierarchy":{
        "A":"An original time-verifiable pre-event X post and original screenshot plus independently matched same-store dates/numbers",
        "B":"Traceable third-party source image/post and independent daily seat-level corroboration; still not confirmed settings",
        "C":"Secondhand monthly recap, inferred rotation pool, or single uncorroborated photo; analysis context only",
        "D":"Wrong store, mismatched dates/IDs, or conflicts; quarantined/rejected",
      },
      "reliability_classes":{
        "dated_promotion_repost":"An exact social post URL has consistent approximate archive timestamp; this only supports promotion context, never setting results",
        "context_only":"Partial evidence such as monthly summary or generic campaign without exact pre-event X timestamp",
        "unverified":"Original post details or independently sourced seat-day data are unavailable",
        "quarantine":"Contradiction in link/time or independent outcomes; do not use for target labels",
        "reject":"Wrong store or plainly invalid identity",
      },
      "photos":photos,
      "programs":programs,
      "top10_outcome":top,
      "rainbow_case_study":rainbow_crosscheck,
      "reported_all_rainbow_days":{
        "date_count":len(suika["reports"]),
        "latest":max(x["date"] for x in suika["reports"]),
        "source":"monthly repost / publisher attribution, without all original timestamps",
        "settings_verified_days":0,
        "eligible_as_confirmed_settings":False,
        "note":"Disclose as third-party reports only, no inverse inference that unmentioned dates lacked targets."
      },
      "reported_columns":{
        "record_count":len(placements["reported_arrangements"]),
        "after_event_compiled":True,
        "independent_original_post_verified_count":0,
        "setting_verified_group_count":0,
        "note":"A row listed after a result is not itself a verified physically adjacent machine block."
      },
      "review_counts":dict(count),
      "allowed_training_targets":[
        "fully sourced, complete date/seat payout outcomes as observed proxies; not settings",
        "a specifically confirmed event winner only when independently corroborated by an exact dated source"
      ],
      "excluded_from_confirmed_rotation_winner_training":[
        "all 28 monthly reported-all-rainbow source labels with unverified original timestamps",
        "reported arrangements from 13 partly selected dates without complete negative reporting",
        "11/30 after-event selected top10 with contradictory linked X ID timestamp",
        "same-day program six-roster lists: these enumerate candidates, not winners"
      ],
      "automation_policy":"Recompute this audit after each source amendment or new complete daily source. Do not automatically verify unknown social posts without trustworthy primary links.",
      "direct_source_urls":[
        "https://www.triplex777.com/detail/1223",
        "https://note.com/akb_sss_shisa/n/n41e9c59526b7",
        "https://note.com/cozy_fowl8277/n/na874d5c4a382",
      ],
    }
    report["top10_outcome"]["warnings"]=[x for x in report["top10_outcome"]["warnings"] if x]
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("AUDIT",json.dumps({"posters":len(photos),"campaigns":len(programs),
                              "classes":report["review_counts"],
                              "date_mismatch_hours":top["hours_between_claim_and_x_id"],
                              "top10_source_class":top["reliability"],
                              "raw_crosscheck_ready":top["full_day_source_available"], "rainbow_1125_payout_matches":rainbow_crosscheck["internal_diff_matches"]},ensure_ascii=False))

if __name__=="__main__":
    main()
