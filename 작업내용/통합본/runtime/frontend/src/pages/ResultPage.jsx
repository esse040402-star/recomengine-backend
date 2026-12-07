import React from 'react';
import { ActionButton, GameImage, Field, FieldArea, Form, Select, Anchor } from '../components/common/Elements.jsx';
import { selectHomeRecommendations } from '../services/homeRecommendations.js';
export function quickResult(ctx) {
  const r = ctx.report();
  const games = selectHomeRecommendations(r).slice(0,5);
  return <div className={"quick-result"}><div className={"result-head"}><span className={"chip"}><>{ctx.icon('Check')}{"7문항 완료"}</></span><h1>{"당신은"}<br /><span className={"gradient-text"}>{r.title}</span></h1><p><>{r.top.map((i, itemIndex) => ctx.E.AXES[i]).join('과 ')}{" 취향을 바탕으로 골랐어요."}</></p></div><>{games.length ? <div className="games-grid quick-recommendations">{React.Children.toArray(games.map(g => ctx.card(g)))}</div> : ctx.noMatches()}{r.prefs.deviceUnknown ? <p className={"catalog-note"}>{"TV만으로 실행할 수 있는 게임은 아닙니다. 연결할 기기는 개인 페이지의 설문에서 확인할 수 있어요."}</p> : ''}</><div className="quick-home-action">{ctx.routeBtn(<>메인화면으로 이동{ctx.icon('ArrowRight')}</>,'home','btn primary')}</div></div>;
}