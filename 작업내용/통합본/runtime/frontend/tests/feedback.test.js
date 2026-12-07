import test from 'node:test';
import assert from 'node:assert/strict';
import {feedbackChoice,setFeedbackChoice,toggleFeedback,isPlayed,isHidden,isExcluded,sentimentWeight} from '../src/services/feedbackService.js';
test('five feedback choices replace previous choice, with distinct weights',()=>{
 let f={};for(const choice of ['not_fit','dislike','like','great_fit','exclude']){
  f=setFeedbackChoice(f,choice);assert.equal(feedbackChoice(f),choice);
 }
 assert.equal(sentimentWeight(f),0);assert.equal(isExcluded(f),true);
 assert.ok(sentimentWeight(setFeedbackChoice({},'great_fit'))>sentimentWeight(setFeedbackChoice({},'like')));
 assert.ok(sentimentWeight(setFeedbackChoice({},'dislike'))<sentimentWeight(setFeedbackChoice({},'not_fit')));
});
test('playing and feedback clearing are independent',()=>{
 let f=toggleFeedback({},'played');f=setFeedbackChoice(f,'great_fit');
 assert.equal(isPlayed(f),true);assert.equal(isExcluded(f),true);
 f=setFeedbackChoice(f,null);assert.equal(isPlayed(f),true);assert.equal(feedbackChoice(f),null);
 f=toggleFeedback(f,'played');assert.equal(isExcluded(f),false);
});
test('interest exclusion only affects the chosen game and survives played toggle',()=>{
 let f=setFeedbackChoice({},'exclude');f=toggleFeedback(f,'played');f=toggleFeedback(f,'played');
 assert.equal(isHidden(f),true);assert.equal(sentimentWeight(f),0);
 f=setFeedbackChoice(f,'like');assert.equal(isExcluded(f),false);assert.equal(feedbackChoice(f),'like');
});
test('legacy and teammate state formats preserve played records',()=>{
 assert.equal(feedbackChoice({sentiment:'uninterested'}),'not_fit');
 const f=setFeedbackChoice({excluded:true,excludeReason:'played',legacyUninterested:true},null);
 assert.equal(isPlayed(f),true);assert.equal(isHidden(f),false);assert.equal(isExcluded(f),true);
});
test('saving the same choice does not toggle it off',()=>{
 const f=setFeedbackChoice({},'like');assert.equal(feedbackChoice(setFeedbackChoice(f,'like')),'like');
});
