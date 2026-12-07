import {request} from '../services/transport.js';

export function guidedActions(c) {
  const set = guidedChat => c.setUI({guidedChat});
  const send = async (mode, value) => {
    const field = c.fields.current['recommendation-input'];
    const message = (value ?? field?.value ?? '').trim();
    if (c.aiBusyRef.current) return;
    const history = c.guidedChat?.mode === mode ? c.guidedChat.history : [];
    if (!message) { set({mode, history}); field?.focus(); return; }
    const epoch = ++c.requestEpoch.current;
    c.aiBusyRef.current = true;
    set({mode, history, pending:message});
    if (field) field.value='';
    try {
      const profile = mode==='profile' ? c.report().evidence.slice(-35).map(e=>[e.question,e.answer]) : null;
      const {reply} = await request('/api/ai/conversation', {method:'POST',timeout:135000,body:{
        message, history:history.slice(-12), mode, profile_context:profile ? {answers:profile} : null
      }});
      if (!reply?.trim()) throw Error('AI 응답이 비어 있어요.');
      if(epoch===c.requestEpoch.current)set({mode,history:[...history,{role:'user',content:message},{role:'assistant',content:reply}]});
    } catch(e) {
      if(epoch===c.requestEpoch.current)set({mode,history,failed:message,error:e.message});
    } finally { c.aiBusyRef.current=false; }
  };
  return {
    'guided-mode':({value})=>send(value==='profile'?'profile':'conversation'),
    'chat-send':()=>send(c.guidedChat?.mode||'conversation'),
    'guided-retry':()=>send(c.guidedChat.mode,c.guidedChat.failed),
    'guided-reset':()=>{c.requestEpoch.current++;set(null)}
  };
}
