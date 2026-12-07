import {request} from '../services/transport.js';

export function guidedActions(c) {
  const set = guidedChat => c.setUI({guidedChat,chatModeRequired:false});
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
      const report = mode==='profile' ? c.report() : null;
      const profile = report ? {title:report.title,axes:report.axes,prefs:report.prefs,answers:(report.evidence||[]).slice(-35).map(e=>[e.question,e.answer])} : null;
      const contextHistory = history.slice(-12).map(m=>({
        role:m.role,content:m.content
      }));
      const {reply, results} = await request('/api/ai/conversation', {method:'POST',timeout:150000,body:{
        message, history:contextHistory, mode, profile_context:profile
      }});
      if (!reply?.trim()) throw Error('AI 응답이 비어 있어요.');
      const cards = Array.isArray(results) ? results.filter(r=>r?.game?.id && r.game.title) : [];
      if(epoch===c.requestEpoch.current)set({mode,history:[...history,{role:'user',content:message},{role:'assistant',content:reply,results:cards}]});
    } catch(e) {
      if(epoch===c.requestEpoch.current)set({mode,history,failed:message,error:e.message});
    } finally { c.aiBusyRef.current=false; }
  };
  return {
    'guided-mode':({value})=>send(value==='profile'?'profile':'conversation'),
    'chat-send':()=>{
      const mode=c.guidedChat?.mode;
      if(!mode){
        if(c.fields.current['recommendation-input']?.value?.trim()){
          c.setUI({chatModeRequired:true});
        }
        return;
      }
      return send(mode);
    },
    'guided-retry':()=>send(c.guidedChat.mode,c.guidedChat.failed),
    'guided-reset':()=>{c.requestEpoch.current++;set(null)}
  };
}
