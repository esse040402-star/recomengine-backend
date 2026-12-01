// Keep the legacy fields consumed by preferenceEngine while storing the clearer UI choice.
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
