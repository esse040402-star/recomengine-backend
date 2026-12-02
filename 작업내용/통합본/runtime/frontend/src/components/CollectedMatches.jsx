import React,{useEffect,useState} from 'react';
import {request} from '../services/transport';
export default function CollectedMatches({track,answers}){
 const key=JSON.stringify({track,answers});const [data,set]=useState(null);
 useEffect(()=>{const ac=new AbortController();set(null);request('/api/local-catalog/recommend',{method:'POST',body:JSON.parse(key),signal:ac.signal}).then(x=>{if(!ac.signal.aborted)set(x)}).catch(e=>{if(!ac.signal.aborted)set({error:e.message})});return ()=>ac.abort()},[key]);
 return <section className="panel"><h2>수집된 게임에서 찾은 추천</h2>{!data?<p>설문 답변과 게임 정보를 비교하고 있어요.</p>:data.error?<p role="alert">{data.error}</p>:<><p>{data.collection.available}개 후보 기준 · 선택한 기기와 Steam·IGDB 분류를 비교한 결과입니다.</p>{data.games.length?<ol>{data.games.map(g=><li key={g.app_id}><a href={g.store_url} target="_blank" rel="noreferrer">{g.title}</a> · 가중치 충족률 {g.match_percent}%</li>)}</ol>:<p>조건에 맞는 게임이 없습니다.</p>}</>}</section>;
}
