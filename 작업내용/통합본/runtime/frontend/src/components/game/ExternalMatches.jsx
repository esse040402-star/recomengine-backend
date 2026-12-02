import React,{useState,useEffect,useMemo} from 'react';
import {request} from '../../services/transport';
export default function ExternalMatches({ctx}){
 const query=ctx.exploreState.query.trim(), [result,set]=useState(null);
 const known=useMemo(()=>new Set(ctx.CATALOG.map(g=>Number(g.app))),[ctx.CATALOG]);
 useEffect(()=>{
   if(query.length<2)return;
   const ac=new AbortController();
   const timer=setTimeout(()=>request('/api/external-games?'+new URLSearchParams({q:query,size:20}),{signal:ac.signal})
     .then(r=>{if(!ac.signal.aborted)set({query,items:r.items||[]})})
     .catch(()=>{if(!ac.signal.aborted)set({query,error:true})}),450);
   return ()=>{clearTimeout(timer);ac.abort()};
 },[query]);
 if(query.length<2||result?.query!==query)return null;
 if(result.error)return <p>외부 검색을 사용할 수 없습니다. 수집된 게임 검색은 계속 이용할 수 있습니다.</p>;
 const games=result.items.filter(g=>Number(g.appid)>0&&!known.has(Number(g.appid)));
 return games.length?<section><h2>외부 게임 검색 결과</h2>{games.map(g=><div key={g.appid}>{ctx.routeBtn(g.title||g.name,'rank-game/'+Number(g.appid))}</div>)}</section>:null;
}
