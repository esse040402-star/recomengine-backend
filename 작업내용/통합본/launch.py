"""Local launcher. Bind loopback; let Windows select an available port."""
from pathlib import Path
import os, sys, socket, threading, webbrowser, time
import uvicorn
root=Path(__file__).resolve().parent
live='--supabase' in sys.argv
os.environ['USE_MOCK_DB']='false' if live else 'true'
info='--game-info' in sys.argv
directory=(root/'team'/'새작업물'/'게임정보_API테스트') if info else root/'runtime'
os.chdir(directory)
sys.path.insert(0,str(directory))
if not live and not info:
    os.environ['LOCAL_DB_CATALOG']='1'
    from app.db import get_supabase
    from app.services.catalog_refresh import read_team,seed
    from uuid import uuid4
    import json
    manifest=root/'additional_steam'/'additional_media.json'
    media={int(r['steam_app_id']):r.get('screenshots',[]) for r in json.loads(manifest.read_text(encoding='utf-8'))}
    games=[]
    for row in read_team(allow_shared_igdb=True).values():
        record=dict(seed(row),id=str(uuid4()))
        if record['steam_app_id'] in media:
            record['source_data']['steam_refresh']={'screenshots':media[record['steam_app_id']]}
        games.append(record)
    get_supabase().tables['games']=games
    from app.local_traits import load_local_traits
    load_local_traits(get_supabase())
sock=socket.socket();sock.bind(('127.0.0.1',8011 if info else 8010));sock.listen(128)
url='http://127.0.0.1:'+str(sock.getsockname()[1])+'/'
server=uvicorn.Server(uvicorn.Config('main:app' if info else 'app.main:app',log_level='info'))
def show():
    for _ in range(240):
        if server.started:
            print(url,flush=True);webbrowser.open(url);return
        time.sleep(.25)
threading.Thread(target=show,daemon=True).start()
server.run(sockets=[sock])
