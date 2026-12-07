import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeGenerated,fetchDynamicSurvey,scoreDynamicSurvey} from '../src/services/dynamicSurvey.js';

const make=n=>({source:'ollama',survey_id:'qa',token:'signed',question_count:n,questions:Array.from({length:n},(_,i)=>({id:'d'+i,topic:'topic'+i,title:'질문 '+i,max:2,options:[{id:'0',label:'선호',weights:[{field:'axis',value:'emotion',score:3}]},{id:'1',label:'비선호',weights:[{field:'axis',value:'emotion',score:-3}]},{id:'2',label:'중립',exclusive:true,weights:[]}]}))});
test('가변 문항과 중립 선택지 처리',()=>{
 for(const n of [20,24,30]){
   const s=normalizeGenerated(make(n));assert.equal(s.questions.length,n);assert.equal(s.questions[0].options[2].prefs.none,true);assert.equal(s.questions[0].field,'topic0');
 }
 for(const n of [19,31])assert.throws(()=>normalizeGenerated(make(n)));
});
test('생성 및 가중치 요청은 실제 서버 API를 사용',async()=>{
 const old=globalThis.fetch;
 try{
  globalThis.fetch=async(path,opt)=>{assert.equal(path,'/api/survey/dynamic/generate');assert.equal(opt.credentials,'include');assert.deepEqual(JSON.parse(opt.body),{track:'gamer',answers:{q1:['0']},request:'스토리'});return Response.json(make(24));};
  const s=await fetchDynamicSurvey('gamer',{q1:['0']},'스토리');
  const answers=Object.fromEntries(s.questions.map(q=>[q.id,['0']]));
  globalThis.fetch=async(path,opt)=>{assert.equal(path,'/api/survey/dynamic/score');assert.deepEqual(JSON.parse(opt.body),{token:'signed',answers,weights_only:true});return Response.json({survey_id:'qa',weights:[],adjustments:{123:20}});};
  const r=await scoreDynamicSurvey(s,answers);assert.equal(r.adjustments['123'],20);
  globalThis.fetch=async()=>Response.json({survey_id:'wrong',weights:[],adjustments:{}});
  await assert.rejects(()=>scoreDynamicSurvey(s,answers));
 }finally{globalThis.fetch=old;}
});
