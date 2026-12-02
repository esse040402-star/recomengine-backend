import React,{useEffect,useState} from 'react';
import {request} from '../../services/transport';

const size=10;
function Pager({page,last,go,title}) {
 if(last<2)return null;
 const nums=[...new Set([1,...[page-2,page-1,page,page+1,page+2].filter(n=>n>=1&&n<=last),last])].sort((a,b)=>a-b);
 return <nav className="news-pager" aria-label={title+' 페이지'}>
 <button disabled={page===1} onClick={()=>go(page-1)}>이전</button>
 {nums.map((n,i)=><React.Fragment key={n}>{i>0&&n>nums[i-1]+1&&<span>…</span>}<button aria-label={n+'페이지'} aria-current={page===n?'page':undefined} onClick={()=>go(n)}>{n}</button></React.Fragment>)}
 <button disabled={page>=last} onClick={()=>go(page+1)}>다음</button></nav>;
}

export default function NewsPages({kind,title,filter,backup,render,accept,link,dateText}){
 const [page,setPage]=useState(1),[cache,setCache]=useState({}),[err,setErr]=useState(''),[retry,setRetry]=useState(0);
 useEffect(()=>{
   if(page!==1)return;
   const timer=setInterval(()=>{if(!document.hidden){setCache({});setErr('');setRetry(n=>n+1);}},30*60*1000);
   return ()=>clearInterval(timer);
 },[page]);
 const archive=kind==='updates', row=cache[page],cursor=cache[page-1]?.next;
 useEffect(()=>{
   if(row)return;
   if(archive&&page>1&&!cursor)return;
   const ctl=new AbortController();setErr('');
   request('/api/news/pages?'+new URLSearchParams({kind,page,...(filter?{game:filter}:{}),...(cursor||{})}),{signal:ctl.signal,timeout:35000})
    .then(r=>{if(!ctl.signal.aborted)setCache(old=>({...old,[page]:r}));})
    .catch(e=>{if(!ctl.signal.aborted)setErr(e.message);});
   return ()=>ctl.abort();
 },[page,row,cursor,kind,filter,retry,archive]);
 const offline=!cache[1]&&!!err, fallback=offline||(!row&&page===1&&!err);
 const raw=row?.items||(fallback?backup.slice((page-1)*size,page*size):[]);
 const display=raw.filter(accept);
 const pages=Object.keys(cache).map(Number);
 const lastKnown=Math.max(1,...pages);
 const last=offline?Math.max(1,Math.ceil(backup.length/size)):archive?lastKnown+(cache[lastKnown]?.next?1:0):Math.max(1,Math.ceil((row?.total??cache[1]?.total??0)/size));
 const change=n=>{setErr(offline?err:'');setPage(n);};
 const recover=()=>{setPage(offline?1:page);setErr('');setRetry(n=>n+1);};
 return <section className="news-feed-section" data-section={kind}><div className="section-head"><div><h2>{title}</h2>
 <p className="news-count">{page}페이지 · {display.length}개 표시{row?.checkedAt?' · '+dateText(row.checkedAt)+' 조회':''}</p></div>{link}</div>
 <div role="status">{err?<>{offline?'저장된 목록 표시 · ':''}{err} <button className="text-btn" onClick={recover}>다시 조회</button></>:!row?(fallback&&raw.length?'저장된 목록 표시 · Steam 조회 중…':'Steam 조회 중…'):null}</div>
 <div className="news-grid">{display.map(render)}</div>{!display.length&&(row||offline)&&<p>이 페이지에 표시할 항목이 없습니다.</p>}
 <Pager page={page} last={Math.max(page,last)} go={change} title={title}/></section>;
}
