// Structural rendering of the shipped bundle with simple React element descriptors.
import fs from 'node:fs';import vm from 'node:vm';import assert from 'node:assert/strict';
import ASSETS from '../src/data/generated/prototypeAssets.generated.js';
import {collectMedia,mediaKey} from '../src/utils/gameMedia.js';
import {resolveRoute} from '../src/utils/routes.js';
const read=name=>JSON.parse(fs.readFileSync('src/data/generated/'+name+'.json','utf8'));
const team=read('teamBrowse'),existing=read('gameDetails'),stored=read('teamGallery'),market=read('marketSnapshot');
const bundle=fs.readFileSync('dist/assets/'+fs.readdirSync('dist/assets').find(f=>/^index-.*\.js$/.test(f)),'utf8');
const elem=(type,props,...children)=>({type,props:props||{},children:children.length?children:props?.children});
const v={Children:{toArray:x=>x},createElement:elem,useState:x=>[x,()=>{}]};const N={jsx:elem,jsxs:elem,Fragment:'fragment'};
const context=vm.createContext({v,N,P:'image'});
vm.runInContext(bundle.slice(bundle.indexOf('function Ki('),bundle.indexOf('var na=s({card:'))+';globalThis.renderPage=Ki;globalThis.getMedia=Zi;',context);
const rankCode=bundle.slice(bundle.indexOf('function finalRankGallery('),bundle.indexOf('(0,In.createRoot)(document.getElementById(`root`))'));
vm.runInContext(rankCode+';globalThis.renderRankGallery=finalRankGallery;',context);
const game=id=>team.games.find(g=>g.id===id);const details=Object.fromEntries(team.games.map(g=>[g.id,{...team.details[g.id],...existing[g.id]}]));
const gameImage=(id,kind='card')=>ASSETS[id]?.[kind]||ASSETS[id]?.card||team.assets[id]?.[kind]||details[id]?.header||'/assets/image-fallback.svg';
const ctx={CATALOG:team.games,GAME_DETAILS:details,GAME_COPY:{},game,gameImage,market,esc:x=>x,icon:()=>null,btn:(label,action,cls,extra)=>elem('button',{action,cls,extra},label),link:(url,label)=>elem('a',{url},label),routeBtn:(label,route)=>elem('button',{route},label),galleryPositions:new Map(),report:()=>({recommendations:[],prefs:{avoid:[],platforms:[]}}),list:()=>[],steamScore:()=>null,marketPrice:()=>'',marketDate:x=>x,state:{saved:[]},card:()=>null,marketOnline:false,reviewsScreen:()=>elem('reviews',{})};
const flat=x=>Array.isArray(x)?x.flatMap(flat):x&&typeof x==='object'?[x,...flat(x.children)]:[];
const paths=new Set(),remote=new Set(),report=[];
function checkURL(u){if(!u)return;if(u.startsWith('/assets/')){assert.ok(fs.existsSync('dist'+u),u);paths.add(u)}else {assert.equal(new URL(u).protocol,'https:');remote.add(u)}}
for(const g of team.games){
 const id=g.id; assert.equal(resolveRoute('game/'+id,{state:{quick:{completed:true}},gameExists:game}),'game/'+id);
 const expected=collectMedia(g.title,stored[id],details[id].screenshots||[],details[id].artworks||[],[{src:details[id].header,alt:g.title+' Steam 대표 이미지'},{src:gameImage(id,'hero'),alt:g.title+' 대표 아트'},{src:gameImage(id),alt:g.title+' 대표 이미지'}]);
 const actual=Array.from(context.getMedia(ctx,id));assert.deepEqual(actual.map(x=>x.src),expected.map(x=>x.src),id);assert.ok(actual.length>1,id);
 const keys=new Set(actual.map(x=>mediaKey(x.source||x.src)));for(const x of stored[id])assert.ok(keys.has(mediaKey(x.source||x.src)),id+' '+x.src);
 for(const m of actual){checkURL(m.src);checkURL(m.thumb);checkURL(m.source)}
 for(const tab of ['overview','reviews','requirements']){ctx.gameRoute=()=>({id,tab});const tree=context.renderPage(ctx);assert.equal(tree.props['data-game'],id);const nodes=flat(tree);assert.equal(nodes.filter(n=>n.props.cls==='gallery-thumb').length,actual.length,id+' '+tab);}
 ctx.gameRoute=()=>({id,tab:'overview'});for(let i=0;i<actual.length;i++){ctx.galleryPositions.set(id,i);const tree=context.renderPage(ctx);const img=flat(tree).find(x=>x.props.id==='gallery-image');assert.equal(img.props.src,actual[i].src,id+' '+i)}ctx.galleryPositions.delete(id);
 report.push({id,app:g.app,title:g.title,stored:stored[id].length,rendered:actual.length});
}
const added=Array.from({length:25},(_,i)=>({src:'https://example.invalid/fixture-'+i+'.jpg',alt:'fixture '+i}));const testId=team.games.find(g=>!existing[g.id]?.screenshots?.length).id;const old=details[testId];details[testId]={...old,screenshots:added};const extended=context.getMedia(ctx,testId);assert.ok(added.every(m=>extended.some(x=>x.src===m.src)));details[testId]=old;
const external=context.renderRankGallery({c:ctx,title:'외부 테스트 게임',details:{screenshots:added},image:'https://example.invalid/header.jpg'});assert.equal(flat(external).filter(n=>n.props.className==='gallery-thumb').length,26);
const rankings=market.rankings.map(r=>{const g=team.games.find(g=>g.app===r.app);const route=g?'game/'+g.id:'rank-game/'+r.app;assert.equal(resolveRoute(route,{state:{quick:{completed:true}},gameExists:game}),route);return {app:r.app,route}});assert.equal(rankings.length,100);
const summary={games:report.length,detailTabRenders:report.length*3,selectedImageRenders:report.reduce((n,r)=>n+r.rendered,0),minimumGallery:Math.min(...report.map(r=>r.rendered)),maximumGallery:Math.max(...report.map(r=>r.rendered)),localUniquePaths:paths.size,remoteUniqueURLs:remote.size,rankingRoutes:rankings.length,liveFixtureImages:25,externalFixtureImages:26,remoteNetworkVerified:false};fs.writeFileSync('../tests/gallery_structural_result.json',JSON.stringify({summary,games:report,rankings},null,2));console.log(JSON.stringify(summary,null,2));
