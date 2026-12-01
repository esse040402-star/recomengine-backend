import test from 'node:test';
import assert from 'node:assert/strict';
import {toggleFeedback} from '../src/services/feedbackService.js';

test('취향 불일치·재미없음·재미있음·취향 적합 선택을 기존 추천 엔진 필드로 변환',()=>{
  assert.equal(toggleFeedback({},'not_fit').sentiment,'uninterested');
  assert.equal(toggleFeedback({},'dislike').sentiment,'disliked');
  assert.equal(toggleFeedback({},'like').sentiment,'liked');
  assert.equal(toggleFeedback({},'great_fit').sentiment,'liked');
});

test('추천 제외는 선택한 게임만 제외하도록 hidden 상태와 사유를 저장',()=>{
  const played=toggleFeedback({},'exclude','already_played');
  assert.equal(played.hidden,true);
  assert.equal(played.played,true);
  assert.equal(played.reason,'already_played');
  const uninterested=toggleFeedback({},'exclude','not_interested');
  assert.equal(uninterested.hidden,true);
  assert.equal(uninterested.played,false);
  assert.equal(uninterested.reason,'not_interested');
  assert.equal(uninterested.sentiment,null);
});

test('같은 게임의 피드백 변경은 이전 선택 효과를 남기지 않고 교체',()=>{
  const previous=toggleFeedback({},'dislike');
  const next=toggleFeedback(previous,'like');
  assert.equal(next.choice,'like');
  assert.equal(next.sentiment,'liked');
  assert.equal(next.hidden,false);
  assert.equal(next.played,false);
  assert.equal(next.reason,'');
});

test('추천 제외에서 일반 피드백으로 바꾸면 제외 상태가 해제',()=>{
  const previous=toggleFeedback({},'exclude','already_played');
  const next=toggleFeedback(previous,'not_fit');
  assert.equal(next.choice,'not_fit');
  assert.equal(next.sentiment,'uninterested');
  assert.equal(next.hidden,false);
  assert.equal(next.played,false);
  assert.equal(next.reason,'');
});
