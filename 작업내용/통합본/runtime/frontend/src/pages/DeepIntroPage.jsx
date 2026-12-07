import React from 'react';
export function deepIntro(ctx) {
  const pending=ctx.state.drafts.deep; const resumable=Boolean(pending?.questions?.length&&(pending.source!=='ollama'||pending.token));
  return <div className="panel intro-panel"><div className="big-icon">{ctx.icon('Sparkles')}</div><h1>나에게 맞는<br/><span className="gradient-text">AI 심층설문</span></h1><p>첫 7문항의 답변을 바탕으로 AI가 필요한 질문을 직접 구성합니다.<br/>20~30문항을 통해 게임 추천 기준을 더욱 세밀하게 만들어요.</p>
  {ctx.generationBusy?<div className="note" role="status"><span className="spinner"/> AI가 질문과 선택지를 생성하고 있어요. 생성 후 설문이 시작됩니다.</div>:ctx.generationError?<p role="alert" className="note">{ctx.generationError}</p>:null}
  <div className="row">{ctx.generationBusy?ctx.btn('나중에','cancel-generation','btn ghost'): <>{resumable?ctx.btn('설문 이어서 진행','resume','btn primary','data-kind="deep"'):ctx.btn(<>{ctx.generationError?'다시 생성하기':'AI 설문 생성하기'}{ctx.icon('ArrowRight')}</>,'generate','btn primary')}{pending?ctx.btn('새 설문 생성','retake','btn','data-kind="deep"'):null}{ctx.routeBtn('개인 페이지로 돌아가기','profile','btn ghost')}</>}</div></div>;
}
