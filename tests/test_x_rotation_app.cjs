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
console.log('PASS X announcement dashboard browser JS, date-gated source data and program research contract');
