
import { useEffect, useState } from 'react';
import { ViewContext } from './state/ViewContext';
import usePageController from './hooks/usePageController';
import AppLayout from './components/layout/AppLayout';
import { resolveRoute } from './utils/routes';
import './styles/emailConfirmation.css';

import RankDetail from './pages/RankDetail.jsx';
function Page({ c }) {
  if (c.route.startsWith('survey/')) return c.survey(c.route.split('/')[1]);
  if (c.route.startsWith('rank-game/')) return <RankDetail key={c.route} c={c} app={Number(c.route.split('/')[1])}/>;
  if (c.route.startsWith('game/')) return c.gamePage();

  const pages = {
    welcome: 'welcome',
    'track-select': 'trackSelect',
    home: 'home',
    result: 'quickResult',
    'deep-intro': 'deepIntro',
    explore: 'exploreScreen',
    rankings: 'rankings',
    news: 'newsScreen',
    saved: 'savedGames',
    profile: 'profile',
    report: 'reportScreen'
  };

  return c[pages[c.route]]();
}

export default function App() {
  const c = usePageController();
  const [dismissed, setDismissed] = useState(false);
  const confirmationError = !dismissed && !c.accountUser && c.auth.status === 'email-confirmation-error';
  const confirmationComplete = !dismissed && Boolean(c.accountUser && c.auth.confirmationComplete);
  const confirmationPending = !dismissed && Boolean(c.auth.confirmationPending);
  const confirmationScreen = confirmationError || confirmationComplete || confirmationPending;
  const target = resolveRoute(c.route, {
    state: c.state,
    user: c.accountUser,
    forceOnboarding: c.forceOnboarding,
    gameExists: c.game,
    firstGame: c.list()[0]?.id
  });
  useEffect(() => {
    if (!confirmationScreen && c.auth.ready && target !== c.route) c.goto(target);
    else if (c.accountUser && c.dialog?.name === 'accountDialog') c.closeDialog();
  }, [target, c.route, c.auth.ready, c.accountUser, confirmationScreen, c.dialog?.name]);
  return (
    <ViewContext.Provider value={c}>
      <AppLayout emailVerified={confirmationScreen}>
        {!c.auth.ready || confirmationPending ? <div className="empty" role="status">계정과 이메일 인증을 확인하고 있어요.</div>
          : confirmationComplete ? (
            <section className="email-confirmation-success" aria-labelledby="email-confirmation-title">
              <div className="email-confirmation-mark" aria-hidden="true">
                <svg viewBox="0 0 32 32" fill="none"><path d="M8 16.5l5.2 5.2L24 10.5" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></svg>
              </div>
              <div role="status">
                <h1 id="email-confirmation-title">회원가입이 완료되었습니다!</h1>
                <p className="email-confirmation-message">이메일 인증이 완료되어 정상적으로 로그인되었습니다.</p>
                <p className="email-confirmation-hint">기존 가입 화면으로 돌아가 주세요.<br />기존 탭에서 계속 이용하실 경우, 이 창은 닫으셔도 됩니다.</p>
              </div>
              <button className="btn primary" onClick={() => {setDismissed(true);c.goto(target);}}>이 탭에서 계속하기</button>
            </section>
          )
          : confirmationError ? <section role="alert"><p>{c.auth.error}</p><button className="btn primary" onClick={() => {setDismissed(true);c.goto('welcome');c.showDialog('accountDialog',{signup:false});}}>로그인하기</button></section>
          : target === c.route ? <Page c={c} /> : null}
      </AppLayout>
    </ViewContext.Provider>
  );
}
