# 雪线之上 V41 · 角色与动作

本目录是本版四位角色的双板 GLB，每位保留 14 组基础动作。角色配色和装备与本版网页同步。单板变体、头发和围巾的风摆、双击冲刺及黑熊由网页实时驱动。奶蛙的雪杖跟随手部，奶豆的雪杖跟随胸部。

解压后，在 Blender 的「文件 → 导入 → glTF 2.0」中选择一个 GLB。选中角色的骨架，切换到「动画摄影表 → 动作编辑器」，可以查看并切换带编号的动作。查看服装配色时，使用材质预览模式。模型按米制作，包含网格、顶点色、蒙皮权重、骨架、逆绑定矩阵和关键帧。

| 文件 | 角色 | 骨骼节点 | 绑定范围 |
| --- | --- | ---: | --- |
| Skier-A.glb | 滑雪员 A | 21 | 骨盆、脊柱、胸、颈、头、双臂、手套、雪杖、双腿、雪靴、双板 |
| Skier-B.glb | 滑雪员 B | 21 | 与 A 相同，增加随躯干移动的背包 |
| Naiwa.glb | 奶蛙 | 19 | 头颈、躯干、手脚、雪板，保留圆肚轮廓 |
| Naidou.glb | 奶豆 | 8 | 头、躯干、短脚和雪板，使用摆头与踏雪代替手势 |

## 动作列表

| 编号 | 动作名 | 游戏内表现 |
| --- | --- | --- |
| 01 | Parallel | 平行滑行 |
| 02 | Push | 低速交替撑杖或弹力起步 |
| 03 | Tuck | 收身加速 |
| 04 | Carve | 左右刻滑 |
| 05 | Snowplough | 犁式制动 |
| 06 | Jump | 蓄力、离地、落地缓冲 |
| 07 | Grab | 空中抓板或侧身收板 |
| 08 | Spread | 展臂飞跃或凌空分板 |
| 09 | Spin360 | 360° 转体 |
| 10 | Thomas | 斜轴回旋 |
| 11 | Wave | 挥手或摇摆招呼 |
| 12 | Cheer | 举臂欢呼或雀跃 |
| 13 | Grimace | 搞怪晃头 |
| 14 | FallRecover | 摔倒与起身 |

每段动作时长 3.6 秒，按每秒 25 个间隔采样。动作含跳跃和转体的局部根运动。实际游戏按速度、转向、腾空和落地判定实时混合动作，时长随操作变化。奶蛙、奶豆在网页里做鬼脸时会额外换上眯眼、吐舌的表情。GLB 只包含身体和装备的骨骼动画，表情保持默认。滑雪员的动作覆盖到手套层级，手指未逐根绑定。

模型供后续制作和编辑使用。游戏已经在 HTML 内嵌建模参数和实时骨架，删除外部 GLB 不影响运行。修改 GLB 后不会自动回写网页。V31 的自定义 NPC 导入器只读取静态网格，不能播放这些动作。

## 参考的 GitHub 项目

- [Three.js · SkinnedMesh](https://github.com/mrdoob/three.js/blob/dev/src/objects/SkinnedMesh.js) 和 [Skeleton](https://github.com/mrdoob/three.js/blob/dev/src/objects/Skeleton.js) 用于核对蒙皮权重和逆绑定矩阵的关系。
- [THREE.IK · IKChain](https://github.com/jsantell/THREE.IK/blob/master/src/IKChain.js) 用于研究关节链和关节间距。游戏用二段解析解控制膝盖和手肘。
- [Alpine Challenge · Skier](https://github.com/mikaelguillin/alpine-challenge/blob/ce5ed6f715e8510badc26072eade484500cc18c9/src/entities/Skier.ts) 用于研究身体随坡度、转向和制动变化的方式。

角色由《雪线之上》V31 的原有角色及新制作的服装、肢体和装备组成。上列仓库用于学习实现思路，运行时不需要下载第三方模型、脚本或动作资源。
