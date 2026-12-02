import {useState,useEffect,useRef} from 'react';
import {apiEnabled} from '../services/transport';
import {marketSnapshot,getStatus,getMarket,getReviews,getDetails} from '../services/steamService';
import {CATALOG,GAME_DETAILS} from '../services/gameService';
export default function useSteamData(route) {
  const [market,setMarket]=useState(()=>{const m=structuredClone(marketSnapshot);for(const g of CATALOG){const r=GAME_DETAILS[g.id]?.reviewSummary;if(r)m.reviews[g.id]=r;}return m;});
  const [online,setOnline]=useState(false),[busy,setBusy]=useState(null),[details,setDetails]=useState({});
  const [panels,setPanels]=useState({}),[dates,setDates]=useState({rankings:marketSnapshot.rankingsCapturedAt||marketSnapshot.capturedAt,news:marketSnapshot.capturedAt,reviews:{}}),[newsDates,setNewsDates]=useState({});
  const current=useRef({}),jobs=useRef({}),marketJob=useRef(null),detailJobs=useRef({});
  const panel=id=>current.current[id]||{filters:{sentiment:'all',language:'all',sort:'recent',days:'all'},live:null,cursor:null,count:12,busy:false,error:'',checkedAt:null};
  const update=(id,value)=>{current.current={...current.current,[id]:value};setPanels(current.current);};
  useEffect(()=>{
    if(!apiEnabled)return;
    const controller=new AbortController();
    getStatus({signal:controller.signal}).then(value=>{if(!controller.signal.aborted)setOnline(value?.feeds===true);}).catch(()=>{});
    return ()=>controller.abort();
  },[]);
  useEffect(()=>()=>{Object.values(jobs.current).forEach(x=>x.abort());Object.values(detailJobs.current).forEach(x=>x.abort());marketJob.current?.abort();},[]);
  const reviewId=route.match(/^game\/([a-z0-9-]+)\/reviews$/)?.[1] || (route.startsWith('rank-game/') ? 'steam-'+route.split('/')[1] : null);
  const summaryJobs=useRef({});
  async function refreshSummary(id){
    summaryJobs.current[id]?.abort();const ctl=new AbortController();summaryJobs.current[id]=ctl;
    update(id,{...panel(id),summaryBusy:true,summaryError:''});
    try{const r=await getMarket('reviews',id,ctl.signal);if(ctl.signal.aborted)return;
      setMarket(m=>({...m,reviews:{...m.reviews,[id]:r.data}}));setDates(d=>({...d,reviews:{...d.reviews,[id]:r.updatedAt}}));
      update(id,{...panel(id),summaryAt:r.updatedAt,summaryBusy:false});
    }catch(e){if(!ctl.signal.aborted)update(id,{...panel(id),summaryBusy:false,summaryError:e.message});}
  }
  useEffect(()=>{
    if(!reviewId||!apiEnabled)return;
    const refresh=()=>{const p=panel(reviewId);if(!document.hidden){
      if(!p.busy&&!p.expanded)void fetchReviews(reviewId);
      if(!p.summaryBusy)void refreshSummary(reviewId);
    }};
    void fetchReviews(reviewId);void refreshSummary(reviewId);
    const t=setInterval(refresh,60000);
    return ()=>{clearInterval(t);jobs.current[reviewId]?.abort();summaryJobs.current[reviewId]?.abort();};
  },[reviewId]);
  const [detailRefresh,setDetailRefresh]=useState(0);
  const gameId=route.match(/^game\/([a-z0-9-]+)/)?.[1];
  useEffect(()=>{
    if(!apiEnabled||!gameId)return;
    const controller=new AbortController();detailJobs.current[gameId]=controller;
    let pending=false;
    const refresh=()=>{if(pending||controller.signal.aborted)return;pending=true;getDetails(gameId,controller.signal).then(value=>{if(!controller.signal.aborted&&value?.details)setDetails(s=>({...s,[gameId]:value.details}));}).catch(()=>{}).finally(()=>{pending=false;});};
    refresh();const timer=setInterval(refresh,60000);
    return ()=>{clearInterval(timer);controller.abort();};
  },[gameId,online,detailRefresh]);
  useEffect(()=>{
    if(!apiEnabled||!online||route!=='rankings')return;
    const run=()=>{void refreshMarket('rankings').catch(()=>{});};run();
    const timer=setInterval(run,10*60*1000);
    return ()=>{clearInterval(timer);marketJob.current?.abort();};
  },[route,online]);
  async function refreshMarket(section,id) {
    marketJob.current?.abort();const controller=new AbortController();marketJob.current=controller;setBusy(section);
    try {
      const result=await getMarket(section,id,controller.signal);
      if(controller.signal.aborted)return;
      setMarket(old=>section==='rankings'?{...old,rankings:result.data}:section==='reviews'?{...old,reviews:{...old.reviews,[id]:result.data}}:{...old,...result.data,news:id?[...old.news.filter(x=>x.game!==id),...result.data.news]:result.data.news});
      if(section==='news'&&id)setNewsDates(s=>({...s,[id]:result.updatedAt}));
      else setDates(s=>section==='reviews'?{...s,reviews:{...s.reviews,[id]:result.updatedAt}}:{...s,[section]:result.updatedAt});
    }catch(error){if(!controller.signal.aborted)throw error;}
    finally{if(marketJob.current===controller)setBusy(null);}
  }
  async function fetchReviews(id,more=false,filters=panel(id).filters) {
    jobs.current[id]?.abort();const controller=new AbortController();jobs.current[id]=controller;
    const old=panel(id),cursor=more?old.cursor:'*';
    if(more&&!cursor)return;
    update(id,{...old,filters,busy:true,error:'',...(more?{}:{expanded:false})});
    try{
      const result=await getReviews(id,filters,cursor,controller.signal);
      if(controller.signal.aborted)return;
      const items=[...(more?old.live||[]:[]),...(result.items||[])];
      const unique=[...new Map(items.map(r=>[r.id||r.url,r])).values()];
      update(id,{...panel(id),live:unique,cursor:result.cursor&&result.cursor!==cursor&&result.items?.length?result.cursor:null,checkedAt:result.checkedAt,busy:false,expanded:more,count:unique.length});
    }catch(error){if(!controller.signal.aborted)update(id,{...panel(id),busy:false,error:error.message});}
  }
  function changeReview(id,key,value){
    const filters={...panel(id).filters,[key]:value};
    update(id,{...panel(id),filters,live:null,cursor:null,count:12,error:''});
    if(apiEnabled)void fetchReviews(id,false,filters);
  }
  function moreReviews(id){const p=panel(id);if(p.busy)return;if(p.cursor&&apiEnabled)void fetchReviews(id,true);else update(id,{...p,count:p.count+12});}
  return {market,online,busy,details,panels,dates,newsDates,panel,refreshMarket,refreshSummary,refreshDetails:()=>setDetailRefresh(n=>n+1),fetchReviews,changeReview,moreReviews};
}
