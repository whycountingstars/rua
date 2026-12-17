import json
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1"
LOCAL = [
    ("libero_90", 76, "单杯抓放", "reach_acceleration", "杯柄可见但非强制抓取点；已做三组演示"),
    ("libero_90", 84, "多杯中选红杯", "instance_identity", "需颜色/实例身份；当前拒绝直接认证"),
    (
        "libero_90",
        27,
        "瓶子放窄酒架",
        "narrow_placement",
        "瓶盖定位可辅助接近，终点需要瓶体姿态和酒架",
    ),
    ("libero_90", 74, "书本插左槽", "narrow_placement", "当前识别不支持书脊/槽口，必须补能力"),
    ("libero_90", 16, "前碗叠中碗", "alignment", "需要碗口与姿态，不由当前三类部位模型支持"),
    (
        "libero_90",
        63,
        "先叠碗再整体入托盘",
        "dependency_and_persistence",
        "最终同时满足叠放和入托盘；初态未满足",
    ),
    ("libero_goal", 3, "开抽屉后放碗", "dependency", "终点只有放入谓词，开抽屉是过程前提"),
    ("libero_90", 23, "关下抽屉再开上抽屉", "articulation", "需两个关节状态；并非严格物理先后依赖"),
    (
        "libero_10",
        3,
        "碗入抽屉再关抽屉",
        "dependency_and_occlusion",
        "需容纳关系、柜门关节和持久效果",
    ),
    (
        "libero_10",
        9,
        "杯入微波炉再关门",
        "dependency_and_occlusion",
        "杯柄支持有限；多杯身份和门把手不支持",
    ),
]
EXTERNAL = [
    (
        "RLBench",
        "close_laptop_lid",
        "关笔记本屏幕",
        "current_screen_head",
        "rlbench/tasks/close_laptop_lid.py",
        "CoppeliaSim/PyRep + RLBench专用策略；角度/姿态判断待补",
    ),
    (
        "RLBench",
        "open_wine_bottle",
        "旋开并移除瓶盖",
        "current_cap_head",
        "rlbench/tasks/open_wine_bottle.py",
        "旋转动作、接触、角度与拆离判断；仅2D点不够",
    ),
    (
        "RLBench",
        "insert_onto_square_peg",
        "方环套入指定柱",
        "precise_pose",
        "rlbench/tasks/insert_onto_square_peg.py",
        "未训练的环/柱姿态识别与低层动作策略",
    ),
    (
        "RLBench",
        "slide_cabinet_open_and_place_cups",
        "拉开滑柜再放杯",
        "part_and_dependency",
        "rlbench/tasks/slide_cabinet_open_and_place_cups.py",
        "把手识别、柜门关节、杯子释放验收",
    ),
    (
        "RLBench",
        "put_all_groceries_in_cupboard",
        "多件杂货收进柜子",
        "long_horizon",
        "rlbench/tasks/put_all_groceries_in_cupboard.py",
        "逐件身份、放入关系及多物体持续验收",
    ),
    (
        "ManiSkill",
        "PegInsertionSide-v1",
        "侧向插销入孔",
        "precise_pose",
        "mani_skill/envs/tasks/tabletop/peg_insertion_side.py",
        "SAPIEN/ManiSkill环境和配套策略；新类别/姿态",
    ),
    (
        "robosuite",
        "ToolHang",
        "装好支架再挂工具",
        "precise_dependency",
        "robosuite/environments/manipulation/tool_hang.py",
        "环境曾本地一步验证；无当前工具/支架视觉和动作策略",
    ),
    (
        "robosuite",
        "NutAssemblyRound",
        "圆螺母套柱",
        "precise_pose",
        "robosuite/environments/manipulation/nut_assembly.py",
        "环境曾本地一步验证；新类别识别和配套动作策略",
    ),
    (
        "calvin",
        "five_step_sequences",
        "五条指令连续执行",
        "five_step_long_horizon",
        "calvin_models/calvin_agent/evaluation/multistep_sequences.py",
        "CALVIN/PyBullet和配套checkpoint；原协议逐子任务给指令，不能声称独立高层拆解",
    ),
    (
        "robocasa",
        "PrepareCoffee",
        "取杯、对准出水口、启动咖啡机",
        "part_and_dependency",
        "robocasa/environments/kitchen/composite/brewing/prepare_coffee.py",
        "RoboCasa资产/机器人与配套checkpoint；出水口/按钮/启动状态待补",
    ),
    (
        "robocasa",
        "PrepareDishwasher",
        "开洗碗机并拉出碗架",
        "articulated_dependency",
        "robocasa/environments/kitchen/composite/loading_dishwasher/prepare_dishwasher.py",
        "RoboCasa资产和配套策略；门/架部位与关节状态",
    ),
    (
        "robocasa",
        "LoadDishwasher",
        "两件餐具入洗碗机再关门",
        "long_horizon",
        "robocasa/environments/kitchen/composite/loading_dishwasher/load_dishwasher.py",
        "RoboCasa资产和配套策略；杯碗身份、碗架、门部位与持续关系验收",
    ),
]


