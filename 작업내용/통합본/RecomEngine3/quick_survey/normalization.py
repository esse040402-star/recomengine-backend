"""Versioned factual vocabulary; aliases merge, absent evidence stays unknown."""
import re

VERSION = 'game-facts-1.1.0'
GROUPS = {
 'genre:action':['Action','액션'], 'genre:adventure':['Adventure','어드벤처'],
 'genre:rpg':['RPG','Role-playing (RPG)','Role Playing','롤 플레잉'],
 'genre:strategy':['Strategy','전략'], 'genre:simulation':['Simulator','Simulation','시뮬레이션'],
 'genre:shooter':['Shooter','슈팅'], 'tag:puzzle':['Puzzle','퍼즐'],
 'tag:story_rich':['Story Rich','스토리 풍부'], 'tag:open_world':['Open World','오픈 월드','오픈월드'],
 'tag:building':['Building','건설','City Builder','도시 건설'],
 'tag:realistic':['Realistic','현실적'], 'tag:anime':['Anime','애니'],
 'tag:pixel_graphics':['Pixel Graphics','픽셀 그래픽'], 'tag:cute':['Cute','귀여운'],
 'tag:turn_based':['Turn-Based','Turn based','Turn-based strategy (TBS)','턴제'],
 'tag:point_and_click':['Point-and-click','Point & Click','포인트 앤 클릭'],
 'tag:difficult':['Difficult','어려운'], 'tag:grindy':['Grindy','노가다'],
 'category:single_player':['Singleplayer','Single player','싱글 플레이어'],
 'category:co_op':['Co-op','Co-operative','Online Co-op','협동','온라인 협동'],
 'category:multiplayer':['Multiplayer','Multi-player','멀티플레이어'],
 'category:pvp':['PvP','Online PvP','온라인 PvP'],
 'perspective:first_person':['First person','First-Person','1인칭'],
 'perspective:third_person':['Third person','Third-Person','3인칭'],
 'tag:3d':['3D'], 'tag:2d':['2D'],
}
GROUPS.update({'tag:horror': ['Horror', '공포'], 'tag:gore': ['Gore', '고어'], 'tag:souls_like': ['Souls-like', '소울라이크'], 'tag:roguelike': ['Roguelike', 'Rogue-like', '로그라이크'], 'tag:relaxing': ['Relaxing', '힐링'], 'tag:destruction': ['Destruction', '파괴'], 'tag:side_scroller': ['Side-scroller', 'Side Scroller', '횡스크롤'], 'tag:character_customization': ['Character Customization', '캐릭터 커스터마이즈'], 'tag:competitive': ['Competitive', '경쟁'], 'tag:exploration': ['Exploration', '탐험'], 'tag:collectathon': ['Collectathon', '수집'], 'tag:multiple_endings': ['Multiple Endings', '여러 엔딩'], 'tag:fantasy': ['Fantasy', '판타지'], 'tag:sci_fi': ['Science fiction', 'Sci-fi', '공상과학'], 'tag:cyberpunk': ['Cyberpunk', '사이버펑크'], 'tag:post_apocalyptic': ['Post-apocalyptic', '포스트아포칼립스'], 'tag:dark_fantasy': ['Dark Fantasy', '다크 판타지'], 'tag:mystery': ['Mystery', '미스터리'], 'tag:historical': ['Historical', '역사'], 'tag:military': ['Military', '군사'], 'tag:cinematic': ['Cinematic', '영화 같은'], 'tag:choices_matter': ['Choices Matter', '선택의 중요성'], 'tag:visual_novel': ['Visual Novel', '비주얼 노벨'], 'tag:idle': ['Idle', '방치형'], 'tag:farming': ['Farming Sim', 'Farming', '농사'], 'tag:hidden_object': ['Hidden Object', '숨은 그림 찾기'], 'tag:word_game': ['Word Game', '단어 게임'], 'tag:casual': ['Casual', '캐주얼'], 'tag:nature': ['Nature', '자연'], 'tag:space': ['Space', '우주'], 'perspective:top_down': ['Bird view / Isometric', 'Top-Down', 'Isometric', '탑다운', '등각']})

