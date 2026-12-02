// 취향 평가와 추천 제외 상태를 분리해 저장합니다.
const SENTIMENTS = new Set(['not_fit', 'disliked', 'liked', 'perfect_fit']);

function normalizeFeedback(previous = {}) {
  const next = { ...previous };

  // 과거 버전에서 두 제외 상태가 함께 저장된 경우도 보존합니다.
  if (next.played) {
    next.excluded = true;
    next.excludeReason = 'played';
    if (next.hidden) next.legacyUninterested = true;
  } else if (next.hidden) {
    next.excluded = true;
    next.excludeReason = 'uninterested';
  }

  if (next.sentiment === 'uninterested') next.sentiment = 'not_fit';

  delete next.played;
  delete next.hidden;

  if (!SENTIMENTS.has(next.sentiment)) next.sentiment = null;
  if (!['played', 'uninterested'].includes(next.excludeReason)) {
    delete next.excludeReason;
  }
  if (next.excluded !== true) delete next.excluded;

  return next;
}

export function toggleFeedback(previous = {}, value) {
  const next = normalizeFeedback(previous);

  if (value === 'exclude') {
    delete next.legacyUninterested;
    if (next.excluded) {
      delete next.excluded;
      delete next.excludeReason;
    } else {
      next.excluded = true;
    }
  } else if (value === 'exclude:played' || value === 'exclude:uninterested') {
    const reason = value.slice('exclude:'.length);

    if (reason === 'uninterested') {
      // 관심 없음은 네 가지 취향 평가와 상호 배타적입니다.
      if (next.excludeReason === 'played') {
        if (next.legacyUninterested) {
          delete next.legacyUninterested;
        } else {
          next.legacyUninterested = true;
        }
      } else if (next.excludeReason === 'uninterested') {
        delete next.excluded;
        delete next.excludeReason;
      } else {
        next.excluded = true;
        next.excludeReason = 'uninterested';
      }
      next.sentiment = null;
    } else if (next.excluded && next.excludeReason === reason) {
      if (next.legacyUninterested) {
        next.excludeReason = 'uninterested';
        delete next.legacyUninterested;
      } else {
        delete next.excluded;
        delete next.excludeReason;
      }
    } else {
      next.excluded = true;
      next.excludeReason = reason;
    }
  } else if (value === 'played' || value === 'hidden') {
    const reason = value === 'played' ? 'played' : 'uninterested';

    if (next.excluded && next.excludeReason === reason) {
      if (reason === 'played' && next.legacyUninterested) {
        next.excludeReason = 'uninterested';
      } else {
        delete next.excluded;
        delete next.excludeReason;
      }
    } else {
      next.excluded = true;
      next.excludeReason = reason;
    }
    delete next.legacyUninterested;
  } else if (SENTIMENTS.has(value) || value === 'uninterested') {
    const sentiment = value === 'uninterested' ? 'not_fit' : value;

    // 일반 취향 평가를 고르면 관심 없음 상태를 해제합니다.
    if (next.excludeReason === 'uninterested') {
      delete next.excluded;
      delete next.excludeReason;
    }
    delete next.legacyUninterested;

    next.sentiment = next.sentiment === sentiment ? null : sentiment;
  }

  if (!next.sentiment && !next.excluded) {
    return { ...next, sentiment: null, updatedAt: new Date().toISOString() };
  }

  return { ...next, updatedAt: new Date().toISOString() };
}

export function clearPlayedFeedback(previous = {}) {
  const next = normalizeFeedback(previous);

  if (next.excludeReason === 'played') {
    if (next.legacyUninterested) {
      next.excludeReason = 'uninterested';
    } else {
      delete next.excludeReason;
      delete next.excluded;
    }
  }

  delete next.legacyUninterested;

  if (!next.sentiment && !next.excluded) return null;
  return { ...next, updatedAt: new Date().toISOString() };
}
