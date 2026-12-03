import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveRoute} from '../src/utils/routes.js';
import {readSignupCallback} from '../src/services/signupConfirmation.js';

test('인증 코드가 있을 때만 서버 교환을 시작하고 오류는 성공으로 처리하지 않는다',()=>{
  assert.deepEqual(readSignupCallback({search:'?code=abc',hash:''}),{code:'abc'});
  assert.ok(readSignupCallback({search:'',hash:'#error_code=otp_expired'}).error);
  assert.ok(readSignupCallback({search:'?code=abc&error_code=otp_expired',hash:''}).error);
  assert.ok(readSignupCallback({search:'',hash:'#access_token=old'}).error);
  assert.equal(readSignupCallback({search:'?utm_source=chatgpt',hash:'#/welcome'}),null);
});
const member = {user:{id:'a'},gameExists:()=>true,firstGame:'g'};
test('로그인만으로 첫 7문항 완료를 우회할 수 없다',()=>{
  const data={...member,state:{quick:null,drafts:{}}};
  for(const route of ['welcome','home','profile','game/g','rankings','report','survey/deep','survey/quick']) assert.equal(resolveRoute(route,data),'track-select');
  assert.equal(resolveRoute('track-select',data),'track-select');
});
test('저장된 첫 7문항 초안은 재로그인 후 이어서 진행한다',()=>{
  const data={...member,state:{track:'gamer',quick:null,drafts:{quick:{index:3}}}};
  assert.equal(resolveRoute('welcome',data),'survey/quick');
  assert.equal(resolveRoute('home',data),'survey/quick');
  assert.equal(resolveRoute('survey/quick',data),'survey/quick');
});
test('첫 설문을 완료한 계정은 기존처럼 메인으로 진입한다',()=>{
  const data={...member,state:{quick:{completed:true},drafts:{}}};
  assert.equal(resolveRoute('welcome',data),'home');
  assert.equal(resolveRoute('home',data),'home');
  assert.equal(resolveRoute('survey/quick',data),'result');
});
