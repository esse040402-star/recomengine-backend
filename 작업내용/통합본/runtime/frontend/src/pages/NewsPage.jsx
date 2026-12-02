import React from 'react';
import NewsPages from '../components/game/NewsPages';
import { GameImage } from '../components/common/Elements.jsx';

import reviewed from '../data/newReleaseReview.json';
const reviewedIds = new Set([...reviewed.confirmedChineseDeveloper, ...reviewed.reviewedMassProduced].map(Number));
const tabs = [['all','전체'],['updates','게임 소식'],['new','신작 게임'],['sale','할인 게임']];
const appOf = n => Number(n.app);
function catalogGame(ctx, item) { return ctx.CATALOG.find(g => Number(g.app) === appOf(item)); }
function unique(rows, key) { return [...new Map(rows.map(r=>[key(r),r])).values()]; }
function validApp(item) { return Number.isSafeInteger(appOf(item)) && appOf(item)>0 && appOf(item)<=4294967295; }
function validSale(item) { return validApp(item) && Number.isFinite(item.discount) && item.discount>0 && item.discount<=100 && Number.isFinite(item.originalPrice) && Number.isFinite(item.price) && item.originalPrice>item.price && item.price>=0; }
function detailLink(ctx, item, g) { return g ? ctx.btn('게임 상세보기','detail','btn',`data-id="${g.id}"`) : ctx.routeBtn('게임 상세보기','rank-game/'+appOf(item),'btn'); }
function cardImage(ctx,item,g) { return (g && ctx.gameImage(g.id)) || ctx.safeSteamImage(item.image) || '/assets/image-fallback.svg'; }
function empty(label) { return <div className="empty compact-empty"><h3>{label}</h3><p>새로 불러오거나 Steam에서 확인해 주세요.</p></div>; }
export function newsScreen(ctx) { return <NewsFeed ctx={ctx}/>; }
function NewsFeed({ctx}) {
  const filter=ctx.newsGame;
  const [verifiedOnly,setVerifiedOnly]=React.useState(false);
  const gamesByApp=React.useMemo(()=>new Map(ctx.CATALOG.map(g=>[Number(g.app),g])),[ctx.CATALOG]);
  const byItem=n=>gamesByApp.get(appOf(n));
  const [version,setVersion]=React.useState(0);
  const items=unique((ctx.market.news||[]).filter(n=>validApp(n)&&n.title&&(!filter||n.game===filter||appOf(n)===Number(ctx.game(filter)?.app))),n=>`${n.app}:${n.id||n.url}`).sort((a,b)=>b.date-a.date);
  const newItems=unique((ctx.market.newReleases||[]).filter(n=>validApp(n)&&!reviewedIds.has(appOf(n))&&n.adultSexual!==true&&(!verifiedOnly||n.adultSexual===false)),appOf);
  const sales=unique((ctx.market.sales||[]).filter(validSale),appOf);
  const all=ctx.newsTab==='all', showUpdates=!!filter||all||ctx.newsTab==='updates', showNew=!filter&&(all||ctx.newsTab==='new'),showSale=!filter&&(all||ctx.newsTab==='sale');
  const kinds={'게임 소식':'updates','신작 게임':'new','할인 게임':'sale'};
  const section=(title,rows,render,link,label)=>{
    const kind=kinds[title];
    const accept=n=>validApp(n)&&(kind==='new'?!reviewedIds.has(appOf(n))&&n.adultSexual!==true&&(!verifiedOnly||n.adultSexual===false):kind==='sale'?validSale(n):!!n.title);
    return <NewsPages key={[kind,filter,ctx.newsTab,kind==='new'&&verifiedOnly,version].join(':')} kind={kind} title={title} filter={filter} backup={rows} render={render} accept={accept} link={ctx.link(link,label,'text-btn')} dateText={ctx.marketDate}/>;
  };
  return <div className="news-feed-v2"><div className="head"><div><h1>게임 뉴스</h1><p>{filter?`${ctx.game(filter)?.title||'선택 게임'}의 소식`:'게임 업데이트, 신작 출시, 할인 정보를 한곳에서 확인하세요.'}</p></div></div>
  <div className="toolbar"><div className="tabs" role="tablist" aria-label="소식 종류">{tabs.filter(([t])=>!filter||t==='all'||t==='updates').map(([t,label])=>ctx.btn(label,'news-tab','tab',`data-value="${t}" role="tab" aria-selected="${ctx.newsTab===t}"`))}</div>{filter&&ctx.btn('게임 필터 해제','news-clear','text-btn')}</div>
  <button type="button" className="btn" onClick={()=>setVersion(v=>v+1)}>뉴스 새로 불러오기</button>
  {showUpdates&&section('게임 소식',items,n=><article key={`${n.app}:${n.id||n.url}`} className="news-card"><GameImage src={cardImage(ctx,n,byItem(n))} alt={byItem(n)?.title||'게임 이미지'} loading="lazy"/><div className="news-content"><span className="chip">{byItem(n)?.title||`Steam 앱 ${n.app}`}</span><h3>{n.title}</h3><p>{Number.isFinite(n.date)&&n.date>0?new Date(n.date*1000).toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul'}):'게시일 미제공'} · {n.source||'Steam 뉴스'}</p><div className="market-actions">{detailLink(ctx,n,byItem(n))}{ctx.link(ctx.safeSteamURL(n.url,`https://store.steampowered.com/news/app/${n.app}`),'원문 읽기','text-btn')}</div></div></article>,'https://store.steampowered.com/news/','Steam 뉴스')}
  {showNew&&<label><input type="checkbox" checked={verifiedOnly} onChange={e=>setVerifiedOnly(e.target.checked)}/> 성인 콘텐츠 분류 미확인 신작도 숨기기</label>}
  {showNew&&section('신작 게임',newItems,n=>marketCard(ctx,n,'new',byItem(n)),'https://store.steampowered.com/explore/new/','더 많은 신작')}
  {showSale&&section('할인 게임',sales,n=>marketCard(ctx,n,'sale',byItem(n)),'https://store.steampowered.com/specials/','더 많은 할인')}
  <p className="fine-context">게임 소식은 대표 게임의 Steam 뉴스, 신작·할인은 Steam 한국 상점의 검색 결과입니다. 게임 소식은 이전 기사가 있을 때 다음 페이지가 열립니다. 가격과 할인 종료 여부는 구매 전 공식 상점에서 확인해 주세요.</p></div>;
}
export function marketCard(ctx,item,type,g=catalogGame(ctx,item)) {
  const d=g?ctx.GAME_DETAILS[g.id]:null;
  const tags=(d?.genres||g?.genres||[]).slice(0,3);
  return <article key={item.app} className="news-card market-card"><GameImage src={cardImage(ctx,item,g)} alt={item.title} loading="lazy"/><div className="news-content"><span className={type==='sale'?'news-discount':'chip'}>{type==='sale'?`-${item.discount}% 할인`:'Steam 신작'}</span><h3>{item.title}</h3>{tags.length>0&&<p className="news-meta">{tags.join(' · ')}</p>}{type==='sale'&&<p className="news-meta">할인 종료일: {Number.isFinite(item.discountEnd)&&item.discountEnd>0?new Intl.DateTimeFormat('ko-KR',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Seoul'}).format(item.discountEnd*1000)+' (한국 시간)':'Steam 미제공'}</p>}{type==='new'&&<p className="news-meta">출시일: {item.releaseDate||d?.releaseDate||'상세 페이지에서 확인'}</p>}{type==='sale'?<div className="market-price"><del>{ctx.marketPrice({...item,price:item.originalPrice})}</del><strong>{ctx.marketPrice(item)}</strong><span className="news-saving">{ctx.marketPrice({...item,price:item.originalPrice-item.price})} 절약</span></div>:<p className="market-price"><strong>{ctx.marketPrice(item)}</strong></p>}<div className="market-actions">{detailLink(ctx,item,g)}{ctx.link(ctx.safeSteamURL(item.url,`https://store.steampowered.com/app/${item.app}/`),'Steam 상점','text-btn')}</div></div></article>;
}
