# B7动作块长度源码核查

2026-12-04。只读调查，不修改运行中的18927服务、不执行动作。

精确远端源码和逐文件SHA在`runs/B7_chunk_source_20261204_bytes_r2/`。旧文本取回目录有换行SHA失败，不能当字节完整来源。

| 层 | 当前配置/行为 | 证据 |
| --- | --- | --- |
| 训练配置选择 | pi05_libero，action_horizon=10 | 03___init__.py 的_CONFIGS |
| 模型配置合并 | 先构建上述配置，再用cfg.openpi逐键覆盖 | 00___init__.py get_model |
| Rpent libero preset | action_chunk=5、num_steps=5 | 04_pi05_vla_server.py |
| 采样 | noise形状[B,action_horizon,action_dim]，完整生成horizon | 01_openpi_action_model.py sample_actions |
| 输出 | output_transform之后切[:, :config.action_chunk] | 同文件output_transform |
| HTTP/客户端 | 服务batch[1,5,7]，客户端去batch为[5,7] | B7真实请求和05_pi05_vla_client.py |

当前配置生成10步、只返回前5步。`num_steps=5`是denoise步数，不是action_horizon；`num_action_chunks=5`也不能单凭名字解读成5个RPC。RPent facade的predict不接受客户端chunk参数，options只读取mode。

最小候选是独立服务把`cfg.openpi.action_chunk`改为10、保留horizon10和所有原权重/归一化。不改变目前服务，不通过RPC热修改共享模型。可在B独立wrapper/preset副本加载后检查实际config/shape与有限值，再由A按冻结同初态/相同总步数和墙钟成对评价。shape正确不认证末5步控制可靠性；需要保留失败、任务成功、动作/网络/模型总耗时以及chunk更新频率差异。

20/25需要另外修改action_horizon，属于生成条件改变，不是恢复原本被截的25步。即使权重形状能加载，也未证明RLinf此LIBERO-130 checkpoint在该长度训练或可准确控制。禁止重复5步、插值或拼接旧chunk制造长输出。

在相同推理/RPC开销且末5步有效的假设下，10步可摊薄调用数，但真实受成功提前结束、闭环更新频率、动作失败和网络影响；未实验前不报告加速倍数。不改变旧5步baseline的名称或分母。
