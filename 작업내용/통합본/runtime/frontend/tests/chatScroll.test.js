import test from 'node:test';
import assert from 'node:assert/strict';
import {handleChatWheel} from '../src/utils/chatScroll.js';

function fixture({inside=true,top=100,height=800,viewport=300,delta=40,mode=0,ctrl=false,cancelable=true}={}) {
  const thread={scrollTop:top,scrollHeight:height,clientHeight:viewport};
  let prevented=false;
  const chat={querySelector(selector){assert.equal(selector,'.natural-chat-thread');return thread;}};
  const event={target:{closest(selector){assert.equal(selector,'.natural-chat');return inside?chat:null;}},
    deltaY:delta,deltaMode:mode,ctrlKey:ctrl,cancelable,preventDefault(){prevented=true;}};
  return {thread,event,prevented:()=>prevented};
}
test('wheel over chat content or its header scrolls only the chat',()=>{
  const f=fixture();
  assert.equal(handleChatWheel(f.event),true);
  assert.equal(f.thread.scrollTop,140);
  assert.equal(f.prevented(),true);
});
test('chat wheel remains captured at the top and bottom boundaries',()=>{
  for(const [top,delta,expected] of [[490,100,500],[500,100,500],[10,-100,0],[0,-100,0]]){
    const f=fixture({top,delta});
    assert.equal(handleChatWheel(f.event),true);
    assert.equal(f.thread.scrollTop,expected);
    assert.equal(f.prevented(),true);
  }
});
test('short chat never forwards wheel input to the home page',()=>{
  const f=fixture({top:0,height:100,delta:150});
  assert.equal(handleChatWheel(f.event),true);
  assert.equal(f.thread.scrollTop,0);
  assert.equal(f.prevented(),true);
});
test('normal page scroll and browser zoom are unaffected',()=>{
  for(const f of [fixture({inside:false}),fixture({ctrl:true})]){
    assert.equal(handleChatWheel(f.event),false);
    assert.equal(f.thread.scrollTop,100);
    assert.equal(f.prevented(),false);
  }
});
test('line and page wheel units are normalized',()=>{
  for(const [mode,delta,expected] of [[1,2,132],[2,1,400]]){
    const f=fixture({mode,delta});
    assert.equal(handleChatWheel(f.event),true);
    assert.equal(f.thread.scrollTop,expected);
  }
});
test('noncancelable wheel skips manual movement to avoid double scrolling',()=>{
  const f=fixture({cancelable:false});
  assert.equal(handleChatWheel(f.event),true);
  assert.equal(f.thread.scrollTop,100);
  assert.equal(f.prevented(),false);
});
