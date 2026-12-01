// Node-only browser syntax and public-contract test for X source research.
const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
for(const file of ['public/x-rotation-history.html','public/rotation-forecast.html']){
 const html=fs.readFileSync(file,'utf8');
 const scripts=[...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi)];
 assert(scripts.length>0,file+' must contain running browser code');
 for(const [i,tag] of scripts.entries()){
  new vm.Script(tag[1],{filename:file+':script'+i});
 }
 assert(/\.json/.test(html),'data-driven, not hard-coded chart');
}
const report=JSON.parse(fs.readFileSync('public/x_rotation_program_results.json','utf8'));
const evidence=JSON.parse(fs.readFileSync('public/reference/x_rotation_announcements_2026.json','utf8'));
assert(report.historical_days.length>=25);
assert(evidence.periods.some(x=>x.start==='2026-11-30'&&x.end==='2026-12-06'));
assert(evidence.periods.some(x=>x.start==='2026-11-09'&&x.name==='七珍万宝7Days'));
assert(report.historical_days.every(d=>d.ranking_is_live_validated===false));
const top=JSON.parse(fs.readFileSync('public/reference/x_top10_outcome_2026_11_30.json','utf8'));
assert(top.result_date==='2026-11-30');
assert(top.post_date==='2026-12-01','post-event selected results must be published on a later day');
assert(top.results.length===10);
assert(top.results.filter(x=>x.announced_group_ids.length>0).length===4);
assert(top.game_count_field.includes('累計スタート'));

const november=JSON.parse(fs.readFileSync('public/reference/november_2026_report_ledger.json','utf8'));
const novHtml=fs.readFileSync('public/x-rotation-history.html','utf8');
for(const id of ['nov-coverage','nov-day','nov-status','nov-manager','nov-reports','nov-alerts']){
 assert(novHtml.includes('id="'+id+'"'),id+' missing from manager clue UI');
}
assert(novHtml.includes('reference/november_2026_report_ledger.json'));
assert(november.days.length===30);
assert(november.coverage.secondary_daily_sections===30);
assert(november.coverage.manager_clue_sections===30);
assert(november.coverage.manager_primary_x_timestamp_verified===14);
assert(november.days.filter(x=>x.manager.exact_pre_event_post_verified).length===14);
assert(november.days.filter(x=>x.manager.exact_pre_event_post_verified).every(x=>x.manager.original_x_api_checked===false));
assert(november.coverage.secondary_report_days===28);
assert(november.coverage.secondary_report_empty_placeholders.includes('2026-11-24'));
assert(november.coverage.secondary_report_empty_placeholders.includes('2026-11-30'));
assert(november.coverage.days_with_any_conflicts.includes('2026-11-01'));
assert(november.days.every(x=>!x.eligible_for_confirmed_setting_training));
assert(november.days.some(x=>x.date==='2026-11-29'&&x.reported_categories.full_rainbow.reported_numbers.includes(119)));
assert(november.days.find(x=>x.date==='2026-11-30').manager.exact_pre_event_post_verified===true);
assert(november.days.find(x=>x.date==='2026-11-30').manager.original_image_verified===false);
const followup=JSON.parse(fs.readFileSync('public/november_followup_results.json','utf8'));
assert(novHtml.includes('november_followup_results.json'),'follow-up verification must render in date UI');
assert(novHtml.includes('id="nov-followup"'),'individual November follow-up section missing');
assert(followup.summary.machine_name_conflicts_confirmed===1);
assert(followup.summary.post_event_report_groups_payout_correlated===3);
assert(followup.summary.manager_author_status_mirrors_with_precise_pregame_time===14);
assert(followup.summary.new_setting_labels_confirmed===0);
assert(followup.checks.find(x=>x.date==='2026-11-30').complete_full_venue_day===false);
console.log('PASS X announcement dashboard browser JS, date-gated source data and program research contract');