def key(s): return re.sub(r'[^\w]+','',s.casefold())
ALIASES={key(s):code for code, names in GROUPS.items() for s in names}
ALIASES.update({key(x):'category:co_op' for x in ('campaigncoop','onlinecoop','offlinecoop','lancoop','shared/split screen co-op','LAN Co-op')})
# Only survey dimensions with defined weights can receive points.
import json
from pathlib import Path
for entry in json.loads((Path(__file__).parent/'data/vocabulary.json').read_text(encoding='utf-8'))['entries']:
    if entry['code'] in GROUPS and entry.get('score_eligible'):
        for label in entry['aliases']:
            ALIASES.setdefault(key(label),entry['code'])
CATEGORY_IDS={2:'category:single_player',1:'category:multiplayer',9:'category:co_op',38:'category:co_op',39:'category:co_op',49:'category:pvp',36:'category:pvp',37:'category:pvp'}

def normalize(payload):
    steam=payload.get('steam') or {}
    igdb=payload.get('igdb') or {}
    game=(igdb.get('game') or {}) if igdb.get('status')=='ok' else {}
    evidence={}; unmapped=[]
    def add(code,source,value):
        item={'source':source,'value':value}
        if item not in evidence.setdefault(code,[]): evidence[code].append(item)
    def named(value,source):
        code=ALIASES.get(key(value))
        if code: add(code,source,value)
        else: unmapped.append({'source':source,'value':value})
    for row in steam.get('genres',[]): named(row['description'],'steam.genres')
    for row in steam.get('categories',[]):
        code=CATEGORY_IDS.get(row['id'])
        if code: add(code,'steam.categories',row['description'])
        else: named(row['description'],'steam.categories')
    for value in (payload.get('steam_tags') or {}).get('values',[]): named(value,'steam.store_tags')
    for field in ('genres','themes','keywords','game_modes','player_perspectives','multiplayer_modes'):
        for row in game.get(field,[]): named(row['name'],'igdb.'+field)
    platforms=set()
    if any(steam.get('platforms',{}).values()): platforms.add('pc')
    for row in game.get('platforms',[]):
        name=row['name'].lower()
        if name in ('pc (microsoft windows)','linux','mac'): platforms.add('pc')
        elif any(s in name for s in ('playstation','xbox','nintendo','wii','gamecube')): platforms.add('console')
        elif name in ('android','ios'): platforms.add('mobile')
    supported=platforms & {'pc','console'}
    price=steam.get('price_overview') or {}
    times=igdb.get('time_to_beat_seconds') or []
    return {'schema_version':VERSION,'appid':payload.get('appid'),'name':steam.get('name') or game.get('name'),
        'codes':sorted(evidence),'evidence':evidence,'unmapped':unmapped,
        'platforms':sorted(supported),'excluded_platforms':sorted(platforms- supported),
        'recommendable':bool(supported) and steam.get('type')=='game',
        'price':{'currency':price.get('currency'),'amount':price['final']/100 if 'final' in price else (0 if steam.get('is_free') else None),'source':'steam'},
        'requirements':steam.get('pc_requirements') or {},
        'completion_hours':[{k:(v/3600 if k in ('hastily','normally','completely') else v) for k,v in t.items()} for t in times],
        'session_minutes':None,'hardware_tier':None,
        'ratings':{'igdb_user':game.get('rating'),'igdb_total':game.get('total_rating'),'steam_reviews':(payload.get('reviews') or {}).get('query_summary')},
        'source_status':{'steam':'ok' if steam else 'missing','igdb':igdb.get('status','missing')},
        'unknown_fields':['session_minutes','hardware_tier','motion_intensity','monetization_pressure','complexity']}
