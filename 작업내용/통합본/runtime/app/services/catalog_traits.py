"""Recommendation metadata derived from the actual DB row, not invented defaults."""
import re
from app.services.recommender import AXES, SIGNALS

ALIASES = {
    '액션':'action', '어드벤처':'adventure', '탐험':'exploration', '전략':'strategy',
    '롤 플레잉':'rpg', '롤플레잉':'rpg', 'role-playing (rpg)':'rpg', 'role playing':'rpg',
    '시뮬레이션':'simulation', 'simulator':'simulation', '인디':'indie', '캐주얼':'casual',
    '슈팅':'shooter', '퍼즐':'puzzle', '스포츠':'sports', 'sport':'sports', '레이싱':'racing',
    '플랫포머':'platformer', 'platform':'platformer', '오픈 월드':'open world', '오픈월드':'open world',
    '스토리 풍부':'story rich', '풍부한 스토리':'story rich', '싱글 플레이어':'singleplayer',
    '싱글 플레이':'singleplayer', 'single-player':'singleplayer', 'single player':'singleplayer',
    'single-player only':'singleplayer', '멀티플레이어':'multiplayer', 'multi-player':'multiplayer',
    '협동':'co-op', '온라인 협동':'co-op', 'co-operative':'co-op', 'online co-op':'co-op',
    'shared/split screen co-op':'co-op', 'lan co-op':'co-op', '온라인 pvp':'pvp', 'online pvp':'pvp',
    'shared/split screen pvp':'pvp', '경쟁':'competitive', '공포':'horror', '고어':'gore',
    '소울라이크':'soulslike', 'souls-like':'soulslike', '로그라이크':'roguelike', 'rogue-like':'roguelike',
    '힐링':'relaxing', '턴제':'turn-based', '애니':'anime', '애니메이션':'anime', '픽셀 그래픽':'pixel graphics',
    '픽셀 아트':'pixel graphics', 'pixel art':'pixel graphics', '현실적':'realistic', '귀여운':'cute',
    '1인칭':'first person', 'first-person':'first person', '3인칭':'third person', 'third-person':'third person',
    '탑다운':'top-down', 'bird view / isometric':'top-down', 'isometric':'top-down', 'side view':'2d',
    '노가다':'grindy', '반복 작업':'grindy', '무료 플레이':'free to play', 'free-to-play':'free to play',
    '대규모 멀티플레이어':'massively multiplayer', '판타지':'fantasy', '공상과학':'science fiction',
    'competitve':'competitive', 'esports':'e-sports', 'campaigncoop':'co-op', 'onlinecoop':'co-op', 'offlinecoop':'co-op', 'lancoop':'co-op',
    'story driven':'story rich', 'branching storyline':'choices matter', 'realism':'realistic',
}
EXTRA = {
    'cinematic':{'emotion':90}, 'drama':{'emotion':85}, 'choices matter':{'emotion':90,'strategy':70},
    'multiple endings':{'emotion':85,'exploration':75}, 'action-adventure':{'physical':78,'exploration':80},
    'stealth':{'strategy':75,'physical':65}, 'boss fight':{'physical':85}, 'melee':{'physical':80},
    'farming':{'comfort':90,'exploration':65}, 'city builder':{'strategy':85,'comfort':65},
    'collectathon':{'exploration':90}, 'point-and-click':{'physical':15,'strategy':75},
    'point & click':{'physical':15,'strategy':75}, 'visual novel':{'emotion':95,'physical':5},
    'playable without timed input':{'physical':20,'comfort':75}, 'idle':{'physical':10,'comfort':80},
    'music':{'physical':75}, 'rhythm':{'physical':90}, 'puzzle':{'strategy':85,'comfort':65},
    'management':{'strategy':80}, 'life simulation':{'comfort':85,'exploration':65}, 'tycoon':{'strategy':85},
    'tactical turn-based combat':{'strategy':95,'physical':15}, 'turn-based rpg':{'strategy':88,'physical':15},
    'side quests':{'exploration':80,'emotion':75}, 'emotional':{'emotion':85},
}

