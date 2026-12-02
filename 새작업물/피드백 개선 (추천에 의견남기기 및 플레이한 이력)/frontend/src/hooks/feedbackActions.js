import { toggleFeedback } from '../services/feedbackService';

const toChoice = (feedback = {}) => {
  if (
    feedback.excludeReason === 'uninterested' ||
    feedback.hidden ||
    feedback.legacyUninterested
  ) return 'exclude';

  const sentiment = feedback.sentiment;
  if (sentiment === 'not_fit' || sentiment === 'uninterested') return 'not_fit';
  if (sentiment === 'disliked') return 'dislike';
  if (sentiment === 'liked') return 'like';
  if (sentiment === 'perfect_fit') return 'great_fit';
  return null;
};

export function feedbackActions(c) {
  return {
    'game-feedback': ({ id }) => {
      const saved = c.state.feedback?.[id] || {};
      c.showDialog('feedbackDialog', { id }, {
        choice: saved.choice || toChoice(saved)
      });
    },

    'feedback-draft-choice': ({ value }) => {
      const current = c.dialogDraft || {};
      c.setUI({
        dialogDraft: {
          ...current,
          choice: current.choice === value ? null : value
        }
      });
    },

    'feedback-save': ({ id }) => {
      const draft = c.dialogDraft || {};
      const previous = c.state.feedback?.[id] || {};

      if (!draft.choice) {
        const feedback = { ...c.state.feedback };

        if (previous.excludeReason === 'played' || previous.played) {
          feedback[id] = {
            ...previous,
            sentiment: null,
            excluded: true,
            excludeReason: 'played'
          };
          delete feedback[id].hidden;
          delete feedback[id].legacyUninterested;
          delete feedback[id].choice;
        } else {
          delete feedback[id];
        }

        c.patch({ feedback });
        c.closeDialog();
        c.toast('피드백 선택을 해제했어요.');
        return;
      }

      const value = draft.choice === 'exclude'
        ? 'exclude:uninterested'
        : {
            not_fit: 'not_fit',
            dislike: 'disliked',
            like: 'liked',
            great_fit: 'perfect_fit'
          }[draft.choice];

      if (!value) {
        c.toast('올바른 피드백 항목을 선택해주세요.');
        return;
      }

      const sameSelection = toChoice(previous) === draft.choice;
      const feedback = sameSelection ? previous : toggleFeedback(previous, value);

      c.dispatch({ type: 'feedback', id, feedback });
      c.closeDialog();
      c.toast('게임 피드백을 저장했어요.');
    },

    'played-mark': ({ id }) => {
      const previous = c.state.feedback?.[id] || {};
      const alreadyPlayed = previous.played || previous.excludeReason === 'played';
      const feedback = toggleFeedback(previous, 'exclude:played');

      c.dispatch({ type: 'feedback', id, feedback });
      c.toast(alreadyPlayed
        ? '플레이 기록을 해제했어요.'
        : '이미 플레이한 게임이므로 앞으로 추천에서 제외할게요');
    }
  };
}
