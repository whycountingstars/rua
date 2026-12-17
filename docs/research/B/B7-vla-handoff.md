# B7 Pi0.5交接协议

2026-12-04。r2服务已真实验证并支持A完成四回合；A14:58明确交接后B已释放服务/relay/隧道，本文端点目前关闭。后续启动先读`coordination/B/status.md`与A资源记录，以新job重新核验。

模型是`RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT` revision `6222623f635769bfc73c9472e29fab9b7fd8e027`，原RPent `openpi_pytorch`/libero，非旧JAX `pi05_libero`服务。204/PCI B2，远端loopback端口18927，本机B隧道同端口。A定位器204/3D不碰。

```python
from rpent.utils.rpc.http_rpc import HttpRpcClient
from rpent.robots.components.pi05_vla_client import Pi05VLAClient

rpc = HttpRpcClient("http://127.0.0.1:18927")
health = rpc.call("healthz", timeout_s=10)
vla = Pi05VLAClient(rpc, embodiment="libero")
actions = vla.predict(env_obs, options={"mode": "eval"})
```

healthz是POST `/call`的RPC方法，不是GET `/healthz`。`enable_sessions=False`；此模型未注册reset_session。不要向options传不存在的chunk/seed/budget参数，当前服务只读mode。

env_obs沿用原环境输出，不做额外图像翻转/归一化：main_images与wrist_images均单环境HWC uint8 RGB，通常256×256×3；states为float32[8]，EEF xyz＋axis-angle[3]＋左右夹爪qpos[2]；task_descriptions为单条英文任务字符串，extra_view_images=None。客户端自动加batch。以环境原policy视图/状态为准，不把几何标定坐标或RGB可视化图替代policy输入。

追加可用无损端点：本机`http://127.0.0.1:18929`，客户端/方法完全相同。B本地relay将完整HTTP字节zlib(level3)压缩，经独立SSH通道送至远端18929；远端原字节还原后请求18927，返回亦无损压缩。不使用JPEG、有损RGB或改模型参数。两次真实输入本地/远端HTTP SHA逐项一致，524935B→215376B；2次RPC4.616/3.479s，但时段/网络竞争不同不能当严格加速比。A已选择后续两臂统一18929；原18927保留。relay不提供请求重试，超时依旧不能视为模型取消。

服务返回float32[1,5,7]，Pi05VLAClient去batch后[5,7]；5控制步不是5次模型请求。动作是环境控制向量，不是绝对世界xyz或目标pose。现有LIBERO OSC_POSE链路前三维为归一化delta平移，后3维delta姿态，末维夹爪+1闭/-1开；必须交给原env.chunk_step/原工具链，不能直接把动作当米/弧度叠加。用当前原生环境实现核对缩放/坐标变换，B不执行动作认证控制效果。

每次predict默认120秒客户端timeout；RPC串行write lock。服务7200秒硬上限（含校验/加载），仅此工作包使用；需要更长时由B按实际状态交接。网络超时可能意味着服务仍计算，不能盲目重试同交接事件；agent按episode/request_id幂等，丢弃过期/旧episode action buffer。每个chunk后重新采当前state/双RGB；VLA接管与结束由A显式预算、错误或native success控制，闭爪/离开视野不算成功。

B仅做保存的真实RGB与机器人状态推理，0动作。A使用期保留服务与隧道，A在其requests说明不再需要后由B精确停止自己服务与隧道。不调用通用旧stop脚本，不停止A定位器。
