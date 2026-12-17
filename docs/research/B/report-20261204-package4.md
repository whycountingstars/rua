# B4：配合A第六包的可靠性复核与冻结推理对照

2026-12-04，已完成。按[A第六包分工](../A/plan-20261204-package6.md)，B独立检查已有r2定位结果，并比较整图放大与固定裁块。**四条件中原640最好，其他方案错误点更多，不建议替换A候选。** 未训练、未接机器人控制、未推理A新增测试布局。

## 冻结条件与方法

只读使用A的YOLO11s-seg r2推理权重，SHA256 `4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13`，threshold=.05，原检测conf=.01、IoU=.7、retina masks。160张task8 validation逐图比较full640/full1024/full1280/full640+tiles640，条件顺序按帧循环轮换；不是相机采集分辨率提高，而是同一640 RGB改变模型输入处理。选择仅基于原开发validation，旧task9/task3也已经是开发诊断，不能声称新的保留测试。

固定裁块由RGB尺寸定义：四角各60%宽高，640图上是384×384块、起点(0,0)/(256,0)/(0,256)/(256,256)，每块输入640；再合并全图640检测。框与anchor加裁块偏移映射回原图；离内部裁块边界≤2px的框拒绝，外图边界允许；类别内按confidence执行IoU>.5 NMS，不做真值引导裁切、不按真值修点。不合并不同类，不能保证重叠但不同实例永不受NMS影响。本包完整模型调用数1280，图像请求640。

预先计划：[plan.json](../../../runs/B4_plan_20261204/plan.json)。模型只读取白名单RGB/摘要/条件，不读mask/实例/标签；离线评分后读原mask。完整预测、耗时、GPU记录与console见[终态](../../../runs/B4_validation_scales_20261204_final/complete.json)。

## 纯推理对照

| task8 validation，固定.05 | full640 | full1024 | full1280 | full640＋固定裁块 |
| --- | ---: | ---: | ---: | ---: |
| 可见命中/892 | 766 | 743 | 704 | 757 |
| 命中率 | 85.87% | 83.30% | 78.92% | 84.87% |
| 可见错点 | 9 | 49 | 81 | 45 |
| 可见拒答 | 117 | 100 | 107 | 90 |
| 腕部命中/349 | 242 | 232 | 229 | 234 |
| 主操作目标命中/147 | 146 | 146 | 145 | 146 |
| 相比640新增/失去正确 | 0/0 | 7/30 | 10/72 | 7/16 |
| 零可见像素误选visible/228 | 8 | 9 | 11 | 13 |
| 场景不存在类别误报帧/160 | 10 | 16 | 88 | 16 |
| warm节点内p50 / p95，ms | 35.63 / 50.50 | 48.62 / 58.04 | 63.92 / 77.57 | 113.65 / 139.20 |

降低拒答不等于可靠性提高。640的1–64可见像素103查询全部未命中；1024和1280仅各命中1个，但同时损失较大目标。≥1025像素765查询命中758→734/694/744（详见分桶原表）。禁止通过删除微小目标提高总成绩，也不能把全部错误解释为只有几个像素。以上是条件组合对照，不能单独归因裁块、NMS、缩放或类别偏移。

![冻结r2质量与时延](../../../runs/B4_scales_figures_20261204/quality_latency.png)

节点204/RTX2080Ti，四条件均同节点同权重；从RGB读取/像素摘要到模型/anchor/NMS的同步墙钟，前3帧/条件不入warm统计。不包括网络、planner、VLA、动作或首次加载，不能与A的3090数字当硬件无关速度比较，也未证明端到端0.1。640请求已知墙钟合计46.560秒，推理循环58.329秒，最大allocated261.66MiB；数据准备/SSH/加载/审计/agent成本另计。无大语言模型或4B请求，分割模型不生成token，不能把这些请求折算成全链费用。

## 原始结果的独立复核

离线重新核对170帧旧task9/160帧task8的每张文件SHA、解码RGB摘要、实例mask面积及原始采集simulation time。675个唯一源文件在收尾再次SHA一致；时间从原采集manifest绑定，不根据帧号猜帧率。独立visible复现task9的933/990、primary170/170，以及task8的766/892、primary146/147。新full640与A旧原预测的892个visible hit/refusal判定逐项一致；原检测列表0/160逐字相同，**不声称检测浮点数或原文完全相同**。

| 旧开发诊断 | task9 | task8 validation |
| --- | ---: | ---: |
| 相机帧 | 170 | 160 |
| 可见命中 | 933/990 | 766/892 |
| 每帧全部可见目标均命中 | 123/170 | 73/160 |
| 腕部每帧全部可见目标均命中 | 38/85 | 12/80 |
| 零可见像素查询 | 200 | 228 |
| 零可见仍返回可见点 | 11 | 8 |
| 场景不存在类别检测/涉及帧 | 21 / 19 | 10 / 10 |

