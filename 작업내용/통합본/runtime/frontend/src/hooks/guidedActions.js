import E from '../services/preferenceEngine';
import {initialState} from '../state/appReducer';
import {generateSurvey} from '../services/recommendationService';
import {scoreDynamicSurvey} from '../services/dynamicSurvey.js';
import {chooseOption} from './surveyActions';
export function guidedActions(c){
 const set=guidedChat=>c.setUI({guidedChat});
 const generate=async chat=>{
   if(c.aiBusyRef.current)return;
   c.aiBusyRef.current=true;set({...chat,stage:'generating',error:null});
   const epoch=++c.requestEpoch.current;
   try{
     const generated=await generateSurvey(chat.session,chat.request,{includeProfileContext:chat.mode==='profile'});
     if(epoch!==c.requestEpoch.current)return;
     set({...chat,...generated,stage:'deep',index:0,answers:{}});
   }catch(error){if(epoch===c.requestEpoch.current)set({...chat,stage:'error',error:error.message});}
   finally{c.aiBusyRef.current=false;}
 };
 return {
 'guided-mode':({value})=>{if(c.aiBusyRef.current)return;const chat={mode:value,stage:value==='fresh'||!c.state.quick?.completed?'track':'generating',session:structuredClone(value==='fresh'?initialState:c.state),index:0,answers:{},request:c.fields.current['recommendation-input']?.value||''};if(chat.stage==='generating')generate(chat);else set(chat);},
 'guided-track':({value})=>set({...c.guidedChat,session:{...c.guidedChat.session,track:value},stage:'quick',index:0,answers:{}}),
 'guided-answer':({value})=>{const chat=c.guidedChat;if(!['quick','deep'].includes(chat?.stage))return;const qs=chat.stage==='quick'?E.quickQuestions(chat.session.track):chat.questions;set({...chat,answers:chooseOption(qs[chat.index],chat.answers,value)});},
 'guided-next':async()=>{
   const chat=c.guidedChat;if(!['quick','deep'].includes(chat?.stage)||c.aiBusyRef.current)return;
   const qs=chat.stage==='quick'?E.quickQuestions(chat.session.track):chat.questions;
   if(!chat.answers[qs[chat.index].id]?.length)return;
   if(chat.index<qs.length-1){set({...chat,index:chat.index+1});return;}
   if(!E.validAnswers(qs,chat.answers))return;
   const result={runId:crypto.randomUUID(),origin:'CHAT',chatMode:chat.mode,track:chat.session.track,completed:true,questions:qs,answers:chat.answers,source:chat.source,completedAt:new Date().toISOString()};
   if(chat.stage==='quick'){generate({...chat,session:{...chat.session,quick:{...result,schema:3}}});return;}
   c.aiBusyRef.current=true;set({...chat,stage:'scoring'});const epoch=++c.requestEpoch.current;
   try{
     const analysis=await scoreDynamicSurvey(chat,chat.answers);
     if(epoch!==c.requestEpoch.current)return;
     set({...chat,session:{...chat.session,deep:{...result,analysis,surveyId:chat.surveyId}},stage:'result'});
   }catch(error){if(epoch===c.requestEpoch.current){set({...chat,stage:'deep'});c.toast(error.message);}}
   finally{c.aiBusyRef.current=false;}
 },
 'guided-retry':()=>generate(c.guidedChat),
 'guided-prev':()=>set({...c.guidedChat,index:Math.max(0,c.guidedChat.index-1)}),
 'guided-reset':()=>{c.requestEpoch.current++;set(null)},
 'guided-pause':()=>set({...c.guidedChat,paused:true}), 'guided-resume':()=>set({...c.guidedChat,paused:false}),
 'guided-save':()=>c.showDialog('guided-save'),
 'guided-confirm-save':()=>{const chat=c.guidedChat;if(chat?.stage!=='result')return;const drafts={...c.state.drafts};delete drafts.deep;c.patch({track:chat.session.track,quick:chat.session.quick,deep:chat.session.deep,drafts,...(chat.mode==='fresh'?{filters:{}}:{})});c.closeDialog();c.toast('이번 답변을 추천 기준에 반영했어요.');}
 };
}
