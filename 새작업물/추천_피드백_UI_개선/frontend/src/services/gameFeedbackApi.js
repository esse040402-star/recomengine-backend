import { request } from './transport';

// UI catalog uses Steam App IDs; the backend resolves them to games.id UUIDs.
export const getGameFeedback = () => request('/api/feedback/games');

export const saveGameFeedback = (steamAppId, { choice, reason = null }) =>
  request(`/api/feedback/steam/${encodeURIComponent(steamAppId)}`, {
    method: 'PUT',
    body: { choice, reason }
  });

export const deleteGameFeedback = steamAppId =>
  request(`/api/feedback/steam/${encodeURIComponent(steamAppId)}`, {
    method: 'DELETE'
  });

export const recalculateFeedbackRecommendations = sessionId =>
  request(`/api/feedback/recalculate/${encodeURIComponent(sessionId)}`, {
    method: 'POST'
  });

export const recalculateLatestFeedbackRecommendations = () =>
  request('/api/feedback/recalculate-latest', { method: 'POST' });
