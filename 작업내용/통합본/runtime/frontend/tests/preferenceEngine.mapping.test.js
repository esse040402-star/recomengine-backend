import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {fileURLToPath} from 'node:url';
import {dirname,resolve} from 'node:path';
import {isExcluded,sentimentWeight,setFeedbackChoice,toggleFeedback} from '../src/services/feedbackService.js';

const here=dirname(fileURLToPath(import.meta.url));
const root=resolve(here,'..');
const source=readFileSync(resolve(root,'src/services/preferenceEngine.js'),'utf8').replace(/^import .*$/gm,'').replace('export default','globalThis.E=');
const SURVEY=JSON.parse(readFileSync(resolve(root,'../data/survey_v3.json')));
const CATALOG=JSON.parse(readFileSync(resolve(root,'src/data/generated/catalog.json')));
const ctx={SURVEY,CATALOG,isExcluded,sentimentWeight};runInNewContext(source,ctx);const engine=ctx.E;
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

test('실제 DB 메타데이터의 근거로 복수 목적과 제외 조건을 반영한다',()=>{
 const base={platforms:['pc'],genres:['adventure'],risks:[],social:['solo'],visuals:['real'],classification:'db-derived',axisCoverage:[true,true,true,true,true,true],axes:[50,50,95,90,75,15]};
 const games=Array.from({length:12},(_,i)=>({...base,id:`story-${i}`,traits:['story rich','open world'],canonicalGenres:['adventure'],axes:[50,50,95-i,90-i,75,15]}));
 games.push({...base,id:'unknown',traits:[],axisCoverage:Array(6).fill(false),axes:Array(6).fill(50),social:[],visuals:[]},{...base,id:'simulation',canonicalGenres:['simulation'],traits:['story rich','sandbox']},{...base,id:'wrong-device',platforms:['console'],traits:['story rich','open world']},{...base,id:'hidden',traits:['story rich','open world']});
 const answers={q1:['0'],q2:['2'],q3:['2','3'],q4:['0'],q5:['1'],q6:['5'],q7:['0']};
 try{
  engine.setRecommendationCatalog(games);
  const r=engine.report({track:'gamer',quick:{completed:true,schema:3,answers},feedback:{hidden:{hidden:true}}});
  assert.equal(r.prefs.purpose.length,2);
  assert.ok(r.recommendations.slice(0,10).every(g=>g.id.startsWith('story-')&&g.fit>=70));
  assert.ok(r.recommendations.find(g=>g.id==='unknown')?.fit<70 || !r.recommendations.some(g=>g.id==='unknown'));
  assert.ok(!r.recommendations.some(g=>['wrong-device','hidden'].includes(g.id)));
  assert.ok(r.recommendations[0].fit>r.recommendations.find(g=>g.id==='simulation').fit);
 }finally{engine.setRecommendationCatalog(null);}
});


test('AI 서버 계산은 메인 추천에 반영되며 제외 조건과 기존 프로필을 보존한다',()=>{
 const g={platforms:['pc'],genres:['adventure'],risks:[],social:['solo'],visuals:['real'],classification:'db-derived',axisCoverage:Array(6).fill(true),axes:[65,65,80,90,75,15]};
 const a={...g,id:'a',app:111},b={...g,id:'b',app:222},excluded={...g,id:'c',app:333};
 const state={track:'gamer',quick:{completed:true,schema:3,answers:{q1:['0'],q2:['2'],q3:['2','3'],q4:['0'],q5:['1'],q6:['5'],q7:['0']}},feedback:{c:{hidden:true}}};
 try{
  engine.setRecommendationCatalog([a,b,excluded]);
  const before=engine.report(state);
  const questions=Array.from({length:24},(_,i)=>({id:'d'+i,field:'topic',title:'질문',options:[{id:'0',label:'선호'}]}));
  const result=engine.report({...state,deep:{completed:true,source:'ollama',questions,answers:Object.fromEntries(questions.map(q=>[q.id,['0']])),analysis:{adjustments:{111:-20,222:20,333:25},weights:[]}}});
  assert.equal(result.recommendations[0].id,'b');
  assert.equal(result.recommendations.find(x=>x.id==='b').dynamicAdjustment,20);
  assert.equal(result.count,before.count+24);
  assert.deepEqual(Array.from(result.axes),Array.from(before.axes));
  assert.ok(!result.recommendations.some(x=>x.id==='c'));
 }finally{engine.setRecommendationCatalog(null);}
});


test('피드백 가중치와 플레이 이력이 실제 추천 후보에 적용된다',()=>{
 const base={platforms:['pc'],genres:['adventure'],risks:[],social:['solo'],visuals:['real'],classification:'db-derived',axisCoverage:Array(6).fill(true),axes:[65,65,80,90,75,15]};
 const games=[{...base,id:'played'},{...base,id:'hidden'},{...base,id:'similar'},{...base,id:'different',genres:['strategy'],axes:[5,5,5,5,5,95]}];
 try{
  engine.setRecommendationCatalog(games);
  const feedback={played:toggleFeedback(setFeedbackChoice({},'great_fit'),'played'),hidden:setFeedbackChoice({},'exclude')};
  const r=engine.report({track:'gamer',feedback});
  assert.ok(!r.recommendations.some(g=>g.id==='played'||g.id==='hidden'));
  assert.ok(r.recommendations.find(g=>g.id==='similar').feedbackAdjustment>0);
  assert.equal(r.recommendations.find(g=>g.id==='different').feedbackAdjustment,0);
 }finally{engine.setRecommendationCatalog(null);}
});
