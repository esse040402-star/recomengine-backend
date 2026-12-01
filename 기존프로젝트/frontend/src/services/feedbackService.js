// One feedback record per game: replacing a choice never stacks another weight change.
export function toggleFeedback(previous = {}, choice, reason = '') {
  if (!choice) return { ...previous, choice: null, reason: '', updatedAt: new Date().toISOString() };
  return {
    choice,
    reason: choice === 'exclude' ? reason : '',
    updatedAt: new Date().toISOString()
  };
}
