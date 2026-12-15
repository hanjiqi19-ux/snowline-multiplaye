"""Snowline V22 casual multiplayer relay. Server owns lobby, clock, gates and contact events.
Client owns locomotion/air simulation; not an anti-cheat or authoritative physics server.
"""
import asyncio, json, math, os, re, secrets, time
from aiohttp import web, WSMsgType

ROOMS = {}
MAX_ROOMS = 100
MAX_PLAYERS = 8
DURATION = 600
GATES = [(d, i) for i, d in enumerate(range(55, 1020, 42)) if all(abs(d-j)>=42 for j in (360,770))]
def center(s): return 18*math.sin(s/138)-11*math.sin(s/57)+6*math.sin(s/310)
def width(s): return 18+3*math.sin(s/190)-(2 if 530<s<760 else 0)+(4 if 820<s<980 else 0)
def clock(): return time.monotonic()
def clamp(v,a,b): return max(a,min(b,v))
def number(v,a,b):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v): raise ValueError('invalid number')
    return clamp(float(v),a,b)
def code():
    while True:
        v=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
        if v not in ROOMS:return v

def player(ws,name):
    return dict(id=secrets.token_hex(6),ws=ws,name=name,ready=False,x=0,s=0,speed=0,yaw=0,air=0,phase=0,tilt=0,down=0,status='waiting',penalty=0,gates=0,gateindex=0,finish=None,last=clock(),slot=0)
def public(p): return {k:p[k] for k in ('id','name','ready','x','s','speed','yaw','air','phase','tilt','down','status','penalty','gates','finish','slot')}
def packet(r):
    now=clock()
    return dict(type='room',code=r['code'],kind=r['kind'],host=r['host'],phase=r['phase'],countdown=max(0,r.get('deadline',now)-now),elapsed=max(0,now-r.get('start',now)),players=[public(p) for p in r['players'].values()])
async def send(p,m):
    if not p['ws'].closed:
        try: await asyncio.wait_for(p['ws'].send_json(m), .6)
        except (Exception, asyncio.CancelledError): pass
async def broadcast(r,m=None):
    if m is None:m=packet(r)
    await asyncio.gather(*(send(p,m) for p in list(r['players'].values())))
def new_room(kind):
    if len(ROOMS)>=MAX_ROOMS:raise ValueError('服务器房间已满，请稍后再试')
    c=code();r=dict(code=c,kind=kind,host=None,phase='waiting',players={});ROOMS[c]=r;return r

def start_countdown(r):
    if r['phase']=='waiting' and 2<=len(r['players'])<=MAX_PLAYERS and all(p['ready'] for p in r['players'].values()):
        r['phase']='countdown';r['deadline']=clock()+5;return True
    return False

def reset_countdown(r):
    if r['phase']=='countdown':r['phase']='waiting';r.pop('deadline',None)

def maybe_done(r):
    if r['phase']=='running' and all(p['status'] in ('finished','dnf','offline') for p in r['players'].values()):r['phase']='done'

async def leave(r,p):
    if not r or not p:return
    if r['phase'] in ('running','done'):
        if p['status']!='finished':p['status']='offline';p['speed']=0
        maybe_done(r)
        if all(q['ws'].closed or q is p for q in r['players'].values()):ROOMS.pop(r['code'],None)
        else:await broadcast(r)
    else:
        r['players'].pop(p['id'],None);reset_countdown(r)
        if not r['players']:ROOMS.pop(r['code'],None);return
        if r['host']==p['id']:r['host']=next(iter(r['players']))
        if r['kind']=='match':start_countdown(r)
        await broadcast(r)

async def ticker(app):
    while True:
        await asyncio.sleep(.10)
        now=clock()
        for r in list(ROOMS.values()):
            if r['phase']=='countdown' and now>=r['deadline']:
                if len(r['players'])<2 or not all(p['ready'] for p in r['players'].values()):reset_countdown(r);continue
                r['phase']='running';r['start']=now
                for i,p in enumerate(r['players'].values()):
                    p.update(x=(i-(len(r['players'])-1)/2)*3.5,s=0,speed=0,status='racing',slot=i%2,last=now)
                await broadcast(r,dict(type='start',room=packet(r)))
            if r['phase']=='running':
                for p in r['players'].values():
                    if p['status'] in ('racing','fallen') and now-p['last']>20:p['status']='dnf';p['speed']=0
                    if now-r['start']>DURATION and p['status'] in ('racing','fallen'):p['status']='dnf';p['speed']=0
                # Contact events are server-arbitrated using latest received snapshots.
                ps=[p for p in r['players'].values() if p['status']=='racing' and now-p['last']<.7]
                for i,a in enumerate(ps):
                    for b in ps[i+1:]:
                        if a['status']!='racing' or b['status']!='racing':continue
                        if abs(a['air']-b['air'])>1.15:continue
                        dx=a['x']-b['x'];ds=a['s']-b['s'];d=math.hypot(dx,ds)
                        if d>=1.72 or max(a['speed'],b['speed'])<1.0:continue
                        nx,ns=(dx/d,ds/d) if d>.01 else (1,0)
                        mx,ms=(a['x']+b['x'])/2,(a['s']+b['s'])/2
                        impact=clamp(math.hypot(a['speed']*math.sin(a['yaw'])-b['speed']*math.sin(b['yaw']),a['speed']*math.cos(a['yaw'])-b['speed']*math.cos(b['yaw']))*3.6,4,90)
                        for p,q,sign in ((a,b,1),(b,a,-1)):
                            p['s']=clamp(ms+sign*ns*.92,0,1150);p['x']=clamp(mx+sign*nx*.92,center(p['s'])-width(p['s']),center(p['s'])+width(p['s']));p.update(status='dnf',speed=0,air=0,down=1)
                        await asyncio.gather(*(send(p,dict(type='collision',x=p['x'],s=p['s'],other=public(q),impact=impact)) for p,q in ((a,b),(b,a))))
                maybe_done(r)
            if r['phase'] in ('running','countdown','done'):await broadcast(r)

