"""Snowline V43 multi-course race service. Server owns lobby, clock, gates and contact events.
Client owns locomotion/air simulation; not an anti-cheat or authoritative physics server.
"""
import asyncio, json, math, os, re, secrets, time
from aiohttp import web, WSMsgType

ROOMS = {}
MAX_ROOMS = 100
MAX_PLAYERS = 8
DURATION = 600
from pathlib import Path
from tracks import LENGTH, PAR, LIPS, gates, center, width, bottles
RULES = 43
LIMITS = {2:66,3:81,4:88,5:109,6:116,8:60,9:88}
def clock(): return time.monotonic()
def clamp(v,a,b): return max(a,min(b,v))
def number(v,a,b):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v): raise ValueError('invalid number')
    return clamp(float(v),a,b)
def code():
    while True:
        v=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
        if v not in ROOMS:return v

# Room score snapshots are recomputed here, never accepted as client totals.
STYLES={'canyon':160,'canopy':200,'straight':50,'grab':100,'spread':100,'spin360':150,'thomas':200}
LANDING={'clean':100,'assist':70,'ward':40,'fall':0}
def empty_card():
    return dict(normal=0,sky=0,errors=0,falls=0,hits=0,jumps=[])
def ingest(p,a,d):
    raw=a.get('tally')
    if not isinstance(raw,dict):return
    card=p['card']
    # Cumulative telemetry is idempotent. Hits belong to the server alone.
    for k,cap in [('normal',min(150,int(max(0,d-14)/5)+int(d>=18))),
                  ('sky',4*sum(d>=j+3 for j in LIPS[p['stage']])),('errors',min(12,int(d/45))),('falls',100)]:
        n=raw.get(k)
        if type(n) is int and card[k]<=n<=cap:card[k]=n
    jumps=raw.get('jumps')
    if not isinstance(jumps,list):return
    for j in jumps[:len(LIPS[p['stage']])]:
        if not isinstance(j,dict):continue
        lip,kind,pct,out=[j.get(k) for k in ('lip','kind','pct','out')]
        if type(lip) is not int or lip not in LIPS[p["stage"]] or d<lip or d>lip+(560 if p["stage"]==9 else 105) or any(x['lip']==lip for x in card['jumps']):continue
        if type(kind) is not str or kind not in STYLES or type(out) is not str or out not in LANDING:continue
        if type(pct) is not int or not 0<=pct<=100:continue
        if p["stage"]==8:
            if kind!='canyon' or pct!=100 or d<494 or out!='clean':continue
        elif p["stage"]==9:
            if kind!='canopy' or pct not in (70,80,90,100) or d<550 or out!='clean':continue
        elif kind in ('canyon','canopy'):continue
        card['jumps'].append(dict(lip=lip,kind=kind,pct=pct,out=out))
