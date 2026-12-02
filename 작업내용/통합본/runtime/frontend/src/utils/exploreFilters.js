const aliases={
 action:'액션',adventure:'어드벤처',arcade:'아케이드','card & board game':'카드·보드',casual:'캐주얼','early access':'앞서 해보기',fighting:'격투','free to play':'무료 플레이',"hack and slash/beat 'em up":'핵앤슬래시·벨트스크롤',indie:'인디',moba:'멀티플레이어 온라인 배틀 아레나','massively multiplayer':'대규모 멀티플레이어',music:'음악',pinball:'핀볼',platform:'플랫포머','point-and-click':'포인트 앤 클릭',puzzle:'퍼즐','quiz/trivia':'퀴즈',rpg:'롤플레잉','role-playing (rpg)':'롤플레잉',racing:'레이싱','real time strategy (rts)':'실시간 전략',shooter:'슈팅',simulation:'시뮬레이션',simulator:'시뮬레이션',sport:'스포츠',sports:'스포츠',strategy:'전략',tactical:'전술','turn-based strategy (tbs)':'턴제 전략','visual novel':'비주얼 노벨'
};
export const genresKo=values=>[...new Set((values||[]).map(v=>aliases[String(v).trim().toLowerCase()]||(/[가-힣]/.test(v)?v:'기타')))];
export function sentimentOf(r){
 if(!r||!Number.isFinite(r.positive)||!Number.isFinite(r.negative)||!(r.total>0)||r.positive===r.negative)return null;
 return r.positive>r.negative?'positive':'negative';
}
export function priceMatch(type,d){
 if(type==='all')return true;
 if(type==='sale')return d.price?.discount>0;
 if(type==='free')return d.price?.discount>0?false:d.price?.price!=null?d.price.price===0:d.isFree===true;
 return false;
}
