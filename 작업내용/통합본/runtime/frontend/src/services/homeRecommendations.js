// 전체 후보는 탐색·내 취향 랭킹에서만 사용하고 메인 추천은 상위 후보로 제한한다.
export const HOME_RECOMMENDATION_LIMIT = 10;
export const HOME_MIN_FIT = 70;

export function selectHomeRecommendations(report) {
  const seen = new Set();
  return (report.recommendations || [])
    .filter(game => Number.isFinite(game.fit) && (report.count ? game.fit >= HOME_MIN_FIT : true))
    .sort((a, b) => b.fit - a.fit)
    .filter(game => {
      if (seen.has(game.id)) return false;
      seen.add(game.id);
      return true;
    })
    .slice(0, HOME_RECOMMENDATION_LIMIT);
}
