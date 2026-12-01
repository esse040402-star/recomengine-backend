// 로그인 상태에서 피드백을 저장한 뒤 현재 완료 세션의 추천을 다시 계산하는 연결 예시.
import {
  saveGameFeedback,
  deleteGameFeedback,
  recalculateFeedbackRecommendations
} from '../services/gameFeedbackApi';

export async function persistFeedbackAndRefresh({ gameId, choice, reason, sessionId }) {
  await saveGameFeedback(gameId, { choice, reason: choice === 'exclude' ? reason : null });
  if (!sessionId) return { saved: true, recommendations: null };
  const result = await recalculateFeedbackRecommendations(sessionId);
  return { saved: true, recommendations: result.recommendations };
}

export async function removeFeedbackAndRefresh({ gameId, sessionId }) {
  await deleteGameFeedback(gameId);
  if (!sessionId) return { deleted: true, recommendations: null };
  const result = await recalculateFeedbackRecommendations(sessionId);
  return { deleted: true, recommendations: result.recommendations };
}

// 게스트는 서버 API에 보내지 말고 기존 localStorage 상태에 저장하세요.
// sessionId는 현재 로그인 사용자의 completed diagnosis_sessions.id를 전달해야 합니다.
