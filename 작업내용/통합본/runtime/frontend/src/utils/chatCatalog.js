// Browser catalog is loaded from the same DB before rendering the app.
const editions=/(?:\s*[:–—-]\s*|\s+)(?:complete edition|game of the year edition|goty edition|director['’]?s cut|definitive edition|standard edition|remastered|remaster|remastered edition|enhanced edition|ultimate edition|deluxe edition|premium edition|gold edition|revolution)\s*$/i;
const clean=s=>String(s||'').replace(/[™®©]/g,'');
const key=s=>clean(s).normalize('NFKD').replace(/\p{M}/gu,'').normalize('NFC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
const edition=s=>key(clean(s).replace(editions,''));
const roman={ii:'2',iii:'3',iv:'4',v:'5',vi:'6',vii:'7',viii:'8',ix:'9',x:'10'};
const number=s=>edition(clean(s).replace(/\b(?:II|III|IV|V|VI|VII|VIII|IX|X)\b/gi,m=>roman[m.toLowerCase()]));
export function resolveChatCatalogGame(game,catalog){
  const app=String(game.steam_app_id||'');
  const direct=catalog.find(g=>String(g.id)===String(game.id)||(app&&String(g.app)===app));
  if(direct)return direct;
  // A verified AppID is authoritative; never replace it with a different title match.
  if(app)return null;
  for(const norm of [key,edition,number]){
    const target=norm(game.title);
    if(!target)continue;
    const hits=catalog.filter(g=>[g.title,g.name].some(n=>norm(n)===target));
    if(hits.length)return new Set(hits.map(g=>String(g.app||g.id))).size===1?hits[0]:null;
  }
  return null;
}
