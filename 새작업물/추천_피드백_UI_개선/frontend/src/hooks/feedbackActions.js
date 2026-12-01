import { toggleFeedback, clearFeedback } from './feedbackService';

// profileActions(c)의 반환 객체에 아래 핸들러를 spread 하거나 동일 키로 연결하세요.
export function feedbackActions(c) {
  return {
    'game-feedback': ({ id }) => {
      const saved = c.state.feedback?.[id] || {};
      const legacy = { uninterested: 'not_fit', disliked: 'dislike', liked: 'like' };
      const choice = saved.choice || legacy[saved.sentiment] ||
        (saved.played || saved.hidden ? 'exclude' : null);
      const reason = saved.reason ||
        (saved.played ? 'already_played' : saved.hidden ? 'not_interested' : '');
      c.showDialog('feedbackDialog', { id }, { choice, reason });
    },
    'feedback-draft-choice': ({ value }) => c.setUI({
      dialogDraft: {
        ...(c.dialogDraft || {}),
        choice: value,
        reason: value === 'exclude' ? (c.dialogDraft?.reason || '') : ''
      }
    }),
    'feedback-reason': ({ value }) => c.setUI({
      dialogDraft: { ...(c.dialogDraft || {}), reason: value }
    }),
    'feedback-save': ({ id }) => {
      const draft = c.dialogDraft || {};
      if (!draft.choice) return c.toast('피드백 항목을 선택해주세요.');
      if (draft.choice === 'exclude' && !draft.reason) {
        return c.toast('추천에서 제외하는 이유를 선택해주세요.');
      }
      const previous = c.state.feedback?.[id] || {};
      c.dispatch({
        type: 'feedback',
        id,
        feedback: toggleFeedback(previous, draft.choice, draft.reason)
      });
      c.closeDialog();
      c.toast('게임 피드백을 저장했어요.');
    },
    'feedback-clear': ({ id }) => {
      c.patch({ feedback: clearFeedback(c.state.feedback || {}, id) });
      c.closeDialog();
      c.toast('이 게임의 피드백을 삭제했어요.');
    }
  };
}
