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
    {c.history.map((m,i)=><div key={i} className="chat-turn" style={{margin:'16px 0'}}>
      <strong>{m.role==='user'?'나':'AI'}</strong>
      {m.role==='assistant'?<ChatText content={m.content}/>:<p style={{whiteSpace:'pre-wrap'}}>{m.content}</p>}
      {!!m.results?.length && <div className="guided-results">{m.results.map(r=><ChatGameCard key={r.game.id} ctx={ctx} result={r}/>)}</div>}
    </div>)}
    {c.pending && <p role="status">{c.pending}<br/>AI가 답변을 작성하고 있어요.</p>}
    {c.error && <p role="alert">{c.failed}<br/>{c.error} {ctx.btn('다시 보내기','guided-retry','text-btn')}</p>}
    {!c.pending && ctx.btn('새 대화','guided-reset','text-btn')}</div>;
}

 
// Render a small Markdown subset as React text; never inject model HTML.
function inlineText(line) {
  return line.split(/(\*\*[^*]+\*\*)/g).map((part,i)=>part.startsWith('**')&&part.endsWith('**')
    ? <strong key={i}>{part.slice(2,-2)}</strong> : <React.Fragment key={i}>{part}</React.Fragment>);
}
function ChatText({content}) {
  return <div className="chat-answer" style={{whiteSpace:'pre-wrap',lineHeight:1.6}}>
    {String(content||'').split('\n').map((line,i)=>{
      if(/^\s*---+\s*$/.test(line))return <hr key={i}/>;
      const heading=line.match(/^\s*#{1,6}\s+(.+)$/);
      if(heading)return <h3 key={i}>{inlineText(heading[1])}</h3>;
      const item=line.match(/^\s*[-*]\s+(.+)$/);
      if(item)return <div key={i}>• {inlineText(item[1])}</div>;
      return <div key={i}>{line?inlineText(line):'\u00a0'}</div>;
    })}
  </div>;
}
function ChatGameCard({ctx,result}) {
  const g=result.game;
  const app=String(g.steam_app_id||'');
  const local=ctx.CATALOG.find(x=>String(x.id)===String(g.id)||(app&&String(x.app)===app));
  const reason=String(result.reason||'').replace(/\[([^\]]+)\]/g,'$1');
  if(local)return ctx.card({...local,reasons:[reason],explanation:reason});
  const cover=ctx.safeSteamImage(g.cover_url);
  const steam=/^\d+$/.test(app)?'https://store.steampowered.com/app/'+app+'/':null;
  return <article className="game-card">
    <GameImage src={cover} alt={g.title+' 게임 이미지'} loading="lazy"/>
    <div className="game-info"><h3>{g.title}</h3><p>{reason}</p>
      {steam&&<a className="text-btn" href={steam} target="_blank" rel="noopener noreferrer">Steam 상세보기</a>}
    </div>
  </article>;
}
