// UI 선택값을 기존 preferenceEngine 호환 필드와 함께 보관합니다.
// 한 게임의 피드백은 매번 교체되므로 동일 선택을 반복해도 누적되지 않습니다.
export function toggleFeedback(previous = {}, choice, reason = '') {
  const sentiment = ({
    not_fit: 'uninterested',
    dislike: 'disliked',
    like: 'liked',
    great_fit: 'liked'
  })[choice] || null;
  const excluded = choice === 'exclude';

  return {
    ...previous,
    choice: choice || null,
    reason: excluded ? reason : '',
    sentiment,
    played: excluded && reason === 'already_played',
    hidden: excluded,
    updatedAt: new Date().toISOString()
  };
}

export function clearFeedback(feedbackByGame = {}, gameId) {
  const next = { ...feedbackByGame };
  delete next[gameId];
  return next;
}
