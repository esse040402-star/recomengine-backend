// Structural test of the shipped JavaScript, not a browser rendering test.
import fs from 'node:fs';import vm from 'node:vm';import assert from 'node:assert/strict';import path from 'node:path';
import ASSETS from '../src/data/generated/prototypeAssets.generated.js';
import {resolveRoute} from '../src/utils/routes.js';
const team=JSON.parse(fs.readFileSync('src/data/generated/teamBrowse.json'));const existing=JSON.parse(fs.readFileSync('src/data/generated/gameDetails.json'));const snapshot=JSON.parse(fs.readFileSync('src/data/generated/marketSnapshot.json'));
const file=fs.readdirSync('dist/assets').find(f=>/^index-.*\.js$/.test(f));const bundle=fs.readFileSync('dist/assets/'+file,'utf8');
const code=bundle.slice(bundle.indexOf('const newsV2_tabs'),bundle.indexOf('var Ni=s({savedGames:'));
const tree=(type,props,...children)=>({type,props:props||{},children});const P='image';
const context=vm.createContext({v:{createElement:tree,useState:x=>[x,()=>{}],useEffect:()=>{}},P});
vm.runInContext(code+';globalThis.renderNews=ji;globalThis.card=Mi;',context);
const games=team.games,details=Object.fromEntries(games.map(g=>[g.id,{...team.details[g.id],...existing[g.id]}]));
const game=id=>games.find(g=>g.id===id),gameImage=id=>ASSETS[id]?.card||team.assets[id]?.card||details[id]?.header||'/assets/image-fallback.svg';
const ctx={CATALOG:games,GAME_DETAILS:details,game,gameImage,market:snapshot,marketDates:{news:snapshot.capturedAt},newsDatesByGame:{},newsTab:'all',marketOnline:false,marketDate:x=>x,marketStamp:()=>null,btn:(label,action,cls,extra)=>tree('button',{label,action,cls,extra}),routeBtn:(label,route)=>tree('button',{label,route}),link:(url,label)=>tree('a',{url,label}),safeSteamImage:url=>url||'',safeSteamURL:(url,fallback)=>url||fallback,marketPrice:item=>`${item.price/100}원`};
const flatten=x=>Array.isArray(x)?x.flatMap(flatten):x&&typeof x==='object'?[x,...(x.children||[]).flatMap(flatten)]:[];
const imgFiles=[];let total=0,known=0,external=0;
for(const tab of ['all','updates','new','sale']){
 ctx.newsTab=tab;const component=context.renderNews(ctx);assert.equal(typeof component.type,'function','news page must render actual React component');const nodes=flatten(component.type(component.props));const cards=nodes.filter(n=>n.type==='article');const sections=nodes.filter(n=>n.type==='section');assert.equal(sections.length,tab==='all'?3:1);if(tab==='all')continue;
 for(const card of cards){total++;const flat=flatten(card);const image=flat.find(n=>n.type==='image');assert.ok(image?.props.src);let src=image.props.src;imgFiles.push({tab,src,exists:src.startsWith('/')?fs.existsSync('dist'+src):null});if(src.startsWith('/'))assert.ok(fs.existsSync('dist'+src),src);const btn=flat.find(n=>n.type==='button'&&n.props.label==='게임 상세보기');assert.ok(btn);const id=btn.props.extra?.match(/data-id="([^"]+)"/)?.[1];let route;if(id){known++;route='game/'+id;assert.ok(game(id));assert.ok(details[id]);assert.ok(details[id].description||details[id].header); }else{external++;route=btn.props.route;assert.match(route,/^rank-game\/\d+$/)}assert.equal(resolveRoute(route,{state:{quick:{completed:true}},gameExists:game}),route);if(tab==='sale'){assert.equal(flat.filter(n=>n.type==='del').length,1);assert.equal(flat.filter(n=>n.props.className==='news-discount').length,1);assert.equal(flat.filter(n=>n.props.className==='news-saving').length,1);}}
 console.log(tab,cards.length);
}
assert.equal(total,38);assert.equal(known,34);assert.equal(external,4);console.log('38 card route structures:',known,'team detail,',external,'external detail');console.log('Image sources:',imgFiles.filter(x=>x.exists).length,'local,',imgFiles.filter(x=>x.exists===null).length,'remote');fs.writeFileSync('../tests/news_image_sources.json',JSON.stringify(imgFiles,null,2));
