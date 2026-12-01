import { toggleFeedback, clearFeedback } from '../services/feedbackService';
import {
  getGameFeedback,
  saveGameFeedback,
  deleteGameFeedback,
  recalculateLatestFeedbackRecommendations
} from '../services/gameFeedbackApi';

const legacyChoice = { uninterested: 'not_fit', disliked: 'dislike', liked: 'like' };

export function feedbackActions(c) {
  return {
    'game-feedback': async ({ id }) => {
      const game = c.game(id);
      if (!game) return;
      let saved = c.state.feedback?.[id] || {};

      // 로그인 사용자는 서버의 최신 선택을 우선 표시합니다.
      if (c.auth?.user && game.app) {
        try {
          const response = await getGameFeedback();
          const serverRow = (response.items || []).find(
            row => Number(row.games?.steam_app_id) === Number(game.app)
          );
          if (serverRow) {
            saved = {
              ...saved,
              choice: serverRow.choice,
              reason: serverRow.reason || '',
              sentiment: ({ not_fit: 'uninterested', dislike: 'disliked', like: 'liked', great_fit: 'liked' })[serverRow.choice] || null,
              played: serverRow.choice === 'exclude' && serverRow.reason === 'already_played',
              hidden: serverRow.choice === 'exclude'
            };
          }
        } catch (error) {
          c.toast(error.message || '서버 피드백을 불러오지 못했어요.');
        }
      }

      const choice = saved.choice || legacyChoice[saved.sentiment] ||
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

    'feedback-save': async ({ id }) => {
      const draft = c.dialogDraft || {};
      if (!draft.choice) return c.toast('피드백 항목을 선택해주세요.');
      if (draft.choice === 'exclude' && !draft.reason) {
        return c.toast('추천에서 제외하는 이유를 선택해주세요.');
      }

      const game = c.game(id);
      const previous = c.state.feedback?.[id] || {};
      let refreshFailed = false;
      try {
        if (c.auth?.user) {
          if (!game?.app) throw new Error('이 게임의 Steam App ID를 찾을 수 없어요.');
          await saveGameFeedback(game.app, {
            choice: draft.choice,
            reason: draft.choice === 'exclude' ? draft.reason : null
          });
          try {
            const refreshed = await recalculateLatestFeedbackRecommendations();
            if (refreshed.refreshed) c.setUI({ feedbackRecommendations: refreshed.recommendations });
          } catch (refreshError) {
            refreshFailed = true;
          }
        }

        c.dispatch({
          type: 'feedback',
          id,
          feedback: toggleFeedback(previous, draft.choice, draft.reason)
        });
        c.closeDialog();
        c.toast(refreshFailed
          ? '피드백은 서버에 저장했지만 추천 재계산은 실패했어요. 잠시 후 다시 시도해 주세요.'
          : c.auth?.user ? '게임 피드백을 서버에 저장했어요.' : '게임 피드백을 이 기기에 저장했어요.');
      } catch (error) {
        c.toast(error.message || '게임 피드백을 저장하지 못했어요.');
      }
    },

    'feedback-clear': async ({ id }) => {
      const game = c.game(id);
      let refreshFailed = false;
      try {
        if (c.auth?.user) {
          if (!game?.app) throw new Error('이 게임의 Steam App ID를 찾을 수 없어요.');
          await deleteGameFeedback(game.app);
          try {
            const refreshed = await recalculateLatestFeedbackRecommendations();
            if (refreshed.refreshed) c.setUI({ feedbackRecommendations: refreshed.recommendations });
          } catch (refreshError) {
            refreshFailed = true;
          }
        }
        c.patch({ feedback: clearFeedback(c.state.feedback || {}, id) });
        c.closeDialog();
        c.toast(refreshFailed
          ? '피드백은 삭제했지만 추천 재계산은 실패했어요. 잠시 후 다시 시도해 주세요.'
          : c.auth?.user ? '서버에 저장된 피드백을 삭제했어요.' : '이 기기의 피드백을 삭제했어요.');
      } catch (error) {
        c.toast(error.message || '게임 피드백을 삭제하지 못했어요.');
      }
    }
  };
}
