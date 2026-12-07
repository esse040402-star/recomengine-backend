import React from 'react';
import { ActionButton, GameImage, Field, FieldArea, Form, Select, Anchor } from '../../components/common/Elements.jsx';
export function recommendationChat(ctx) {
  const greeting = ctx.chatGreetings[0];
  return <section className={"recommend-chat"} aria-labelledby={"chat-heading"}><div className={"chat-heading"}><span className={"chat-mark"}>{ctx.icon('Sparkles')}</span><h1 id={"chat-heading"}><>{ctx.esc(greeting[0])}{" "}</><span className={"gradient-text"}>{ctx.esc(greeting[1])}</span></h1></div><div id={"guided-chat"} className={"guided-chat"}>{guidedChatBody(ctx)}</div><Form className={"chat-composer"} id={"recommendation-form"}><label className={"sr-only"} htmlFor={"recommendation-input"}>{"원하는 게임 조건"}</label><Field id={"recommendation-input"} disabled={Boolean(ctx.guidedChat?.pending)} maxLength={500} autoComplete={"off"} placeholder={"예: 혼자 편하게 즐길 무료 게임을 찾고 있어요"} /><ActionButton disabled={Boolean(ctx.guidedChat?.pending)} type={"submit"} className={"chat-send"} aria-label={"게임 추천 받기"}>{ctx.icon('ArrowRight')}</ActionButton></Form><div className={"chat-suggestions"}><span className={"chat-method"} title={"심층 설문 없이 바로 대화할 수 있어요."}>{"사용자 응답 기반 AI 추천"}</span></div><div id={"recommendation-thread"} className={"recommendation-thread"} aria-live={"polite"}>{ctx.renderRecommendationTurns()}</div></section>;
}
export function guidedChatBody(ctx) {
  const c = ctx.guidedChat;
  if (!c) return <div className={"chat-paths"} role={"group"} aria-label={"추천 방식 선택"}><>{ctx.btn(<>{ctx.icon('Fingerprint')}{'내 플레이 성향 반영해서 추천받기'}</>, 'guided-mode', 'btn', 'data-value="profile"')}{ctx.btn(<>{ctx.icon('Sparkles')}{'데이터 반영 없이 추천받기'}</>, 'guided-mode', 'btn', 'data-value="fresh"')}</></div>;
  return <div aria-live="polite"><p>{c.mode==='profile'?'내 플레이 성향 반영':'대화 내용만 반영'}</p>
    {c.history.map((m,i)=><p key={i} style={{whiteSpace:'pre-wrap'}}><strong>{m.role==='user'?'나':'AI'}</strong><br/>{m.content}</p>)}
    {c.pending && <p role="status">{c.pending}<br/>AI가 답변을 작성하고 있어요.</p>}
    {c.error && <p role="alert">{c.failed}<br/>{c.error} {ctx.btn('다시 보내기','guided-retry','text-btn')}</p>}
    {!c.pending && ctx.btn('새 대화','guided-reset','text-btn')}</div>;
}
