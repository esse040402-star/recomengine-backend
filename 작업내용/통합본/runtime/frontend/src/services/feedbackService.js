// Preserve existing account state format; also accept the teammate's exclusion fields.
export const isPlayed = (f = {}) => !!(f.played || f.excludeReason === 'played');
export const isHidden = (f = {}) => !!(f.hidden || f.excludeReason === 'uninterested' || f.legacyUninterested || (f.excluded && !f.excludeReason));
export const isExcluded = (f = {}) => isPlayed(f) || isHidden(f);
const sentiments = {not_fit:'not_fit',uninterested:'not_fit',disliked:'dislike',liked:'like',perfect_fit:'great_fit'};
const values = {not_fit:'not_fit',dislike:'disliked',like:'liked',great_fit:'perfect_fit'};
export function feedbackChoice(f = {}) {
  return isHidden(f) ? 'exclude' : sentiments[f.sentiment] || null;
}
function normalize(f = {}) {
  const next = {...f,played:isPlayed(f),hidden:isHidden(f)};
  if (next.sentiment === 'uninterested') next.sentiment = 'not_fit';
  for (const key of ['excluded','excludeReason','legacyUninterested','choice']) delete next[key];
  return next;
}
export function setFeedbackChoice(previous = {}, choice) {
  if (choice !== null && choice !== 'exclude' && !Object.hasOwn(values,choice)) throw new Error('Invalid feedback choice');
  const next = normalize(previous);
  next.hidden = choice === 'exclude';
  next.sentiment = values[choice] || null;
  return {...next,updatedAt:new Date().toISOString()};
}
export function toggleFeedback(previous = {}, value) {
  const next = normalize(previous);
  if (value === 'played') return {...next,played:!next.played,updatedAt:new Date().toISOString()};
  const choice = value === 'hidden' ? 'exclude' : sentiments[value] || value;
  return setFeedbackChoice(next,feedbackChoice(next) === choice ? null : choice);
}
export function sentimentWeight(f = {}) {
  return ({liked:14,perfect_fit:22,disliked:-20,not_fit:-13,uninterested:-13})[f.sentiment] || 0;
}
