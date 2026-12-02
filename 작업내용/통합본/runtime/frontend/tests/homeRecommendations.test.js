import test from 'node:test';
import assert from 'node:assert/strict';
import {selectHomeRecommendations} from '../src/services/homeRecommendations.js';

test('1343개 후보가 있어도 높은 가중치 상위 10개만 표시한다',()=>{
  const candidates=Array.from({length:1343},(_,i)=>({id:`game-${i}`,fit:i<10?99-i:50})).reverse();
  const before=candidates.map(g=>g.id);
  assert.deepEqual(selectHomeRecommendations({count:7,recommendations:candidates}).map(g=>g.id),Array.from({length:10},(_,i)=>`game-${i}`));
  assert.deepEqual(candidates.map(g=>g.id),before);
});
test('낮은 적합도 게임으로 부족한 추천을 채우지 않고 중복을 제거한다',()=>{
  const a={id:'a',fit:91};
  assert.deepEqual(selectHomeRecommendations({count:7,recommendations:[a,a,{id:'b',fit:70},{id:'c',fit:69.9},{id:'d',fit:NaN}]}).map(g=>g.id),['a','b']);
  assert.deepEqual(selectHomeRecommendations({count:7,recommendations:[{id:'c',fit:30}]}),[]);
});
test('새 설문이나 피드백으로 달라진 점수 순서를 그대로 반영한다',()=>{
  const a={id:'a',fit:91},b={id:'b',fit:80};
  assert.equal(selectHomeRecommendations({count:7,recommendations:[a,b]})[0].id,'a');
  assert.equal(selectHomeRecommendations({count:37,recommendations:[{...a,fit:65},{...b,fit:95}]})[0].id,'b');
});

test('추가 설문 가중치가 변경되면 전체 상위 10개를 다시 선정한다',()=>{
  const candidates=Array.from({length:20},(_,i)=>({id:`game-${i}`,fit:99-i}));
  const updated=candidates.map((g,i)=>({...g,fit:i<10?75+i:80+i}));
  assert.deepEqual(selectHomeRecommendations({count:37,recommendations:updated}).map(g=>g.id),Array.from({length:10},(_,i)=>`game-${19-i}`));
});

test('첫 결과 화면의 5개는 메인 추천 10개와 동일한 순위에서 선택한다',()=>{
  const report={count:7,recommendations:Array.from({length:20},(_,i)=>({id:`g${i}`,fit:99-i}))};
  const home=selectHomeRecommendations(report);
  assert.equal(home.length,10);assert.deepEqual(home.slice(0,5).map(g=>g.id),['g0','g1','g2','g3','g4']);
});
