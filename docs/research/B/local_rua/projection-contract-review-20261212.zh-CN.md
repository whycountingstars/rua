# 按冻结技能需求省略角色模型：独立准入检查

2026-12-12，B 接 A042。候选工程改进是：当某份冻结技能只使用几何组件标签，不使用角色分类结果时，保留原几何探测与图像，省略CLIP角色分配。它与“缓存旧世界状态”不同，仍对当前观察运行原几何函数。本报告只给结构与CPU集成证据，收益由后续真实机器人对照决定。

`audit_projection_contract.py` 用原 `validate.load_skills` 加载三份固定原函数，分别为搬罐 `locate_can`、手机支架 `locate_objects`、汉堡薯条 `locate`。对左右位置、支架kind1/2、全部角色键排列及插入顺序共96组，输出及汉堡 `CACHE` 均不变；三源码只有这些定位函数调用observe，未读取category/clip_score。几何标签必须唯一完整；重复标签能造成最后写入项覆盖，不能普遍删掉角色模型。碗任务按角色键顺序选择主体，明确不准入。

独立边界包含72个拒收与8个合法条件；重复/缺失tag、组件缺失、tag非数/布尔、NaN坐标均按预期处理。原始矩阵在 `runs/B_projection_audit_20261212_v1/review.json`，后续修正的burger重复槽位反例在v2，旧结果保留。

`audit_projection_runtime.py` 进一步运行真实官方observe及A实际install_projection，使用B的合成图像捕获和替代CLIP分配，未调用GPU。28个集成条件全部符合预期：三合法组省略分类，实际配置的phone kind2退回分类，异常tag/坐标回退，组件数错误走原拒收；每次assignment钩子恢复。合法输入经原定位函数的输出和CACHE保持一致。被省略的角色名明确不被认证、clip_score为null。原结果在 `runs/B_projection_runtime_20261212_v1/review.json`。

审查版本为A projection SHA `bb22f41682eced7b8eed9714af6f541f362a9b92d549ad6a9b0db2ae1c2898ef`，当前契约只允许phone kind0/1，kind2不因本检查自动放宽。几何tag本身仍是检测假设，不是身份真值；这项等价证明不提高检测可靠性，也不直接证明实际动作/成功率/墙钟相同。

复跑使用新输出目录：

```powershell
.\.venv\Scripts\python.exe -X utf8 deployment/reproduction_b/robot_campaign/audit_projection_contract.py --source external/repro_sources/B_CompileOnce --projection deployment/local_rua/reproduction/robot_campaign/projection_entry.py --out runs/B_projection_contract_NEW
.\.venv\Scripts\python.exe -X utf8 deployment/reproduction_b/robot_campaign/audit_projection_runtime.py --source external/repro_sources/B_CompileOnce --projection deployment/local_rua/reproduction/robot_campaign/projection_entry.py --contracts deployment/local_rua/reproduction/robot_campaign/projection_contracts.json --out runs/B_projection_runtime_NEW
```

B未更改A实现。实际F/候选应使用同布局、原语预算、判分及观察；包含失败/unknown、原进程启动与退出全部成本。真实动作发生分叉时先查清来源，不能用静态等价结果抹掉分叉。支持进入先导验证，尚不批准普遍部署或声称感知能力提升。
