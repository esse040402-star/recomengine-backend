import test from 'node:test';
import assert from 'node:assert/strict';
import {guidedActions} from '../src/hooks/guidedActions.js';

test('free chat uses natural conversation API, keeps cards and passes original response',async()=>{
  const priorFetch=globalThis.fetch;
  let ui=null, sent=[];
  const field={value:'오픈월드 게임 5개 추천해줘',focus(){}};
  const ctx={fields:{current:{'recommendation-input':field}},aiBusyRef:{current:false},requestEpoch:{current:0},
    setUI({guidedChat}){ui=guidedChat;ctx.guidedChat=guidedChat;},
    report(){throw Error('conversation must not read profile');}};
  try{
    globalThis.fetch=async(path,opt)=>{
      assert.equal(path,'/api/ai/conversation');
      sent.push(JSON.parse(opt.body));
      return Response.json({ready:true,reply:'**Example** 추천합니다',results:[{game:{id:'steam-1',title:'Example'},reason:'설명'}]});
    };
    await guidedActions(ctx)['guided-mode']({value:'fresh'});
    assert.equal(ui.history[1].results[0].game.title,'Example');
    assert.equal(sent[0].profile_context,null);
    field.value='그 게임은 빼줘';
    await guidedActions(ctx)['chat-send']();
    assert.equal(sent[1].history[1].content,'**Example** 추천합니다');
    globalThis.fetch=async()=>Response.json({ready:false,reply:'공략 설명',results:[]});
    field.value='초보 팁 알려줘';
    await guidedActions(ctx)['chat-send']();
    assert.deepEqual(ui.history.at(-1).results,[]);
  }finally{globalThis.fetch=priorFetch;}
});

test('profile mode sends actual axes and preferences without starting a survey',async()=>{
  const priorFetch=globalThis.fetch;
  let payload;
  const ctx={fields:{current:{'recommendation-input':{value:'추천해줘'}}},aiBusyRef:{current:false},
    requestEpoch:{current:0},setUI(){},report:()=>({axes:[1,2,3,4,5,6],prefs:{platforms:['pc']},evidence:[]})};
  try{
    globalThis.fetch=async(path,opt)=>{payload=JSON.parse(opt.body);return Response.json({reply:'추천',results:[]});};
    await guidedActions(ctx)['guided-mode']({value:'profile'});
    assert.equal(payload.mode,'profile');
    assert.deepEqual(payload.profile_context.axes,[1,2,3,4,5,6]);
    assert.deepEqual(payload.profile_context.prefs,{platforms:['pc']});
  }finally{globalThis.fetch=priorFetch;}
});


test('enter before choosing a recommendation mode preserves input and blocks AI request',async()=>{
  const previous=globalThis.fetch;
  const field={value:'평가 좋은 게임 추천',focus(){}};
  const calls=[];
  let ui={guidedChat:null};
  const ctx={fields:{current:{'recommendation-input':field}},aiBusyRef:{current:false},requestEpoch:{current:0},
    setUI(patch){ui={...ui,...patch};ctx.guidedChat=ui.guidedChat;},
    report(){throw Error('unexpected profile access');}};
  try{
    globalThis.fetch=async(path,opt)=>{calls.push(JSON.parse(opt.body));return Response.json({reply:'추천',results:[]});};
    await guidedActions(ctx)['chat-send']();
    assert.equal(calls.length,0);
    assert.equal(ui.chatModeRequired,true);
    assert.equal(field.value,'평가 좋은 게임 추천');
    assert.equal(ui.guidedChat,null);
    await guidedActions(ctx)['guided-mode']({value:'fresh'});
    assert.equal(calls.length,1);
    assert.equal(calls[0].message,'평가 좋은 게임 추천');
    assert.equal(calls[0].mode,'conversation');
    assert.equal(ui.chatModeRequired,false);
    assert.equal(field.value,'');
    guidedActions(ctx)['guided-reset']();
    field.value='새 질문';
    await guidedActions(ctx)['chat-send']();
    assert.equal(calls.length,1);
    assert.equal(ui.chatModeRequired,true);
  }finally{globalThis.fetch=previous;}
});

test('mode can be chosen before typing, without sending an empty message',async()=>{
  const previous=globalThis.fetch;
  let state={guidedChat:null};
  const field={value:'',focus(){}};
  const ctx={fields:{current:{'recommendation-input':field}},aiBusyRef:{current:false},requestEpoch:{current:0},
    setUI(patch){state={...state,...patch};ctx.guidedChat=state.guidedChat;},report:()=>({evidence:[]})};
  try{
    let count=0;
    globalThis.fetch=async()=>{count++;return Response.json({reply:'답변',results:[]});};
    await guidedActions(ctx)['guided-mode']({value:'profile'});
    assert.equal(state.guidedChat.mode,'profile');
    assert.equal(count,0);
    field.value='추천';
    await guidedActions(ctx)['chat-send']();
    assert.equal(count,1);
  }finally{globalThis.fetch=previous;}
});
