# 雪线之上 V22 联机服务器

## Render 部署（建议先测试本地）
1. 解压服务器 ZIP，将其中的 `server.py`、`requirements.txt`、`Dockerfile`（以及可选的 `render.yaml`）上传到你自己的 GitHub 仓库根目录。
2. 打开 https://dashboard.render.com/ ，New → Web Service → 选择该仓库 → Runtime 选 Docker。选择适合的套餐，注意费用、配额及可能的休眠；实例数量设置为 1。本服务器内存房间不能跨实例共享。
3. 建议在 Environment 中设置 `ALLOWED_ORIGINS` 为你的 Netlify 站点的完整来源，例如 `https://your-site.netlify.app`（多项以英文逗号分隔，不要带末尾斜杠）。空值允许任意浏览器来源，仅适合测试。不要将个人密钥填入 HTML。
4. 部署后打开服务的 HTTPS 地址 `/health`，应返回 `service: snowline-v22` 和 `online: true`。
5. 服务地址若为 `https://your-service.onrender.com`，游戏里填写 `wss://your-service.onrender.com/ws`（示例，不是已部署的真实地址）。玩家须连接同一个服务器。
6. 将前端 ZIP 解压，上传到原 Netlify 站点的 Deploys 区域。在游戏的多人大厅填写服务器地址，输入昵称，自动匹配或创建/加入房间。
7. 可直接复制好友邀请链接。若希望所有访客都无需手动输入地址，可在 `index.html` 中搜索 `const DEFAULT_WS=''`，把空字符串改为真实 wss 地址后重新部署；或者分享 `https://your-site.netlify.app/?server=wss%3A%2F%2Fyour-service.onrender.com%2Fws`。

官方文档：https://render.com/docs/web-services 和 https://render.com/docs/websocket

## 本地测试（Windows / macOS / Linux）
需 Python 3.10+（推荐 3.13）。在服务器目录终端执行：
```
python -m pip install -r requirements.txt
python server.py
```
服务默认端口 8766。另开两个浏览器窗口，打开独立 HTML，分别输入不同昵称，连接 `ws://127.0.0.1:8766/ws`。两名玩家各完成装备与安全核验后，自动匹配倒计时五秒；好友房由房主开始。若浏览器阻止本地文件 WebSocket，可在前端文件夹终端执行 `python -m http.server 8767`，浏览器打开 `http://127.0.0.1:8767/`。其他电脑访问需使用服务器所在电脑的局域网 IP，配置防火墙；公网 HTTPS 网站必须使用 WSS。

## 测试版范围
- 2–8 人/房间，真实 WebSocket 连接；不满 2 人等待，不用 AI 冒充真人。
- 房间、准备、统一比赛计时、状态广播、旗门罚时和成绩、接触事件由服务器协调。
- 滑行动力学、跳跃及摔倒动画仍在客户端模拟。服务端做有限的位移与数值检查，不是完整权威物理或可靠的反作弊系统。碰撞用最新快照判定，网络延迟下可能有短时重叠或漏判。
- 无账户、数据库、历史战绩、AI 补位、断线重连、跨实例扩展。连接断开/重启会丢失房间；每局最多 10 分钟。前端单人模式不需要服务器。
- 昵称可重复，避免输入个人敏感信息；服务端仅将房间状态保存在内存。公开发行之前应加身份认证、滥用防护、负载/实机测试及隐私说明。确认第三方模型和素材的使用授权。