def main():
    catalog = json.loads((OUT / "catalog.json").read_bytes())
    local = []
    for suite, task, label, factor, needs in LOCAL:
        row = next(r for r in catalog["tasks"] if r["suite"] == suite and r["task"] == task)
        assert row["init_exists"] and row["bddl_exists"] and "parse_error" not in row
        local.append(
            {
                **row,
                "label_zh": label,
                "evaluation_factor": factor,
                "capability_gap": needs,
                "policy_results_not_used_for_selection": True,
            }
        )
    external = []
    for family, task, label, factor, path, needs in EXTERNAL:
        folder = OUT / "official_sources" / family
        audit = json.loads((folder / "audit.json").read_bytes())
        assert (folder / path).is_file(), (family, path)
        external.append(
            dict(
                family=family,
                task=task,
                label_zh=label,
                evaluation_factor=factor,
                source_path=path,
                commit=audit["commit"],
                source_url=f"https://github.com/{audit['repo']}/blob/{audit['commit']}/{path}",
                source_sha256=__import__("hashlib")
                .sha256((folder / path).read_bytes())
                .hexdigest(),
                requirements=needs,
                local_full_policy_deployed=False,
            )
        )
    panel = {
        "schema": "task-fit-panel-v1",
        "local_candidates": local,
        "external_candidates": external,
        "selection_order": [
            "任务要求是否依赖部位/先后顺序",
            "官方条件是否真实反映任务",
            "初态非完成与布局多样性",
            "当前能力与环境可运行性",
        ],
        "local_static_entries_not_independent_benchmarks": 295,
        "method_grid": [
            {"id": "policy_only", "name": "直接动作模型", "purpose": "量化基础策略是否本身足够"},
            {
                "id": "reactive",
                "name": "逐轮大模型决策",
                "purpose": "量化高层调用token/等待；非RPent官方结果",
            },
            {"id": "staged_whole", "name": "分阶段＋整物体识别", "purpose": "定位拆解及验收的贡献"},
            {
                "id": "staged_part",
                "name": "分阶段＋部位识别",
                "purpose": "在其余完全相同情况下定位部位贡献",
            },
            {
                "id": "staged_no_recovery",
                "name": "关闭持久效果恢复",
                "purpose": "定位长任务恢复贡献",
            },
            {
                "id": "semantic_4b_ablation",
                "name": "4B文字实体提取开关",
                "purpose": "控制视觉/动作一致，单独测语义token和延时",
            },
        ],
        "mandatory_controls": [
            "同任务/真实初态/相机/模型权重/工具权限/动作与墙钟预算",
            "每模型请求按同一规则固定动作随机种子；交替实验顺序；必要时重复",
            "每任务先冻结至少5个真正不同布局，按模型调用前的状态和物体布局核验",
            "提前排除损坏/初始已满足任务；开始执行后的失败全部保留",
            "逐项目标首次满足和失效时间只事后判分；不作执行真值",
            "主成功用官方定义，另计释放/退手/稳定完成、错误动作、干扰与恢复",
            "单独统计模型阻塞时间、服务推理、网络、仿真步进，未知不冒充零",
            "固定受控干扰配对保留无干扰组，不能称自然失败率",
            "本地识别实际驱动步数/触发切换/恢复次数；旁观不能归因",
            "报告任务全体和分类型结果，不按最终成功挑选展示",
        ],
        "deployment_gates": [
            "目标身份、部位和位置可用",
            "关系/角度/释放验收可用",
            "动作策略能遵守单主体指令",
            "真实阶段切换及恢复通过",
            "独立布局对照验收后才讨论优势",
        ],
        "not_completed": [
            "RLBench/ManiSkill/CALVIN/RoboCasa完整部署与任务执行",
            "新长任务中真实视觉阶段验收与多方法在线对照",
            "统计成功率或90%定位/十倍等待下降结论",
        ],
    }
    (OUT / "selected_panel.json").write_text(
        json.dumps(panel, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps({"local": len(local), "external": len(external), "sources_checked": True}),
        flush=True,
    )


if __name__ == "__main__":
    main()
