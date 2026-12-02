import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {fileURLToPath} from 'node:url';
import {dirname,resolve} from 'node:path';

const here=dirname(fileURLToPath(import.meta.url));
const root=resolve(here,'..');
const source=readFileSync(resolve(root,'src/services/preferenceEngine.js'),'utf8').replace(/^import .*$/gm,'').replace('export default','globalThis.E=');
const SURVEY=JSON.parse(readFileSync(resolve(root,'../data/survey_v3.json')));
const CATALOG=JSON.parse(readFileSync(resolve(root,'src/data/generated/catalog.json')));
const ctx={SURVEY,CATALOG};runInNewContext(source,ctx);const engine=ctx.E;
test('두 온보딩 경로는 같은 개인취향 30문항으로 이어진다',()=>{
 assert.deepEqual(engine.profileQuestions('gamer'),engine.profileQuestions('nongamer'));
 assert.equal(engine.profileQuestions().length,30);
 for(const t of ['gamer','nongamer']){
  const qs=engine.quickQuestions(t),answers={q1:['0'],q4:['0','1'],q7:['0','2']};
  assert.equal(qs.length,7);
  const r=engine.report({track:t,quick:{completed:true,questions:qs,answers}});
  assert.deepEqual(Array.from(r.prefs.social),['solo','coop']);
  assert.deepEqual(Array.from(r.prefs.visual),['realistic','pixel']);
  assert.deepEqual(JSON.parse(JSON.stringify(engine.inheritedProfile({questions:qs,answers},t))),{p1:['0'],p5:['0','2']});
 }
});
test('공통 설문의 제한·배타 선택과 모든 답변의 기록',()=>{
 const qs=engine.profileQuestions();
 for(const q of qs)for(const o of q.options){
   assert.ok(engine.validAnswers([q],{[q.id]:[o.id]}));
   const r=engine.report({track:'nongamer',preference:{completed:true,questions:[q],answers:{[q.id]:[o.id]}}});
   assert.equal(r.evidence[0].answer,o.label);
 }
 for(const n of [3,7,9,10,13,15,19,20,21])assert.equal(qs[n-1].max,2);
 for(const n of [8,11,12,23,25,26,28,30]){
  const q=qs[n-1];assert.ok(engine.validAnswers([q],{[q.id]:['0','1']}));
  assert.equal(engine.validAnswers([q],{[q.id]:['0',q.options.at(-1).id]}),false);
 }
});
test('DB catalog replaces profile candidates, including an empty database',()=>{
 const src={...CATALOG[0],id:'steam-987654321',title:'DB only'};
 try{
  engine.setRecommendationCatalog([src]);
  const p=engine.report({track:'gamer'});
  assert.deepEqual(Array.from(p.recommendations,r=>r.id),[src.id]);
  engine.setRecommendationCatalog([]);
  assert.equal(engine.report({track:'gamer'}).recommendations.length,0);
 }finally{engine.setRecommendationCatalog(null);}
});