async def socket(request):
    if request.app['connections']>=800:raise web.HTTPServiceUnavailable()
    allowed=os.getenv('ALLOWED_ORIGINS','').split(',')
    if allowed!=[''] and request.headers.get('Origin','') not in allowed:raise web.HTTPForbidden()
    ws=web.WebSocketResponse(heartbeat=20,max_msg_size=4096);await ws.prepare(request);request.app['connections']+=1
    r=p=None;last_msg=0
    try:
        async for m in ws:
            if m.type!=WSMsgType.TEXT:continue
            try:
                a=json.loads(m.data)
                if not isinstance(a,dict):continue
                typ=a.get('type');now=clock()
                if typ=='join' and p is None:
                    name=str(a.get('name','')).strip()[:18] or '滑雪者';kind=a.get('kind')
                    if kind=='match':
                        r=next((q for q in ROOMS.values() if q['kind']=='match' and q['phase']=='waiting' and len(q['players'])<MAX_PLAYERS),None) or new_room('match')
                    elif kind=='create':r=new_room('private')
                    elif kind=='join':
                        r=ROOMS.get(str(a.get('code','')).upper())
                        if not r or r['phase']!='waiting' or len(r['players'])>=MAX_PLAYERS:r=None;raise ValueError('房间不存在、已开始或已满')
                    else:raise ValueError('未知模式')
                    p=player(ws,name);r['players'][p['id']]=p;r['host']=r['host'] or p['id'];await send(p,dict(type='joined',id=p['id'],room=packet(r)));await broadcast(r)
                elif p is not None:
                    if typ=='ready' and r['phase']=='waiting':
                        p['ready']=True
                        if r['kind']=='match':start_countdown(r)
                        await broadcast(r)
                    elif typ=='start' and r['kind']=='private' and r['host']==p['id']:
                        if not start_countdown(r):raise ValueError('至少两名玩家且全部准备后才能开始')
                        await broadcast(r)
                    elif typ=='state' and r['phase']=='running' and p['status'] in ('racing','fallen'):
                        if now-last_msg<.035 and a.get("s")!=1150:continue
                        last_msg=now;dt=clamp(now-p['last'],.02,2.0)
                        ns=number(a.get('s'),0,1150);nx=number(a.get('x'),-100,100)
                        if ns<p['s']-3 or ns-p['s']>22*dt+3 or abs(nx-p['x'])>20*dt+3 or abs(nx-center(ns))>width(ns)+2:continue
                        if a.get('status')=='dnf':p.update(status='dnf',down=1,speed=0);maybe_done(r);continue
                        sp=number(a.get('speed'),0,20);air=number(a.get('air'),0,12);yaw=number(a.get('yaw'),-4,4);phase=number(a.get('phase'),-13,13);tilt=number(a.get('tilt'),-3.2,3.2);down=number(a.get('down'),0,1)
                        while p['gateindex']<len(GATES) and ns>=GATES[p['gateindex']][0]:
                            d,i=GATES[p['gateindex']];k=clamp((d-p['s'])/max(.001,ns-p['s']),0,1);gx=p['x']+(nx-p['x'])*k
                            if abs(gx-(center(d)+(1 if i%2 else -1)*6))<=3.3:p['gates']+=1
                            else:p['penalty']+=5
                            p['gateindex']+=1
                        status='fallen' if a.get('status')=='fallen' else 'racing'
                        p.update(s=ns,x=nx,speed=sp,air=air,yaw=yaw,phase=phase,tilt=tilt,down=down,status=status,last=now)
                        if ns>=1149.9 and status=='racing':p.update(s=1150,status='finished',finish=round(now-r['start']+p['penalty'],2),speed=0);maybe_done(r)
                    elif typ=='withdraw' and r['phase']=='running':p.update(status='dnf',speed=0,down=1);maybe_done(r);await broadcast(r)
                    elif typ=='leave':break
            except (ValueError,TypeError,KeyError) as e:
                await ws.send_json(dict(type='error',message=str(e)[:120]))
    finally:
        await leave(r,p);request.app['connections']-=1;await ws.close()
    return ws

async def health(request):return web.json_response({'service':'snowline-v22','online':True,'rooms':len(ROOMS)})
async def lifetime(app):
    task=asyncio.create_task(ticker(app));yield;task.cancel()
    try:await task
    except asyncio.CancelledError:pass
app=web.Application();app['connections']=0;app.router.add_get('/',health);app.router.add_get('/health',health);app.router.add_get('/ws',socket);app.cleanup_ctx.append(lifetime)
if __name__=='__main__':web.run_app(app,host='0.0.0.0',port=int(os.getenv('PORT','8766')))
