import { request } from './transport';

// 로그인 계정의 피드백은 FastAPI를 통해 서버에 저장합니다.
// 비회원은 기존 브라우저 로컬 저장 흐름을 사용합니다.
export const getGameFeedback = () => request('/api/feedback/games');

export const saveGameFeedback = (gameId, { choice, reason = null }) =>
  request(`/api/feedback/games/${encodeURIComponent(gameId)}`, {
    method: 'PUT',
    body: { choice, reason }
  });

export const deleteGameFeedback = gameId =>
  request(`/api/feedback/games/${encodeURIComponent(gameId)}`, {
    method: 'DELETE'
  });

export const recalculateFeedbackRecommendations = sessionId =>
  request(`/api/feedback/recalculate/${encodeURIComponent(sessionId)}`, {
    method: 'POST'
  });
