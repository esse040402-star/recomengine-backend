import React, {useEffect, useRef} from 'react';
import { ActionButton, GameImage, Field, FieldArea, Form, Select, Anchor } from '../../components/common/Elements.jsx';
export function recommendationChat(ctx) {
  const greeting = ctx.chatGreetings[0];
  return <section className={"recommend-chat"} aria-labelledby={"chat-heading"}><div className={"chat-heading"}><span className={"chat-mark"}>{ctx.icon('Sparkles')}</span><h1 id={"chat-heading"}><>{ctx.esc(greeting[0])}{" "}</><span className={"gradient-text"}>{ctx.esc(greeting[1])}</span></h1></div><div id={"guided-chat"} className={"guided-chat"}>{guidedChatBody(ctx)}</div><Form className={"chat-composer"} id={"recommendation-form"}><label className={"sr-only"} htmlFor={"recommendation-input"}>{"원하는 게임 조건"}</label><Field id={"recommendation-input"} disabled={Boolean(ctx.guidedChat?.pending)} maxLength={500} autoComplete={"off"} placeholder={"예: 혼자 편하게 즐길 무료 게임을 찾고 있어요"} /><ActionButton disabled={Boolean(ctx.guidedChat?.pending)} type={"submit"} className={"chat-send"} aria-label={"게임 추천 받기"}>{ctx.icon('ArrowRight')}</ActionButton></Form><div className={"chat-suggestions"}><span className={"chat-method"} title={"심층 설문 없이 바로 대화할 수 있어요."}>{"사용자 응답 기반 AI 추천"}</span></div><div id={"recommendation-thread"} className={"recommendation-thread"} aria-live={"polite"}>{ctx.renderRecommendationTurns()}</div></section>;
}
export function guidedChatBody(ctx) {
  const c = ctx.guidedChat;
  if (!c) return <div className={"chat-paths"} role={"group"} aria-label={"추천 방식 선택"}><>{ctx.btn(<>{ctx.icon('Fingerprint')}{'내 플레이 성향 반영해서 추천받기'}</>, 'guided-mode', 'btn', 'data-value="profile"')}{ctx.btn(<>{ctx.icon('Sparkles')}{'데이터 반영 없이 추천받기'}</>, 'guided-mode', 'btn', 'data-value="fresh"')}</></div>;
  return <ChatThread ctx={ctx} chat={c}/>;
}

function ChatThread({ctx,chat:c}) {
  const thread=useRef(null);
  useEffect(()=>{if(thread.current)thread.current.scrollTop=thread.current.scrollHeight;},[c.history,c.pending,c.error]);
  return <div className="natural-chat">
    <div className="chat-thread-head"><span>{c.mode==='profile'?'내 플레이 성향 반영':'대화 내용만 반영'}</span>
      {!c.pending && ctx.btn('새 대화','guided-reset','text-btn')}</div>
    <div className="natural-chat-thread" ref={thread} aria-live="polite">
      {c.history.map((m,i)=><div key={i} className="chat-turn">
        {m.role==='user'?<div className="chat-user">{m.content}</div>:<div className="natural-ai-bubble">
          <div className="natural-ai-label">{ctx.icon('Sparkles')} AI</div>
          <ChatText content={m.content}/>
          {!!m.results?.length && <div className="natural-chat-cards">{m.results.map(r=><ChatGameCard key={r.game.id} ctx={ctx} result={r}/>)}</div>}
        </div>}
      </div>)}
      {c.pending && <div className="chat-turn"><div className="chat-user">{c.pending}</div><div className="natural-ai-bubble" role="status"><span className="spinner"/> AI가 답변을 작성하고 있어요.</div></div>}
      {c.error && <div className="chat-turn"><div className="chat-user">{c.failed}</div><div className="natural-ai-bubble" role="alert">{c.error} {ctx.btn('다시 보내기','guided-retry','text-btn')}</div></div>}
    </div>
  </div>;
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
  const cover=(local&&ctx.gameImage(local.id))||ctx.safeSteamImage(g.cover_url);
  const steam=/^\d+$/.test(app)?'https://store.steampowered.com/app/'+app+'/':null;
  const content=<><GameImage src={cover} alt={g.title+' 게임 이미지'} loading="lazy"/>
    <span><strong>{g.title}</strong><small>{(g.genres||[]).slice(0,2).join(' · ')}</small></span>{ctx.icon('ChevronRight')}</>;
  if(local)return <button className="chat-result" type="button" onClick={()=>ctx.goto('game/'+local.id)}>{content}</button>;
  if(steam)return <a className="chat-result" href={steam} target="_blank" rel="noopener noreferrer">{content}</a>;
  return <div className="chat-result">{content}</div>;
}
