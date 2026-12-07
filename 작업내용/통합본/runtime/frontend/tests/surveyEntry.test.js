import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const src=path=>readFileSync(new URL('../src/'+path,import.meta.url),'utf8');
test('quick result has only the home continuation and retains five recommendations',()=>{
  const page=src('pages/ResultPage.jsx');
  assert.match(page,/slice\(0,5\)/);
  assert.match(page,/메인화면으로 이동/);
  assert.doesNotMatch(page,/deep-intro|data-kind="preference"/);
});
test('AI survey entry is only on the player profile, not home or quick result',()=>{
  const home=src('pages/HomePage.jsx'),profile=src('pages/ProfilePage.jsx');
  assert.doesNotMatch(home,/deep-intro|drafts\.deep/);
  for(const label of ['AI 생성 설문 시작','AI 생성 설문 이어서 진행','AI 생성 설문 다시 진행'])assert.ok(profile.includes(label));
  assert.match(profile,/data-kind="preference"/);
  assert.match(profile,/data-kind="deep"/);
  assert.match(src('pages/DeepIntroPage.jsx'),/개인 페이지로 돌아가기','profile'/);
});
