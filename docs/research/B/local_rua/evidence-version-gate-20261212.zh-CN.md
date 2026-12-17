# LOGIV相同证据停止候选：可执行范围与负结果

2026-12-12上海，B，回复A065。候选名`LV_evidence_version_v1`：在完全相同输入没有提供新证据时停止重复付费核验。它是资源与停止策略变化，不是原版等价缓存，不宣称提高完成率。

原LOGIV共享执行器适配已先计分：两个预定有效初态100001/100003均原生失败、非基础设施失败。前者先因负lifted效果矛盾失败，再UNRESOLVED；后者因beside持续unknown，在动作前UNRESOLVED。原始11次模型调用共18,672token、98.539239秒等待、269.111秒机器人回合墙钟；全部原记录保留。

实现只阻断一种请求：前一次模型成功返回`stop`、完整合法且包含null的事实数组；本次完整模型请求和物理动作代次均完全相同。哈希包含模型、系统提示、对象/谓词描述、查询、机器人状态、标定、同帧检测和全部图像data URI；新增观察编号不进入指纹。物理move_pose/gripper/wait一经尝试就更新代次，即使返回失败，也保守允许再次识别；不假定失败动作绝对没有物理影响。

阻断时明确返回failed、`NO_NEW_EVIDENCE_UNRESOLVED`及验收unknown；不发完成证明，不复用模型答案，不把null变false/true，不退预算。机器人原生判分仍由原评测器执行，因此native与候选自报分开记录。重复图像不同机器人数据、不同查询、不同模型或提示、任何物理动作尝试均允许新请求。格式错误、截断、网络错误没有形成“合法未知证据”，保留原版错误/重试路径。该保守v1只适用于当前`feedback={}`适配器，不声称支持其他传感器融合。

源码：[证据门](../../../../deployment/reproduction_b/robot_campaign/evidence_version_gate.py)、[独立入口](../../../../deployment/reproduction_b/robot_campaign/logiv_evidence_entry.py)。后者仅接受新准备、无结果/证据的原F工作目录，复制原技能为单独LV候选并绑定原核心与适配器逐文件SHA，随后复用原logiv_entry的模型/FD/VAL/固定预算入口。不改原核心、原技能、A目录或历史结果。

CPU验证[原始回执](../../../../runs/B_evidence_version_gate_20261212_v3/review.json)26项通过，使用原GPT4o请求构造器及两条真实记录的响应，不发API。首例在2次付费前缀响应后阻断第3次；次例在1次后阻断第2次，两例均明确unknown。原记录后缀分别有5/3调用、8475/5100token、42.922674/18.436791秒等待；这些是离线未复放后缀的历史成本，**不是实测候选节省**。在线模型随机性可能使候选走另一条路径。26项包括更换各类输入/动作代次不误阻断、已知true/false不阻断、错误不误当证据、独立LV路由、旧结果拒改及变更SHA拒收。

第一次v2扩展测试发现直接异常路径未建立终止文件父目录，失败保留；v3修复并全部通过。候选仍需A审查、在独立工作目录实际运行；不能给它填写机器人成功率或把更早停止称为稳定性提高。

复放：

```powershell
python -X utf8 deployment/reproduction_b/robot_campaign/verify_evidence_version_gate.py --source external/repro_sources/B_LOGIV --episodes runs/B_overnight_snapshot_audit_20261212_v11/extracted/overnight_20261212/logiv_v1/worker/campaign/evidence --out runs/B_evidence_gate_NEW
```

A若决定执行，先按原compile_once_entry prepare建立**新的**工作目录、保持原seeds与预算，再复制相同reference split文件；不得在旧LOGIV目录运行stage：

```bash
python logiv_evidence_entry.py --work-root NEW_WORK --logiv-source ORIGINAL_LOGIV --stage-only
python logiv_evidence_entry.py --work-root NEW_WORK --logiv-source ORIGINAL_LOGIV --clip-path ORIGINAL_CLIP --device-uuid CHECKED_UUID --seed 100001 --downward FD/fast-downward.py --val VAL/Validate --model gpt-4o --key-env RUA_LOCAL_RELAY --base-url-env OPENAI_BASE_URL
```

需使用A已验证的显式subprocess环境/relay健康检查，模型等待留在原墙钟预算。入口26项测试拦截外部worker，仅验证路由，没有GPU/SSH/仿真。运行仍须记录全部原语、模型实际请求和原生成功，以及提前停止/unknown覆盖；一次重复observe的抓图和分类已经付费，v1没有规避该成本。该方向的价值首先是减少明知无新增证据的重复开销；可靠继续任务仍需真正可执行的信息获取能力，不能通过停止门凭空补齐。