def canonical(value):
    text = re.sub(r'\s+', ' ', value.strip().casefold())
    return ALIASES.get(text, text)

def _names(data, field, label='name'):
    return [x[label] for x in (data.get(field) or []) if isinstance(x,dict) and isinstance(x.get(label),str)]

def traits(row):
    source = row.get('source_data') or {}
    export = source.get('team_export') or {}
    steam = source.get('steam_refresh') or {}
    igdb = source.get('igdb_refresh') or {}
    genres = list(row.get('genres') or []) + _names(steam,'genres','description') + _names(igdb,'genres')
    tags = list(row.get('tags') or []) + _names(steam,'categories','description')
    for field in ('themes','keywords','game_modes','player_perspectives'):
        tags += _names(igdb,field)
    for field in ('steam_genres','igdb_genres'):
        genres += str(export.get(field) or '').split(' | ')
    for field in ('steam_categories','igdb_themes','igdb_keywords','igdb_game_modes','igdb_player_perspectives','igdb_multiplayer_modes'):
        tags += str(export.get(field) or '').split(' | ')
    tokens = {canonical(t) for t in genres+tags if isinstance(t,str) and t.strip()}
    # Generic store labels are not play-style evidence; deduplicate aliases and prefer specific evidence.
    signals = {**SIGNALS, **EXTRA}
    signals = {k:v for k,v in signals.items() if k not in ('indie','singleplayer','multiplayer','playable without timed input')}
    axes, coverage = [], []
    for axis in AXES:
        vals = [signals[t][axis] for t in sorted(tokens) if axis in signals.get(t,{})]
        # Strong specific signals should not be washed out by generic genre labels.
        high = [v for v in vals if v >= 80]
        axes.append(round(sum(high or vals)/len(high or vals),1) if vals else 50)
        coverage.append(bool(vals))
    modes = [mode for mode,keys in [('solo',{'singleplayer'}),('coop',{'co-op'}),('pvp',{'pvp','competitive','e-sports','battle royale','moba'})] if tokens & keys]
    if modes == ['solo']:
        axes[5],coverage[5]=20,True
    elif 'pvp' in modes:
        axes[5],coverage[5]=(max(axes[5],85) if 'solo' not in modes or tokens & {'competitive','e-sports','battle royale','moba'} else min(axes[5],65)),True
    risks = [risk for risk,keys in {
        'motion':{'first person','third person','3d'},'grind':{'grindy','grinding'},
        'monetization':{'in-app purchases','microtransactions','gacha'},'complex':{'complex','complexity','4x'},
        'pvp':{'pvp','competitive','e-sports','battle royale','moba'},'horror':{'horror','psychological horror','gore'},
        'difficulty':{'difficult','soulslike'},'gore':{'gore','bloody'},'mature':{'mature','nudity','sexual content'},
        'text':{'visual novel','text-heavy'},'ads':{'advertising'},'flash':{'photosensitivity'}
    }.items() if tokens & keys]
    visuals = [v for v,keys in [('real',{'realistic','photorealistic'}),('anime',{'anime'}),('pixel',{'pixel graphics'}),('casual',{'cute','cartoon','cartoony','cozy'})] if tokens & keys]
    cameras = [v for v,keys in [('first',{'first person'}),('third',{'third person'}),('top',{'top-down'}),('two',{'2d','side-scroller'})] if tokens & keys]
    coming = (steam.get('release_date') or {}).get('coming_soon',export.get('steam_coming_soon'))
    return dict(axes=axes,axisCoverage=coverage,traits=sorted(tokens),canonicalGenres=sorted({canonical(t) for t in genres if isinstance(t,str) and t.strip()}),risks=risks,social=modes,visuals=visuals,cameras=cameras,comingSoon=str(coming).lower()=='true',classification='db-derived')
