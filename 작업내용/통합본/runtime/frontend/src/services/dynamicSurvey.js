import {request,apiEnabled} from './transport.js';

export function normalizeGenerated(data) {
  if(data?.source!=='ollama'||!data.token||!Array.isArray(data.questions)||data.questions.length<20||data.questions.length>30||data.question_count!==data.questions.length)throw Error('AI 설문 응답 형식을 확인하지 못했어요.');
  const ids=new Set();
  const questions=data.questions.map(q=>{
    if(typeof q.id!=='string'||ids.has(q.id)||typeof q.title!=='string'||![1,2].includes(q.max)||!Array.isArray(q.options)||q.options.length<3)throw Error('AI 문항 형식이 올바르지 않아요.');
    ids.add(q.id);
    return {...q,field:q.topic,options:q.options.map(o=>({...o,values:{},prefs:o.exclusive?{none:true}:{}}))};
  });
  return {source:'ollama',questions,token:data.token,surveyId:data.survey_id};
}
export async function fetchDynamicSurvey(track,answers,requestText='',signal) {
  if(!apiEnabled)throw Error('AI 서버 연결이 비활성화되어 있어요.');
  return normalizeGenerated(await request('/api/survey/dynamic/generate',{method:'POST',body:{track,answers,request:requestText.slice(0,300)},timeout:320000,signal}));
}
export async function scoreDynamicSurvey(survey,answers,signal) {
  if(!survey.token)throw Error('AI 설문 정보가 없어요. 새 설문을 생성해 주세요.');
  const result=await request('/api/survey/dynamic/score',{method:'POST',body:{token:survey.token,answers,weights_only:true},timeout:45000,signal});
  if(result?.survey_id!==survey.surveyId||!Array.isArray(result.weights)||!result.adjustments||typeof result.adjustments!=='object')throw Error('AI 분석 결과를 확인하지 못했어요.');
  return {weights:result.weights,adjustments:result.adjustments,surveyId:result.survey_id};
}
