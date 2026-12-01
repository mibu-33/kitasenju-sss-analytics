#!/usr/bin/env python3
"""Build an exhaustive NOVEMBER 2026 source-report ledger for Kita-Senju SSS.

Single read-only, robots-aware fetch of the public November recap. The note is
a SECONDARY RETROSPECTIVE INDEX. It is not original X, is not setting proof,
and cannot establish when a clue became available. Store transformed factual
mentions (date, categories, machines, numbered seats) rather than copied prose.

Designed to flag conflicts between the secondary recap, Suika reported rainbow
labels and separately collected day-specific complete venue records. Never
reinterpret unreported as negative or turn interesting manager wording into
a setting forecast.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib import robotparser
import json,re,sys
import requests
from bs4 import BeautifulSoup
from scripts.train_slot_models import complete_daily_records
from scripts.predict_rotation_ensemble import canonical_machine

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"public/reference/november_2026_report_ledger.json"
URL="https://note.com/akb_sss_shisa/n/n41e9c59526b7"
UA="SSS-Analytics/1.6 (low-frequency source validation; robots-aware)"
HEAD=re.compile(r"^([1-9]|[12]\d|30)日[ \t　]+(.+)$")
DAY=re.compile(r"^11\s*/\s*(\d{1,2})$")
SEAT_RANGE=re.compile(r"(?<!\d)(\d{1,4})\s*[-〜~－–]\s*(\d{1,4})(?!\d)")
SEAT_NUMBER=re.compile(r"(?<![0-9A-Za-z一-龥ぁ-ゔァ-ヴー])([0-9]{1,4})(?![0-9])")
MARKS=("〖示唆ポスト〗","〖示唆画像〗","〖その日のイベ〗",
       "〖晒し屋ポスト〗","〖晒し屋の答え合わせ〗")
SEAT_CAT_HINTS=(
 ("full_rainbow",("全🌈機種","全虹機種","全🌈系")),
 ("full_machine",("全台機種","全台系")),
 ("half_machine",("1/2機種","1/2系")),
 ("third_machine",("1/3機種","1/3系")),
 ("roundtable",("円卓チャレンジ","円卓")),
 ("daily_seats",("毎日機種","毎日🌈","毎日")),
 ("corners",("1/4角チャレンジ","1/4角")),
 ("vertical",("縦列","縦")),
 ("horizontal",("横列","横")),
 ("columns_other",("各列他","各列仕掛け","列仕掛け")),
 ("five_run",("5連番","5台並び","５連番")),
 ("three_run",("3連番","3台並び","３連番")),
 ("two_run",("2連番","２連番","2台並び","ペア")),
 ("single",("単品",)),
 ("generic_machine",("その他3台以上機種","機種","固まり")),
 ("generic_runs",("連番","並び")),
 ("area_tail",("エリア末尾",)),
 ("tail",("末尾",)),
 ("manufacturer",("メーカー",)),
)
# Only compare a machine alias when genuinely present as a contiguous string
# in the recap's numeric mention, not in unrelated manager words.
MACHINE_CUE=re.compile(r"(?:[\s　]*)(?:[A-Za-z0-9一-龥ぁ-ゔァ-ヴー・ⅣⅤⅥⅡ]+)")

def read(p):
    return json.loads((ROOT/p).read_text(encoding="utf8"))

def robots_allowed(session,url):
    sp=urlsplit(url)
    root=sp.scheme+"://"+sp.netloc+"/robots.txt"
    try:
        response=session.get(root,timeout=20)
        if not response.ok: return False
        p=robotparser.RobotFileParser()
        p.parse(response.text.splitlines())
        return p.can_fetch(UA,url)
    except requests.RequestException:return False

def fetch_recap():
    session=requests.Session()
    session.headers.update({"User-Agent":UA,"Accept-Language":"ja,en;q=0.6"})
    if not robots_allowed(session,URL):
        raise RuntimeError("robots.txt disallowed/unavailable: no data fetch, do not fake completeness")
    resp=session.get(URL,timeout=38)
    if resp.status_code in (401,403,429):
        raise RuntimeError("source temporarily unavailable HTTP "+str(resp.status_code))
    resp.raise_for_status()
    if urlsplit(resp.url).netloc!="note.com":
        raise RuntimeError("recap redirected away from note.com")
    soup=BeautifulSoup(resp.text,"html.parser")
    article=soup.find("article") or soup
    lines=[re.sub(r"\s+"," ",l).strip() for l in article.get_text("\n",strip=True).splitlines()]
    # note.com renders the corner-bracket markers in HTML as 【...】 rather
    # than the note editor's 〖...〗, unlike search-engine markdown output.
    lines=[l.replace("【","〖").replace("】","〗") for l in lines]
    return [l for l in lines if l]

def sections(lines):
    heads=[]
    for i,line in enumerate(lines):
        m=HEAD.fullmatch(line)
        if m and any("〖示唆ポスト〗" in q for q in lines[i+1:i+6]):
            day=int(m.group(1))
            heads.append((day,i,m.group(2)))
    distinct={}
    for i,(day,start,topic) in enumerate(heads):
        next_start=heads[i+1][1] if i+1<len(heads) else len(lines)
        block=lines[start+1:next_start]
        # Sometimes the article includes a second pasted heading for the same
        # day. Prefer the block whose own answer check says 11/<day>.
        # Never merge guesses across duplicated secondary sections.
        expected="11/"+str(day)
        selected={"date":"2026-11-%02d"%day,"topic":topic,
                  "lines":block,
                  "heading_repeated_in_source":False,
                  "internal_answer_day_mentioned":expected in block}
        if day in distinct:
            prior=distinct[day]
            selected["heading_repeated_in_source"]=True
            prior["heading_repeated_in_source"]=True
            if (int(selected["internal_answer_day_mentioned"]),len(block)) <= (int(prior["internal_answer_day_mentioned"]),len(prior["lines"])):
                continue
        distinct[day]=selected
    return distinct

def sub(lines,after,before=None):
    try: start=next(i for i,v in enumerate(lines) if after in v)+1
    except StopIteration:return []
    end=len(lines)
    if before:
        try:end=next(i for i in range(start,len(lines)) if before in lines[i])
        except StopIteration:pass
    return lines[start:end]

def post_tags(block):
    out=[]
    for item in block:
        for m in re.finditer(r"#[^\s#]+",item):
            tag=m.group()
            if tag not in out and len(tag)<45:out.append(tag)
    return out[:12]

def category(name):
    s=re.sub(r"^[✅🔸◾️\s]+","",name).strip()
    for typ,words in SEAT_CAT_HINTS:
        if any(word in s for word in words):
            return typ
    return "unclassified"

def report_lines(lines):
    pos=next((i for i,line in enumerate(lines) if "〖晒し屋の答え合わせ〗" in line),-1)
    if pos<0:return [],False
    text=lines[pos+1:]
    # The recap usually includes a post-hoc analysis *after* the report.
    post_analysis=next((i for i,line in enumerate(text) if "💭店長X考察" in line),len(text))
    text=text[:post_analysis]
    items=[]
    cat=None
    for line in text:
        if line.startswith("✅") or (line.startswith("◾") and any(x in line for x in ("縦列","横列"))):
            cat=category(line)
            continue
        if cat and line and "📝ピーアーク" not in line and not DAY.fullmatch(line) \
           and not line.startswith(("総差枚","平均","http","※")):
            items.append((cat,line))
    return items,True

def numbers_of_line(line):
    text=line
    ids=set()
    for a,b in SEAT_RANGE.findall(line):
        a,b=int(a),int(b)
        if 1<=a<=3000 and a<=b and b-a<=35:
            ids.update(range(a,b+1))
    text=SEAT_RANGE.sub(" ",text)
    for v in SEAT_NUMBER.findall(text):
        n=int(v)
        if 1<=n<=3000:ids.add(n)
    return sorted(ids)

def machine_tokens(line):
    """Only machine names/factual nominal groups, stripping numeric seat strings.
    Intentionally not copying original article descriptions or clue prose."""
    s=SEAT_RANGE.sub(" ",line)
    s=SEAT_NUMBER.sub(" ",s)
    s=re.sub(r"[＋+＝=🚩🔥🌈➜→➡️🌟⚡️？?（）()、　]+"," ",s)
    words=[re.sub(r"^[◇・:：.-]+|[◇・:：.-]+$","",w).strip()
           for w in re.split(r"[\s・,，／/]+",s)]
    return list(dict.fromkeys(w for w in words if len(w)>=2 and len(w)<=42 and
                              not w.startswith(("✅","〖","📝"))))[:20]

def normalize_claims(mentioned,raw_days):
    grouped={}
    for typ,text in mentioned:
        g=grouped.setdefault(typ,{"reported_numbers":[],"reported_machine_tokens":[],
                                  "factual_number_groups":[],
                                  "numbered_mentions":0,"unnumbered_mentions":0})
        nums=numbers_of_line(text)
        # 末尾⑦ / 青エリア末尾⑦ denotes a terminal DIGIT, not seat 7.
        # With no explicit "7番台" wording, ignore one-digit suffixes in
        # numbered seat verification. Keep the digit as a non-seat clue.
        if typ in ("tail","area_tail"):
            g.setdefault("excluded_terminal_digits",[])
            g["excluded_terminal_digits"].extend(n for n in nums if n<10)
            nums=[n for n in nums if n>=10]
        tokens=machine_tokens(text)
        g["reported_numbers"].extend(nums)
        g["reported_machine_tokens"].extend(tokens)
        if nums:g["factual_number_groups"].append({"numbers":nums,"machine_tokens":tokens})
        g["numbered_mentions" if nums else "unnumbered_mentions"]+=1
    for g in grouped.values():
        g["reported_numbers"]=sorted(set(g["reported_numbers"]))
        g["reported_machine_tokens"]=list(dict.fromkeys(g["reported_machine_tokens"]))
        if "excluded_terminal_digits" in g:
            g["excluded_terminal_digits"]=sorted(set(g["excluded_terminal_digits"]))
    return grouped

def day_manager(section):
    lines=section["lines"]
    mgr=sub(lines,"〖示唆ポスト〗","〖示唆画像〗")
    if not mgr:
        mgr=sub(lines,"〖示唆ポスト〗","〖その日のイベ〗")
    idx=next((i for i,l in enumerate(lines) if "〖晒し屋の答え合わせ〗" in l),len(lines))
    before=lines[:idx]
    hypothesis=[]
    for i,l in enumerate(before):
        if "💭店長X考察" in l:
            for w in before[i+1:]:
                if w.startswith(("〖","✅")): break
                if any(k in w for k in ("→","➡","？","?")) and len(w)<120:
                    hypothesis.append(w[:95])
    # Contextual, retrospectively transcribed manager headline; never original ID.
    return {"account":"@KITASENJYUAREA",
            "manager_post_claimed":bool(mgr and "マーク" in " ".join(mgr[:10])),
            "topic_from_monthly_recap_heading":section["topic"][:110],
            "post_hashtag_tokens":post_tags(mgr),
            "original_x_url":None,
            "original_posted_at_jst":None,
            "exact_pre_event_post_verified":False,
            "original_image_verified":False,
            "third_party_hypotheses_retrospective":list(dict.fromkeys(hypothesis))[:14],
            "hypotheses_usable_as_historical_prediction_inputs":False,
            "two_store_ambiguity":"Manager oversees the Kita-Senju AREA, not only SSS"}

SOURCE_NAME_ALIASES={
    "ダイスター":"ワタスタ",
    "ワールドダイスター":"ワタスタ",
    "SAO2":"ソードアート・オンラインⅡ",
    "SAOⅡ":"ソードアート・オンラインⅡ",
    "かぐや様":"かぐや",
    "レヴュースタァ":"レビュスタ",
    "スタァライト":"レビュスタ",
    "リオエース2":"リオ2",
    "モンハンライズ":"ライズ",
    "とある禁書目録2":"とある2",
    "かのかり":"かのかり",
    "からくりサーカス":"からくり",
    "からくりサーカス2":"からくり2",
    "Lからくり":"からくり",
    "新鬼武者3":"新鬼3",
    "戦国コレクション6":"戦コレ6",
    "七つの魔剣":"七つま",
    "彼女お借りします":"かのかり",
    "モンハンライズ":"ライズ",
    "ハッピージャグラーⅧ":"ハッピージャグラーVIII",
    "ハッピージャグVIII":"ハッピージャグラーVIII",
    "ハッピージャグラーVⅢ":"ハッピージャグラーVIII",
    "リコリコ":"リコリス・リコイル",
    "ジャグガ":"ジャグラーガールズSS",
    "バイオRE":"バイオハザードRE:3",
    "いざ番長":"いざ！番長",
    "GGO":"ソードアート・オンライン オルタナティブ ガンゲイル・オンライン",
    "Vivy":"Vivy ‐Fluorite Eye's Song‐",
    "星矢":"聖闘士星矢 黄金十二宮",
    "ミリゴ神々":"ミリオンゴッド‐神々の軌跡‐",
    "ななつま":"七つま",
    "ゴジエヴァ2":"ゴジエヴァ2",
    "ゴジラ対エヴァンゲリオン":"ゴジエヴァ2",
}
# The raw table omits the edition numeral, so preserve this as uncertainty,
# not a proven machine-version match (especially important for new releases).
VERSION_UNVERIFIED_ALIASES={"ゴジエヴァ2","ゴジラ対エヴァンゲリオン"}
def check_reported_group_machine(category,group,today):
    """Never use payouts or manager interpretations to resolve an ambiguous label."""
    numbers=group["numbers"]
    items=[today[n] for n in numbers if n in today]
    installed=sorted(set(SOURCE_NAME_ALIASES.get(canonical_machine(r["machine"]),canonical_machine(r["machine"])) for r in items))
    source=group["machine_tokens"]
    normalized=[SOURCE_NAME_ALIASES.get(x,canonical_machine(x)) for x in source]
    edition_ambiguous=any(x in VERSION_UNVERIFIED_ALIASES for x in source) or any(
        canonical_machine(r["machine"]) in VERSION_UNVERIFIED_ALIASES for r in items)
    # A full-rainbow or full-machine number group should normally be a single
    # installed machine. Mixed-machine consecutive or daily lists need not.
    exact_label=(len(normalized)==1 and len(installed)==1)
    machine_match=bool(exact_label and normalized[0]==installed[0])
    return {
      "reported_numbers":numbers,
      "reported_machine_tokens":source,
      "actual_installed_machine_labels":installed,
      "checked_seats":len(items),
      "missing_seats":sorted(set(numbers)-set(int(x["number"]) for x in items)),
      "strict_A_seats":sum(r["games"]>=6000 and r["diff"]>=1500 for r in items),
      "negative_payout_seats":sum(r["diff"]<0 for r in items),
      "actual_mean_games":round(sum(r["games"] for r in items)/len(items)) if items else None,
      "actual_mean_diff":round(sum(r["diff"] for r in items)/len(items)) if items else None,
      "name_match_status":(
        "edition_not_explicit_in_raw_inventory" if exact_label and machine_match and edition_ambiguous else
        "matching_claimed_machine" if exact_label and machine_match else
        "contradicts_claimed_machine" if exact_label and category in ("full_rainbow","full_machine") else
        "multiple_actual_machines" if len(installed)>1 and category in ("full_rainbow","full_machine") else
        "name_ambiguous_or_not_reported"
      ) if items else "raw_data_missing",
      "machine_version_explicitly_confirmed":not edition_ambiguous,
      "setting_proven":False,
    }

def validate_group_outputs(day,claims,raw_days):
    """All categories: verify exact numbers exist, and summarize observed G/diff.

    Does not equate output to high settings or turn absent citations into
    missing settings.
    """
    today=raw_days.get(day)
    results={}
    for category,group in claims.items():
        nums=group["reported_numbers"]
        items=[today[n] for n in nums if today is not None and n in today]
        details=[check_reported_group_machine(category,g,today)
                 for g in group["factual_number_groups"]] if today is not None else []
        results[category]={
          "source_cited_unique_seats":len(nums),
          "same_day_full_record_available":today is not None,
          "independently_located_seats":len(items),
          "unmatched_seats":sorted(set(nums)-set(r["number"] for r in items)),
          "strict_A_observed_seats":sum(r["games"]>=6000 and r["diff"]>=1500 for r in items),
          "positive_diff_observed_seats":sum(r["diff"]>0 for r in items),
          "negative_diff_observed_seats":sum(r["diff"]<0 for r in items),
          "reported_number_group_details":details,
          "contains_machine_name_conflict":any(
            g["name_match_status"]=="contradicts_claimed_machine" for g in details),
          "actual_settings_verified":False,
          "confidence":"verified_output_only" if len(items)==len(nums) and today is not None else "incomplete_or_no_raw_data",
        }
    return results

def compare(day,claims,raw_days,external_suika):
    today=raw_days.get(day)
    if today is None:
        return {"complete_day_available":False,"numbered_claims":0,
                "matches":0,"machine_alias_checks":[],"source_conflicts":[]}
    claimed=set()
    for cl in claims.values():claimed.update(cl["reported_numbers"])
    conflicts=[]
    matched=0
    machine_alias_checks=[]
    # Secondary recap rainbow vs another reporter's sourced public labels.
    local=set(external_suika.get(day,[]))
    rainbow=claims.get("full_rainbow",{})
    mentions=rainbow.get("reported_machine_tokens",[])
    # Direct compare AFTER number labels are parsed; labels are not proof of settings.
    for m in mentions:
        if m.startswith(("L","S")) and len(m)>2: m=m[1:]
        cm=canonical_machine(m)
        if cm in ("からくり","からくり2","SAOⅡ","青ブタ","東リベ","アズレン",
                  "ワタスタ","かぐや","防振り","ゾンサガ","ライズ","獣王"):
            if local and cm not in local:
                conflicts.append({"type":"two_publishers_disagree_on_full_rainbow_machine",
                                  "source_token":m,"canonical":cm,"other_publisher_labels":sorted(local)})
    for n in sorted(claimed):
        if n in today:matched+=1
    # Verify if a range labeled as one full-rainbow machine is coherent:
    # actual same-day machine membership must NOT be inferred from November 29.
    for n in rainbow.get("reported_numbers",[]):
        item=today.get(n)
        if item:
            machine_alias_checks.append({"seat":n,"actual_machine":canonical_machine(item["machine"]),
                                          "games":item["games"],"diff":item["diff"]})
    machines=sorted(set(x["actual_machine"] for x in machine_alias_checks))
    # A day can legitimately have multiple reported full-machine targets.
    # Only flag a single *printed number set* that spans two different
    # observed installed machines, never a category containing two targets.
    for group in rainbow.get("factual_number_groups",[]):
        nums=group["numbers"]
        installed=sorted(set(canonical_machine(today[n]["machine"]) for n in nums if n in today))
        if len(installed)>1 and len(nums)>=2:
            conflicts.append({
                "type":"one_claimed_full_rainbow_group_spans_multiple_actual_machines",
                "numbers":nums,"source_machine_tokens":group["machine_tokens"],
                "actual_machines":installed,
                "note":"Single reported group spans different actual names on the same date: check original source, range and layout."
            })
    return {"complete_day_available":True,
            "numbered_claims":len(claimed),"matches":matched,
            "unmatched_claimed_numbers":sorted(n for n in claimed if n not in today),
            "rainbow_numbers":rainbow.get("reported_numbers",[]),
            "rainbow_actual_machine_count":len(machines),
            "rainbow_actual_seat_checks":machine_alias_checks,
            "source_conflicts":conflicts}

def build(lines,raw,suika,manager_original=None):
    src=sections(lines)
    verified_posts={x["target_date"]:x for x in (manager_original or {}).get("posts",[])}
    mapped={r["date"]:[canonical_machine(x) for x in r["machine_labels"]] for r in suika["reports"]}
    days=[]
    for day in range(1,31):
        iso="2026-11-%02d"%day
        if day not in src:
            days.append({"date":iso,"secondary_recap_section_found":False,
                         "manager":{"exact_pre_event_post_verified":False},
                         "reported_categories":{},"raw_comparison":{"complete_day_available":iso in raw},
                         "missing":["daily_recap_section"],"eligible_for_confirmed_setting_training":False})
            continue
        section=src[day]
        mentions,report_present=report_lines(section["lines"])
        groups=normalize_claims(mentions,raw)
        # Distinguish headings with no published answer check from actual reports.
        # 11/24 and 11/30 have answer-check headings but no listed machine rows.
        answer_details_present=bool(groups)
        # Preserve a short list of unrecognized category labels for human QA.
        tail=sub(section["lines"],"〖晒し屋の答え合わせ〗")
        if "💭店長X考察" in tail:
            tail=tail[:tail.index("💭店長X考察")]
        unclassified_headings=[
            line[:65] for line in tail if line.startswith("✅")
            and category(line)=="unclassified"
        ]
        mgr=day_manager(section)
        verified=verified_posts.get(iso)
        if verified:
            post_date=verified["posted_at_jst"][:10]
            correct_prior_date=(datetime.fromisoformat(verified["posted_at_jst"]).date().isoformat()<iso)
            original_text_mirrored=bool(verified.get("author_status_and_text_mirrored"))
            # This is only an author-attributed mirror, not a direct X API fetch.
            # Manager's post concerns two shops and does not certify a target.
            mgr.update({
                "original_x_url":verified["status_url"],
                "original_posted_at_jst":verified["posted_at_jst"],
                "exact_pre_event_post_verified":bool(correct_prior_date and original_text_mirrored),
                "original_image_verified":False,
                "original_status_source":verified["mirror_url"],
                "original_source_class":"B_time_verified_author_mirror",
                "original_topic_short":verified["topic"],
                "original_post_is_store_specific":False,
                "original_x_api_checked":False,
                "manager_hint_usable_as_machine_score":False,
            })
        cmp=compare(iso,groups,raw,mapped)
        validation=validate_group_outputs(iso,groups,raw)
        daily_rainbow=mapped.get(iso,[])
        days.append({
            "date":iso,
            "secondary_recap_section_found":True,
            "source_heading_repeated":section.get("heading_repeated_in_source",False),
            "manager":mgr,
            "report_reproduced":report_present,
            "answer_check_has_listed_items":answer_details_present,
            "unclassified_report_headings":unclassified_headings[:20],
            "reported_categories":groups,
            "per_category_observed_output_checks":validation,
            "reported_all_rainbow_by_suika_publisher":daily_rainbow,
            "suika_report_available":iso in mapped,
            "raw_comparison":cmp,
            "publisher_post_date_verified":False,
            "reported_high_setting_proven":False,
            "eligible_for_confirmed_setting_training":False,
            "missing":(["original_manager_x_post_and_image","publisher_timestamp"]
                       +([] if answer_details_present else ["report_answer_check_items"])
                       +([] if cmp["complete_day_available"] else ["complete_daily_slot_results"]))
        })
    assert len(days)==30
    complete=sum(d["raw_comparison"].get("complete_day_available",False) for d in days)
    status={
      "days":30,
      "secondary_daily_sections":sum(d["secondary_recap_section_found"] for d in days),
      "secondary_report_days":sum(d.get("answer_check_has_listed_items",False) for d in days),
      "secondary_report_empty_placeholders":[d["date"] for d in days if d.get("report_reproduced") and not d.get("answer_check_has_listed_items")],
      "complete_raw_slot_days":complete,
      "manager_clue_sections":sum(d["manager"].get("manager_post_claimed",False) for d in days),
      "manager_primary_x_timestamp_verified":sum(d["manager"].get("exact_pre_event_post_verified",False) for d in days),
      "manager_original_by_independent_mirror_not_x_api":sum(d["manager"].get("exact_pre_event_post_verified",False) for d in days),
      "reported_suika_rainbow_days":sum(d.get("suika_report_available",False) for d in days),
      "category_days":dict(Counter(g for d in days for g in d["reported_categories"])),
      "days_with_any_conflicts":[d["date"] for d in days if d["raw_comparison"].get("source_conflicts")],
      "days_with_duplicate_source_headings":[d["date"] for d in days if d.get("source_heading_repeated")],
      "days_with_any_report_numbers":[d["date"] for d in days if any(
             x["reported_numbers"] for x in d["reported_categories"].values())],
      "reported_category_group_checks":sum(len(v["reported_number_group_details"])
                       for d in days for v in d.get("per_category_observed_output_checks",{}).values()),
      "source_groups_with_machine_name_conflicts":[
                       {"date":d["date"],"category":cat}
                       for d in days for cat,v in d.get("per_category_observed_output_checks",{}).items()
                       if v["contains_machine_name_conflict"]],
      "independently_confirmed_settings":0
    }
    return {
      "schema":1,
      "generated_at_jst":datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
      "store":"ピーアーク北千住SSS",
      "source_recap":URL,
      "source_recap_type":"third_party_late_edited_monthly_compilation_not_original_x",
      "original_manager_registry":"public/reference/manager_x_original_links_2026_11.json",
      "manager_source_caveat":"Original X status IDs and publication timestamps traced through a third-party mirrored author post, original X API/media unavailable; not SSS-only.",
      "manager_account":"https://x.com/KITASENJYUAREA",
      "manager_account_scope":"AREA: shared two stores; manager posts not SSS exclusive",
      "suika_report_source":"public/reference/suika_rainbow_2026_11.json",
      "strict_A_definition":"games>=6000 and diff>=1500, does not prove setting",
      "coverage":status,"days":days,
      "safety":{
         "no_training_on_posthoc_manager_interpretation":True,
         "no_training_on_unverified_original_post_timestamps":True,
         "negative_class_from_absent_report":"forbidden",
         "after_event_rainbow_not_certified_setting":True,
         "reporting_is_not_exhaustive_of_settings":True,
         "machine_association_uses_same_date_actual_inventory_only":True,
         "raw_source_text_copied":False,
         "no_bypass_of_robots":True,
       }
    }

def main():
    text=fetch_recap()
    raw=complete_daily_records()
    suika=read("public/reference/suika_rainbow_2026_11.json")
    original=read("public/reference/manager_x_original_links_2026_11.json")
    doc=build(text,raw,suika,original)
    if doc["coverage"]["secondary_daily_sections"]<28:
        print("EXTRACTION_DIAGNOSTIC",json.dumps({
          "line_count":len(text),
          "first_lines":[repr(t[:65]) for t in text[:22]],
          "candidate_heads":[{"i":i,"line":repr(t[:100])}
              for i,t in enumerate(text) if "日" in t and ("1日" in t or "2日" in t)][:20],
          "manager_markers":[{"i":i,"line":repr(t[:70])}
              for i,t in enumerate(text) if "示唆ポスト" in t][:8],
        },ensure_ascii=False))
        raise RuntimeError("recap extraction insufficient: "+str(doc["coverage"]))
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("NOVEMBER_SOURCE_LEDGER",json.dumps(doc["coverage"],ensure_ascii=False))
    for d in doc["days"]:
        if d["raw_comparison"].get("source_conflicts"):
            print("CONFLICT",d["date"],json.dumps(d["raw_comparison"]["source_conflicts"],ensure_ascii=False))

if __name__=="__main__": main()