零可见查询属于在场但遮挡/视野外，不能称absent；本表每类在场实例唯一，避免把另一同类可见实例算成误报。场景不存在类别只统计原预测conf≥.05类别不在真值实例清单，按全帧计分，未扩充为每个不存在类别的完整查询基准。A旧验收只给primary不可见数量，不覆盖此处所有对象，新增指标不改变原visible分数。

task9腕部布丁有连续13次可见漏检，观测首末横跨4.8秒仿真时间（41–531可见像素）；黄油13次横跨4.4秒（1–9像素）。task8腕部orange有27次跨9.6秒（2–29像素），ketchup24次跨8.8秒（9–760像素）。每次命中或不可见会中断可见失败段；事件额外采样不删除。只是连续已采观测，不证明中间每个控制步都漏检，也不是实际墙钟掉帧/模型实时频率。

![旧task9诊断时间线](../../../runs/B4_figures_20261204/timeline.png)

实际查看原图叠图：task9不可见bbq预测点落在ketchup，场景不存在alphabet_soup点落在salad、cream_cheese点落在边界布丁；task8可见6581/5325像素ketchup的错点落在bbq，零可见alphabet的高置信点落在salad。置信度不是身份保证，错误也不全是难以辨识的微小面积。原图与mask/点对应见[test图](../../../runs/B4_figures_20261204/failure_cases.png)、[validation图](../../../runs/B4_validation_figures_20261204/failure_cases.png)及同目录JSON。

## 实例与接口边界

只读调用A接口做合成反例：[结果](../../../runs/B4_interface_review_20261204/summary.json)。两同类均检出、没有ordinal时正确unknown；左实例漏检后，rank0会落到右实例，无ordinal也因只有一个检测而返回visible。这是检测序号不等于持久身份的已复现接口边界，不是实际模型失败概率。内部`bowl_1`后缀不能证明右物体是所问对象。现有identity_verified=false/actionable=false保持，后续仍需外部身份依据。

接口select绑定帧/像素/模型，但本身不检查当前年龄；调用方应使用A独立最新帧/TTL门控。B未直接修改A接口、权重、数据、候选或公共规则。

## 资源证据、失败与收尾

初始207无设备，204可见7张11GB卡但smi/torch UUID全零。B先用已加载libcudart的cudaDeviceGetPCIBusId独立核查index→PCI，声明认领204/B2，A声明3D，双方通过各自requests协调。远程独立worker_b4、rua-B4_validation_scales_20261204、15分钟上限；运行内验证仅一CUDA设备、实际PCI B2后才加载。

**资源元数据存在未解释冲突。** start stdout曾显示非零UUID，持久gpu_selection和cuda_binding却保存零UUID，complete又保存CUDA_VISIBLE_DEVICES=0。B阶段“实际绑定有效UUID”说法撤回，后续直接远程audit-run读取与归档完全相同；3个推理源文件和固定plan的远程SHA与本地相同，实际PCI记录B2。不能把这些证据提升为有效UUID绑定或签名执行认证；冲突原样保留，不重写、不为了消除冲突重跑。详见[直接远程复核](../../../runs/B4_probe_20261204/run_audit.json)。

13:22上海时间远程终态B2 1MiB/0%，无B模型/会话，后续直接run_audit也无任务脚本；这是当时快照，不代表A不能随后启动3D。B未停止任何A进程。证据[final204](../../../runs/B4_probe_20261204/final204.txt)。Ultralytics因独立settings目录尚未建立回退/tmp/Ultralytics，已保留warning；后续stage创建独立目录，不删共享tmp或升级环境。

审计初次prepared无simulation_time键，写输出前失败，后改从原采集manifest取实际值；未伪造恒定帧率。PowerShell路径通配符rg一次无效、改真实目录限定搜索；数处新增长行/import lint已修正。三项连续段、裁块边界映射、同类去重回归通过，整个worker_b Ruff与compileall通过。原冻结数据/权重未改，模型已释放。最新实现后续应以新B run/输出复跑，不能覆盖本次终态。

## 交接

全部结果已通过coordination/B/requests交A：继续其train-only密集像素/低分辨率监督路线，本包不批准放大/裁块替换候选。后续统一新布局验收还需全对象/primary/腕部/分辨率/不可见/不存在类别及连续漏检指标；本包不消费A新布局测试。复跑入口与脚本在[worker说明](../../../deployment/worker_b/README.md)。机器证据：[独立test诊断](../../../runs/B4_reliability_test_20261204/summary.json)、[独立validation](../../../runs/B4_reliability_validation_20261204/summary.json)、[四条件评价](../../../runs/B4_scales_evaluation_20261204/summary.json)、[最终摘要检查](../../../runs/B4_probe_20261204/final_verification.json)。