def result(p):
    c=p['card']
    tricks=sum((STYLES[j['kind']]*j['pct']*LANDING[j['out']]+5000)//10000 for j in c['jumps'])
    coins=c['normal']*5+c['sky']*15
    tm=p['finish']
    par=PAR[p['stage']]
    speed=int(600*par/max(par,tm)+.5) if tm is not None else 0
    clean=50 if tm is not None and not (p['penalty'] or c['errors'] or c['falls'] or c['hits'] or any(j['out']!='clean' or j['pct']<100 for j in c['jumps'])) else 0
    return coins+speed+tricks+clean-30*c['falls']-20*c['hits']-5*c['errors']

def player(ws,name,stage=7):
    return dict(stage=stage,team=0,rescues=0,card=empty_card(),id=secrets.token_hex(6),ws=ws,name=name,ready=False,x=0,s=0,speed=0,yaw=0,air=0,wing=0,phase=0,tilt=0,down=0,status='waiting',penalty=0,gates=0,gateindex=0,finish=None,last=clock(),slot=0,luck=0,consumed=set(),skin=1,board=False,fun=False,stroke=0,pose=None)
def public(p): return dict(tally=p['card'],score=result(p),ward=p['luck']>clock(),**{k:p[k] for k in ('pose','stroke','wing','id','name','team','rescues','ready','x','s','speed','yaw','air','phase','tilt','down','status','penalty','gates','finish','slot','skin','board','fun')})
def teams(r):
    if r['format']!='pairs':return []
    results=[]
    for team in [1,2]:
        crew=[p for p in r['players'].values() if p['team']==team]
        finishers=[p for p in crew if p['status']=='finished']
        results.append(dict(team=team,done=len(finishers),score=sum(result(p) for p in finishers),
                         time=round(sum(p['finish'] for p in finishers),2)))
    return sorted(results,key=lambda row:(-row['done'],-row['score'],row['time']))
def packet(r):
    now=clock()
    return dict(type='room',rules=RULES,stage=r['stage'],length=LENGTH[r['stage']],format=r['format'],
        teams=teams(r),routeSeed=r['routeSeed'],code=r['code'],kind=r['kind'],host=r['host'],phase=r['phase'],
        countdown=max(0,r.get('deadline',now)-now),elapsed=max(0,now-r.get('start',now)),players=[public(p) for p in r['players'].values()])
async def send(p,m):
    if not p['ws'].closed:
        try: await asyncio.wait_for(p['ws'].send_json(m), .6)
        except (Exception, asyncio.CancelledError): pass
async def broadcast(r,m=None):
    if m is None:m=packet(r)
    await asyncio.gather(*(send(p,m) for p in list(r['players'].values())))
def new_room(kind,stage=7,fmt='solo'):
    if len(ROOMS)>=MAX_ROOMS:raise ValueError('房间已满，请稍后再试')
    c=code();seed=secrets.randbits(32)
    r=dict(code=c,routeSeed=seed,flasks=bottles(stage,seed),kind=kind,stage=stage,format=fmt,contacts=set(),host=None,phase='waiting',players={})
    ROOMS[c]=r
    return r

def assign(r):
    for n,p in enumerate(r['players'].values()):
        p['team']=((n//2 if r['kind']=='private' else n%2)+1) if r['format']=='pairs' else 0

def can_join(r):
    capacity=4 if r['format']=='pairs' else MAX_PLAYERS
    return len(r['players'])<capacity and (r['phase']=='waiting' or (r['phase']=='countdown' and r['kind']=='match' and r['deadline']-clock()>2.4))

def ready(r):
    n=len(r['players'])
    return (n==4 if r['format']=='pairs' else 2<=n<=MAX_PLAYERS) and all(p['ready'] for p in r['players'].values())

def start_countdown(r):
    if r['phase']=='waiting' and ready(r):
        r['phase']='countdown';r['deadline']=clock()+4;return True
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
        r['players'].pop(p['id'],None);reset_countdown(r);assign(r)
        if not r['players']:ROOMS.pop(r['code'],None);return
        if r['host']==p['id']:r['host']=next(iter(r['players']))
        if r['kind']=='match':start_countdown(r)
        await broadcast(r)

async def ticker(app):
    while True:
        await asyncio.sleep(.10)
        now=clock()
        for r in list(ROOMS.values()):
            k=r['stage'];length=LENGTH[k]
            if r['phase']=='countdown' and now>=r['deadline']:
                if not ready(r):reset_countdown(r);await broadcast(r);continue
                r['phase']='running';r['start']=now
                for i,p in enumerate(r['players'].values()):
                    gap=min(2.65,2*(width(k,0)-.96)/max(1,len(r['players'])-1))
                    p.update(x=center(k,0)+(i-(len(r['players'])-1)/2)*gap,s=0,speed=0,status='racing',slot=i%2,last=now)
                await broadcast(r,dict(type='start',room=packet(r)))
            if r['phase']=='running':
                for p in r['players'].values():
                    if p['status'] in ('racing','fallen') and now-p['last']>20:p['status']='dnf';p['speed']=0
                    if now-r['start']+(p['penalty'] if k in LIMITS else 0)>LIMITS.get(k,DURATION) and p['status'] in ('racing','fallen'):p['status']='dnf';p['speed']=0
                # Contact events are server-arbitrated using latest received snapshots.
                ps=[p for p in r['players'].values() if p['status']=='racing' and now-p['last']<.7]
                for i,a in enumerate(ps):
                    for b in ps[i+1:]:
                        if a['status']!='racing' or b['status']!='racing':continue
                        pair=(a['id'],b['id'])
                        if a['team'] and a['team']==b['team']:continue
                        if k!=7 and min(a['s'],b['s'])<25:continue
                        if (k==8 and any(357<=p['s']<569 for p in (a,b))) or (k==9 and any(129<=p['s']<722 for p in (a,b))):continue
                        if abs(a['air']-b['air'])>1.15:continue
                        dx=a['x']-b['x'];ds=a['s']-b['s'];d=math.hypot(dx,ds)
                        if d>2.6:r['contacts'].discard(pair)
                        if max(a['luck'],b['luck'])>now:continue
                        if d>=1.72 or max(a['speed'],b['speed'])<1.0 or pair in r['contacts']:continue
                        r['contacts'].add(pair)
                        nx,ns=(dx/d,ds/d) if d>.01 else (1,0)
                        mx,ms=(a['x']+b['x'])/2,(a['s']+b['s'])/2
                        impact=clamp(math.hypot(a['speed']*math.sin(a['yaw'])-b['speed']*math.sin(b['yaw']),a['speed']*math.cos(a['yaw'])-b['speed']*math.cos(b['yaw']))*3.6,4,90)
                        for p,q,sign in ((a,b,1),(b,a,-1)):
                            p['s']=clamp(ms+sign*ns*.92,0,length);p['x']=clamp(mx+sign*nx*.92,center(k,p['s'])-width(k,p['s']),center(k,p['s'])+width(k,p['s']));p['card']['hits']+=1;p['speed']*=.55
                        await asyncio.gather(*(send(p,dict(type='collision',hits=p['card']['hits'],x=p['x'],s=p['s'],other=public(q),impact=impact)) for p,q in ((a,b),(b,a))))
                maybe_done(r)
            if r['phase'] in ('running','countdown'):await broadcast(r)
            elif r['phase']=='done' and not r.get('sent_final'):
                await broadcast(r);r['sent_final']=True

async def socket(request):
    if request.app['capacity']['connections']>=800:raise web.HTTPServiceUnavailable()
    allowed=os.getenv('ALLOWED_ORIGINS','').split(',')
    if allowed!=[''] and request.headers.get('Origin','') not in allowed:raise web.HTTPForbidden()
    ws=web.WebSocketResponse(heartbeat=20,max_msg_size=4096);await ws.prepare(request);request.app['capacity']['connections']+=1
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
                    k=a.get('stage',7);fmt=a.get('format','solo')
                    if type(k) is not int or k not in LENGTH:raise ValueError('教学关不开放联机，请选择竞技场景')
                    if fmt not in ('solo','pairs') or (fmt=='pairs' and k==7):raise ValueError('该场景不支持所选赛制')
                    if kind=='match':
                        r=next((q for q in ROOMS.values() if q['kind']=='match' and q['stage']==k and q['format']==fmt and can_join(q)),None) or new_room('match',k,fmt)
                    elif kind=='create':r=new_room('private',k,fmt)
                    elif kind=='join':
                        r=ROOMS.get(str(a.get('code','')).upper())
                        if not r or r['kind']!='private' or not can_join(r):
                            r=None;raise ValueError('房间不存在、已开始或已满')
                        if r['stage']!=k:
                            r=None;raise ValueError('好友在另一个场景，请先选择相同的关卡')
                    else:raise ValueError('未知模式')
                    length=LENGTH[k];marks=gates(k)
                    p=player(ws,name,k);r['players'][p['id']]=p;r['host']=r['host'] or p['id']
                    p['ready']=kind=='match'
                    if type(a.get('skin')) is int and 0<=a['skin']<=3:p['skin']=a['skin']
                    p['board']=a.get('board') is True
                    assign(r)
                    if kind=='match':start_countdown(r)
                    await send(p,dict(type='joined',id=p['id'],room=packet(r)));await broadcast(r)
                elif p is not None:
                    if typ=='ready' and r['phase']=='waiting':
                        p['ready']=True
                        if r['kind']=='match':start_countdown(r)
                        await broadcast(r)
                    elif typ=='start' and r['kind']=='private' and r['host']==p['id']:
                        if not start_countdown(r):raise ValueError('人数不足或有玩家尚未准备')
                        await broadcast(r)
                    elif typ=='state' and r['phase']=='running' and p['status'] in ('racing','fallen'):
                        if now-last_msg<.035 and a.get("s")!=length:continue
                        if type(a.get('skin')) is int and 0<=a['skin']<=3:p['skin']=a['skin']
                        p['fun']=a.get('fun') is True
                        p['board']=a.get('board') is True
                        last_msg=now;dt=clamp(now-p['last'],.02,2.0)
                        ns=number(a.get('s'),0,length);nx=number(a.get('x'),-100,100)
                        rescues=a.get('rescues',0)
                        recovery=(k==6 and type(rescues) is int and rescues>p['rescues'])
                        rewind=(k in (8,9) and type(rescues) is int and rescues>p['rescues'] and
                                ((k==8 and p['s']>=449 and 358<=ns<=384) or
                                 (k==9 and p['s']>=205 and 131<=ns<=157)))
                        recovery=recovery or rewind
                        limit=width(k,ns)
                        if k==9 and 206<=ns<=716:limit=44
                        if k==8 and 449<=ns<551:limit=48
                        # Client may be recentered instantly after a rescue or ward save.
                        if (not rewind and ns<p['s']-3) or ns-p['s']>(34 if k>=8 else 24)*dt+3 or (abs(nx-p['x'])>20*dt+3 and not (recovery or p['luck']>now or k==6)) or abs(nx-center(k,ns))>limit+2:continue
                        if recovery:
                            p['penalty']+=4;p['rescues']+=1
                        # Motion telemetry is visual only.
                        joints=a.get('pose')
                        if (isinstance(joints,list) and len(joints)==15 and
                            all(type(z) is int for z in joints) and 0<=joints[0]<=5 and
                            -100<=joints[1]<=100 and all(0<=z<=100 for z in joints[2:])):
                            p['pose']=joints
                            p['stroke']=number(a.get('stroke',0),0,1)
                        ingest(p,a,ns)
                        if a.get('status')=='dnf':p.update(status='dnf',down=1,speed=0);maybe_done(r);continue
                        sp=number(a.get('speed'),0,34 if k>=8 else 25);air=number(a.get('air'),0,165 if k>=8 else 12);yaw=number(a.get('yaw'),-4,4);phase=number(a.get('phase'),-13,13);tilt=number(a.get('tilt'),-3.2,3.2);down=number(a.get('down'),0,1)
                        for d,offset in r['flasks']:
                            if d not in p['consumed'] and p['s']<d<=ns:
                                ratio=(d-p['s'])/(ns-p['s'])
                                if abs(p['x']+(nx-p['x'])*ratio-center(k,d)-offset)<=2.4 and p['air']+(air-p['air'])*ratio<=1.8:
                                    p['luck']=now+10
                                    p['consumed'].add(d)
                        while p['gateindex']<len(marks) and ns>=marks[p['gateindex']][0]:
                            d,middle,radius=marks[p['gateindex']]
                            frac=clamp((d-p['s'])/max(.001,ns-p['s']),0,1)
                            if abs(p['x']+(nx-p['x'])*frac-middle)<=radius:p['gates']+=1
                            else:p['penalty']+=5
                            p['gateindex']+=1
                        status='fallen' if a.get('status')=='fallen' else 'racing'
                        p.update(s=ns,x=nx,speed=sp,air=air,wing=number(a.get('wing',0),0,1) if k==9 else 0,yaw=yaw,phase=phase,tilt=tilt,down=down,status=status,last=now)
                        if k in LIMITS and now-r['start']+p['penalty']>LIMITS[k]:
                            p.update(status='dnf',speed=0,down=1)
                        elif ns>=length-.001 and status=='racing':p.update(s=length,status='finished',finish=round(now-r['start']+p['penalty'],2),speed=0);maybe_done(r)
                    elif typ=='withdraw' and r['phase']=='running' and p['status'] in ('racing','fallen'):ingest(p,a,p['s']);p.update(status='dnf',speed=0,down=1);maybe_done(r);await broadcast(r)
                    elif typ=='leave':break
            except (ValueError,TypeError,KeyError) as e:
                await ws.send_json(dict(type='error',message=str(e)[:120]))
    finally:
        await leave(r,p);request.app['capacity']['connections']-=1;await ws.close()
    return ws

async def health(request):return web.json_response({'service':'snowline-v43','motion':1,'rules':RULES,'stages':sorted(LENGTH),'online':True,'rooms':len(ROOMS),'trail':43,'parties':len(TRAILS)})
async def lifetime(app):
    task=asyncio.create_task(ticker(app));yield;task.cancel()
    try:await task
    except asyncio.CancelledError:pass
async def homepage(request):
    here=Path(__file__).resolve().parent
    for f in (here/'index.html',here.parent/'index.html',here/'web/index.html'):
        if f.is_file():return web.FileResponse(f,headers={'Cache-Control':'no-cache'})
    return await health(request)
# Paired infinite descents, separate from scored /ws races.
TRAILS = {}
async def trail(request):
    if request.app['capacity']['connections']>=800:raise web.HTTPServiceUnavailable()
    allowed=os.getenv('ALLOWED_ORIGINS','').split(',')
    if allowed!=[''] and request.headers.get('Origin','') not in allowed:raise web.HTTPForbidden()
    ws=web.WebSocketResponse(heartbeat=20, max_msg_size=2048, receive_timeout=180)
    await ws.prepare(request)
    request.app['capacity']['connections']+=1
    room=peer=None
    try:
        try:
            msg=await ws.receive_json(timeout=8)
            if not isinstance(msg,dict) or msg.get('ver')!=43 or msg.get('t')!='join':raise ValueError()
            stage=msg['stage']
            token=msg.get('code','')
            if type(stage)!=int or not 0<=stage<8 or not isinstance(token,str) or not re.fullmatch(r'(?:[A-Z0-9]{4,8})?',token):
                raise ValueError()
            name=re.sub(r'[^\w\u3400-\u9fff ·-]', '', str(msg.get('name','')))[:10].strip() or '滑雪者'
            avatar=int(number(msg['skin'],0,3))
        except (ValueError,TypeError,KeyError,AssertionError,OverflowError):
            await ws.send_json({'t':'error'});return ws
        room=next((r for r in TRAILS.values() if r['stage']==stage and r['token']==token and not r['live'] and not r['players'][0]['ws'].closed),None)
        if room is None:
            if len(TRAILS)>=MAX_ROOMS or token and any(r['stage']==stage and r['token']==token for r in TRAILS.values()):
                await ws.send_json({'t':'error'});return ws
            rid=secrets.token_hex(6)
            room=TRAILS[rid]={'id':rid,'stage':stage,'token':token,'seed':secrets.randbits(32),'players':[],'live':False}
        peer={'ws':ws,'card':dict(name=name,skin=avatar,board=msg.get('board') is True)}
        group=room['players'];group.append(peer)
        if len(group)==1:
            await ws.send_json({'t':'wait','stage':stage})
        else:
            room['live']=True
            await asyncio.gather(*(send(p,dict(t='start',room=room['id'],stage=stage,seed=room['seed'],
                peer=group[1-i]['card'],side=2*i-1)) for i,p in enumerate(group)))
        last=seq=0
        async for m in ws:
            if m.type!=WSMsgType.TEXT or not room['live']:continue
            now=clock()
            if now-last<.038:continue
            try:
                a=json.loads(m.data)
                if not isinstance(a,dict) or a.get('t')!='p' or type(a.get('seq'))!=int or a['seq']<=seq:continue
                pose=a['props']
                if not isinstance(pose,list) or len(pose)!=15:continue
                packet=dict(t='p',m=number(a['m'],0,1e10),ox=number(a['ox'],-100,100),
                  heading=number(a['heading'],-3.15,3.15),alt=number(a['alt'],0,165),wing=number(a.get('wing',0),0,1),
                  speed=number(a['speed'],0,40),phase=number(a['phase'],-32,32),
                  tilt=number(a['tilt'],-4,4),stroke=number(a['stroke'],0,1),
                  props=[int(number(v,0 if i==0 else -100,5 if i==0 else 100)) for i,v in enumerate(pose)],
                  paused=a.get('paused') is True)
            except (ValueError,TypeError,OverflowError,KeyError,RecursionError):continue
            seq=a['seq'];last=now
            if len(group)==2:await send(group[0] if group[1] is peer else group[1],packet)
    except asyncio.TimeoutError:
        if peer and not room['live']:await send(peer,{'t':'timeout'})
    except (ConnectionError, ValueError, RuntimeError):pass
    finally:
        request.app['capacity']['connections']-=1
        if room and peer and peer in room['players']:
            room['players'].remove(peer)
            TRAILS.pop(room['id'],None)
            if room['live'] and room['players']:
                other=room['players'][0]
                await send(other,{'t':'left'})
                await other['ws'].close()
        await ws.close()
    return ws

app=web.Application();app['capacity']={'connections':0};app.router.add_get('/',homepage);app.router.add_get('/index.html',homepage);app.router.add_get('/health',health);app.router.add_get('/ws',socket);app.router.add_get('/trail',trail);app.cleanup_ctx.append(lifetime)
if __name__=='__main__':web.run_app(app,host='0.0.0.0',port=int(os.getenv('PORT','8766')))
