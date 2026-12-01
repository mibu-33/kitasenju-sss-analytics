#!/usr/bin/env python3
"""November 2026 recap extraction contract: month-wide categorical coverage and no hindsight training."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import build_november_source_ledger as m

fixture=[
"1日　ダーツ　八重桜","〖示唆ポスト〗","北千住エリア店長の","マークです",
"八重桜"," #絶対夜桜","〖示唆画像〗","〖晒し屋ポスト〗",
"【毎日】","〖晒し屋の答え合わせ〗","11/1","📝ピーアーク北千住SSS",
"✅全🌈機種","32-35 青ブタ","680-686 からくり2",
"✅3連番","743-745 転生王女・D4DJ・ストブラ",
"💭店長X考察","桜→新鬼3",
"2日　ペア シタマチ","〖示唆ポスト〗","マークです",
"〖示唆画像〗","〖晒し屋の答え合わせ〗","11/2",
"✅ペア","5-6 マギレコ",
]
daily=m.sections(fixture)
assert set(daily)=={1,2}
assert m.numbers_of_line("32-35 青ブタ")==[32,33,34,35]
assert m.numbers_of_line("695 700 703-705 1005ヴヴヴ")==[695,700,703,704,705,1005]
assert m.numbers_of_line("2008東京喰種")==[2008]
assert m.category("✅全🌈機種")=="full_rainbow"
assert m.category("✅1/4角チャレンジ")=="corners"
assert m.category("✅各列他")=="columns_other"
assert m.category("✅ペア")=="two_run"
suf=m.normalize_claims([("tail","末尾⑦ 7 17 47 77"),("area_tail","青エリア末尾 2 742 752 762")],{})
assert suf["tail"]["reported_numbers"]==[17,47,77]
assert suf["tail"]["excluded_terminal_digits"]==[7]
assert suf["area_tail"]["reported_numbers"]==[742,752,762]
assert suf["area_tail"]["excluded_terminal_digits"]==[2]
fixture_mentions,_=m.report_lines(daily[1]["lines"])
assert len(fixture_mentions)==3
parsed=m.normalize_claims(fixture_mentions,{})
assert parsed["full_rainbow"]["reported_numbers"]==[32,33,34,35,680,681,682,683,684,685,686]
assert parsed["three_run"]["reported_numbers"]==[743,744,745]
hint=m.day_manager(daily[1])
assert hint["exact_pre_event_post_verified"] is False
assert hint["original_x_url"] is None
assert hint["hypotheses_usable_as_historical_prediction_inputs"] is False
assert hint["manager_post_claimed"] is True

d=json.loads((ROOT/"public/reference/november_2026_report_ledger.json").read_text(encoding="utf8"))
assert d["schema"]==1
assert len(d["days"])==30
assert d["days"][0]["date"]=="2026-11-01"
assert d["days"][-1]["date"]=="2026-11-30"
assert d["coverage"]["secondary_daily_sections"]>=28
assert d["coverage"]["secondary_report_days"]>=20
assert d["coverage"]["manager_primary_x_timestamp_verified"]==14
assert d["coverage"]["manager_original_by_independent_mirror_not_x_api"]==14
assert all(not x["manager"].get("original_image_verified",False) for x in d["days"])
assert d["coverage"]["independently_confirmed_settings"]==0
assert d["safety"]["no_training_on_posthoc_manager_interpretation"] is True
assert d["safety"]["negative_class_from_absent_report"]=="forbidden"
assert all(x["eligible_for_confirmed_setting_training"] is False for x in d["days"])
assert sum(x["manager"].get("exact_pre_event_post_verified",False) for x in d["days"])==14
assert all(x["manager"].get("original_image_verified",False) is False for x in d["days"])
assert all(x["manager"].get("original_x_api_checked",False) is False for x in d["days"])
assert all(x["manager"].get("manager_hint_usable_as_machine_score",False) is False for x in d["days"])
assert any(x["reported_categories"].get("full_rainbow") for x in d["days"])
assert d["coverage"]["secondary_report_days"]==28
assert d["coverage"]["secondary_report_empty_placeholders"]==["2026-11-24","2026-11-30"]
assert d["coverage"]["manager_clue_sections"]==30
assert "2026-11-01" in d["coverage"]["days_with_any_conflicts"]
assert set(d["coverage"]["days_with_duplicate_source_headings"])=={"2026-11-08","2026-11-09","2026-11-10"}
nov1=d["days"][0]
assert d["coverage"]["reported_category_group_checks"]>=420
assert d["coverage"]["source_groups_with_machine_name_conflicts"]==[{"date":"2026-11-01","category":"full_rainbow"}]
assert all(not z["actual_settings_verified"] for x in d["days"] for z in x.get("per_category_observed_output_checks",{}).values())
assert nov1["reported_categories"]["full_rainbow"]["reported_numbers"]==[32,33,34,35,680,681,682,683,684,685,686]
assert any(x.get("type")=="two_publishers_disagree_on_full_rainbow_machine" for x in nov1["raw_comparison"]["source_conflicts"])
nov29=d["days"][28]
assert nov29["reported_categories"]["full_rainbow"]["reported_numbers"]==[119,120,121,122,123,124,125]
assert nov29["reported_all_rainbow_by_suika_publisher"]==[]
assert nov29["raw_comparison"]["complete_day_available"] is True
assert d["days"][23]["answer_check_has_listed_items"] is False
assert d["days"][29]["answer_check_has_listed_items"] is False
assert d["days"][29]["manager"]["topic_from_monthly_recap_heading"]=="0付く BLACK JACK"
print("PASS November 30-day source ledger, seat group parsing, no false original X timestamps or settings")
