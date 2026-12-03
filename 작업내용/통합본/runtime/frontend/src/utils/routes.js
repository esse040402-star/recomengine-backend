
const pages = new Set([
  'welcome',
  'track-select',
  'home',
  'result',
  'deep-intro',
  'explore',
  'rankings',
  'news',
  'saved',
  'profile',
  'report'
]);

export function resolveRoute(
  route,
  { state, user, forceOnboarding = false, gameExists, firstGame }
) {
  // 로그인 자체는 빠른 진단 완료를 대신하지 않는다.
  const canEnter = Boolean(state.quick?.completed);
  if (user && !canEnter) {
    const resume = Boolean(state.track && state.drafts?.quick);
    if (route === 'track-select') return route;
    if (route === 'survey/quick' && resume) return route;
    return resume ? 'survey/quick' : 'track-select';
  }

  if (!canEnter && !['welcome', 'track-select', 'survey/quick'].includes(route)) {
    return 'welcome';
  }

  if (route === 'welcome' && canEnter && !forceOnboarding) {
    return 'home';
  }

  if (route === 'reviews') {
    return firstGame ? `game/${firstGame}/reviews` : 'home';
  }

  if (route.startsWith('survey/')) {
    const kind = route.slice(7);

    if (!['quick', 'deep', 'preference'].includes(kind)) {
      return canEnter ? 'home' : 'welcome';
    }

    if (!state.drafts?.[kind]) {
      return state[kind]?.completed
        ? (kind === 'quick' ? 'result' : 'report')
        : (canEnter ? 'home' : 'welcome');
    }

    return route;
  }

  if (/^rank-game\/[1-9]\d{0,9}$/.test(route)) return route;

  if (route.startsWith('game/')) {
    const match = route.match(
      /^game\/([a-z0-9-]+)(?:\/(reviews|requirements))?$/
    );

    return match && gameExists(match[1]) ? route : 'home';
  }

  if (route === 'result' && !state.quick?.completed) {
    return 'home';
  }

  return pages.has(route) ? route : 'home';
}
