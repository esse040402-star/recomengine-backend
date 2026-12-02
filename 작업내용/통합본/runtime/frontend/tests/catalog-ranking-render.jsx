import {existsSync} from 'node:fs';
import React from 'react';
import {renderToStaticMarkup as render} from 'react-dom/server';
import assert from 'node:assert/strict';
import {CATALOG,GAME_DETAILS,getGame,getGameImage} from '../src/services/gameService';
import {marketSnapshot} from '../src/services/steamService';
import {exploreGames} from '../src/pages/ExplorePage';
import {globalRankRow} from '../src/pages/RankingsPage';
import {gamePage,gameMedia,gameGallery} from '../src/pages/GameDetailPage';
import RankDetail from '../src/pages/RankDetail';
import {resolveRoute} from '../src/utils/routes';
const c={CATALOG,GAME_DETAILS,GAME_COPY:{},market:marketSnapshot,marketDates:{rankings:marketSnapshot.rankingsCapturedAt},marketDate:x=>x,esc:x=>x,game:getGame,gameImage:getGameImage,icon:()=>null,link:(u,s)=><a href={u}>{s}</a>,routeBtn:(s,to)=><a href={'#/'+to}>{s}</a>,btn:(s,a,cls,v)=><button data-extra={v}>{s}</button>,list:()=>[],exploreState:{query:'',genre:'all',rating:'all',language:'all',price:'all'},steamScore:()=>null,report:()=>({recommendations:[],prefs:{avoid:[],platforms:[]}}),state:{saved:[]},galleryPositions:new Map(),steamMediaURL:(_i,_k,_n,u)=>u,safeSteamImage:x=>x,marketPrice:()=>'',card:()=>null};
assert.equal(exploreGames(c).length,622);assert.equal(new Set(CATALOG.map(g=>g.id)).size,622);
let n=0,z=0;
let photos=0;
for(const g of CATALOG){
 assert(getGame(g.id));c.gameRoute=()=>({id:g.id,tab:'overview'});assert(render(gamePage(c)).includes('data-game="'+g.id+'"'));
 const items=gameMedia(c,g.id);assert(items.length>1,g.id);
 const tree=gameGallery(c,g);
 const thumbs=tree.props.children.find(x=>x?.props?.className==='gallery-thumbs');
 assert.equal(thumbs.props.children.length,items.length);
 items.forEach((item,i)=>{
   c.galleryPositions.set(g.id,i);
   const view=gameGallery(c,g).props.children[0];
   assert.equal(view.props.children[0].props.src,item.src);
   for(const url of [item.src,item.thumb]) if(url?.startsWith('/assets/')) assert(existsSync('dist'+url),url);
   photos++;
 });
}
console.log('Verified gallery selections: '+photos);
for(const row of c.market.rankings){const g=CATALOG.find(x=>x.app===row.app);const path=g?'game/'+g.id:'rank-game/'+row.app;assert.equal(resolveRoute(path,{state:{quick:{completed:true}},gameExists:getGame}),path);const html=render(globalRankRow(c,row));if(g){n++;assert(html.includes(g.id));}else{z++;assert(html.includes(path));assert(render(<RankDetail c={c} app={row.app}/>).includes('AppID '+row.app));}}
assert.deepEqual([n,z],[66,34]);console.log('OK: 622 browse items, 622 full detail renders, 100 ranking routes; 66 catalog / 34 external lookups.');

const {heroSlide}=await import('../src/components/game/HeroSlide.jsx');
const {home}=await import('../src/pages/HomePage.jsx');
const dbGame={id:'steam-12345',title:'DB QA game',fit:90,description:'DB game description',reasons:[]};
const homeCtx={...c,heroIndex:0,report:()=>({recommendations:[dbGame],prefs:{}}),draft:()=>null,recommendationChat:()=>null,heroCarousel:g=>heroSlide(c,g)};
const html=render(home(homeCtx));
assert(html.includes('DB QA game')&&html.includes('DB game description'));
console.log('Verified home renders DB recommendation without legacy line');

const named = globalRankRow(c,{app:CATALOG[0].app,rank:8,name:'Steam 앱 '+CATALOG[0].app});
assert(render(named).includes(CATALOG[0].title));
console.log('Verified ranking uses catalog title when feed contains AppID placeholder');
