"""Starts the private LAN server and opens the host player's browser."""
import os, socket, webbrowser
from aiohttp import web
from server import app
port=int(os.environ.get('PORT','8766'))
async def opened(app):
    print('Host:      http://127.0.0.1:%s/' % port)
    for ip in sorted({i[4][0] for i in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET)}):
        if not ip.startswith(('127.', '169.254.')):
            print('Same WiFi: http://%s:%s/' % (ip,port))
    print('Leave this window open. Ctrl+C stops this session.',flush=True)
    if os.environ.get('SNOWLINE_NO_BROWSER')!='1':
        import asyncio
        asyncio.get_running_loop().call_later(.8,webbrowser.open,'http://127.0.0.1:%s/'%port)
if __name__=='__main__':
    app.on_startup.append(opened)
    web.run_app(app,host='0.0.0.0',port=port)
