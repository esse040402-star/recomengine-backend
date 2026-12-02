import team from '../data/generated/teamBrowse.json';
let CATALOG=team.games;
import existing from '../data/generated/gameDetails.json';
import ASSETS from '../data/generated/prototypeAssets.generated';
let GAME_DETAILS=Object.fromEntries(CATALOG.map(g=>[g.id,{...team.details[g.id],...existing[g.id]}]));
export {CATALOG,GAME_DETAILS,ASSETS};
let byId=new Map(CATALOG.map(g=>[g.id,g]));
export const getGame=id=>byId.get(id);
export const getGameImage=(id,kind='card')=>(dbMode ? GAME_DETAILS[id]?.header||'/assets/image-fallback.svg' : null)||ASSETS[id]?.[kind]||ASSETS[id]?.card||team.assets[id]?.[kind]||GAME_DETAILS[id]?.header||'/assets/image-fallback.svg';
// TODO: FastAPI → RAWG / IGDB / Steam 의 응답을 이 경계에서 공통 DTO로 변환합니다.
export async function getGameDetails(id){return GAME_DETAILS[id]||null;}

export let dbMode=false;
export async function loadBrowserCatalog(){
 const r=await fetch('/api/browser-catalog',{cache:'no-store'});
 if(!r.ok) throw new Error('게임 목록 API 오류');
 const d=await r.json();
 if(d.mode!=='db')return;
 const ids=new Map(team.games.map(g=>[g.app,g.id]));
 dbMode=true;
 CATALOG=d.games.map(g=>({...g,id:ids.get(g.app)||g.id}));
 byId=new Map(CATALOG.map(g=>[g.id,g]));
 GAME_DETAILS=Object.fromEntries(d.games.map(g=>[ids.get(g.app)||g.id,d.details[g.id]]));
}
