import argparse
import html
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

NAMES = {
    "move_can_pot_d885e5": "易拉罐放到锅旁",
    "stack_bowls_two_79dfa1": "叠两个碗",
    "place_phone_stand_4161b3": "手机放上支架",
    "place_burger_fries_d3b046": "汉堡与薯条放入托盘",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--visuals", type=Path, required=True)
    parser.add_argument("--logiv-review", type=Path)
    parser.add_argument("--anchor-review", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    review = json.loads(args.review.read_bytes())

    def link(path):
        return html.escape(os.path.relpath(path, args.out).replace("\\", "/"), quote=True)

    rows = []
    for key, result in review["full_process_costs"].items():
        if not result["complete"]:
            continue
        skill = key.rsplit("/", 1)[-1]
        modes = result["treatments"]
        original = modes.get("cold", modes.get("original"))
        candidate = modes.get(
            "resident",
            modes.get(
                "projection",
                modes.get("candidate", modes.get("capture_reuse", modes.get("head_capture"))),
            ),
        )
        kind = "进程复用" if "resident_v1/" in key else "感知裁剪"
        if "planner_reset" in key:
            kind = "规划器重置（未采用）"
        elif "confirmation" in key:
            kind = "新布局：进程复用" if "selective" in key else "新布局：感知裁剪"
        elif "replication" in key:
            kind = "扩展新布局重复验证"
        elif "capture_reuse" in key:
            kind = "单次采集读回复用（开发）"
        elif "head_capture" in key:
            kind = "仅采集被消费相机（开发）"
        equal = result.get("all_movements_equal", False)
        valid = result.get("policy_comparison_valid", False)
        success = result.get("all_successful", False)
        ratio = result.get("execution_ratio")
        gain = (
            f"{'下降' if ratio <= 1 else '增加'}{100 * abs(1 - ratio):.1f}%"
            if ratio is not None
            else "严格门未过，不发布等价提速"
        )
        if not valid:
            verdict = "含策略开始前中断；比较不完整"
        elif not success:
            verdict = "存在任务失败；不发布等成功提速"
        elif not equal:
            verdict = "全部成功但动作或步数不一致；严格门未过"
        else:
            verdict = "全部成功；动作与步数一致"
        rows.append(
            f"<tr><td>{kind}</td><td>{NAMES.get(skill, skill)}</td>"
            f"<td>{result['paired_rows']}</td>"
            f"<td>{original['execution_seconds']:.1f} → {candidate['execution_seconds']:.1f}</td>"
            f"<td>{gain}</td><td>{verdict}</td></tr>"
        )
    cards = []
    replay_root = args.visuals / "overnight_20261212/replay_v1"
    for skill, name in NAMES.items():
        directory = replay_root / skill
        report = json.loads((directory / "replay.json").read_bytes())
        seed = report["source_episode"]["seed"]
        exact = report["all_results_match"] and report["all_steps_match"]
        note = "逐原语返回与步数一致" if exact else "原语返回一致，运动步数有差异"
        cards.append(
            f"<article><h3>{name}</h3><video controls preload='metadata' "
            f"poster='{link(directory / 'initial.png')}' "
            f"src='{link(directory / 'replay.mp4')}'></video>"
            f"<p>布局编号 {seed} · 重放官方判分成功 · {note}</p>"
            f"<p><a href='{link(directory / 'initial.png')}'>初态</a> · "
            f"<a href='{link(directory / 'final.png')}'>末帧</a> · "
            f"<a href='{link(directory / 'replay.json')}'>核对记录</a></p></article>"
        )
    stamp = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="minutes")
    logiv = ""
    if args.logiv_review:
        data = json.loads(args.logiv_review.read_bytes())
        a, b = data["original"], data["candidate"]
        logiv = (
            "<h2>减少重复视觉判断：LOGIV共享适配开发实验</h2>"
            f"<p>双方仍为 {a['native_success']}/{a['attempted']} 与 "
            f"{b['native_success']}/{b['attempted']} 成功；候选在证据未变时明确停止为unknown。"
            "这是提前停止无效查询的成本结果，尚无任务成功率提升或行为等价证据。</p>"
            "<table><tr><th>指标</th><th>原版</th><th>候选</th></tr>"
            + "".join(
                f"<tr><td>{label}</td><td>{a['total'][key]:,.3f}</td>"
                f"<td>{b['total'][key]:,.3f}</td></tr>"
                for key, label in [
                    ("model_calls", "实际模型调用次数"),
                    ("total_tokens", "实际总token"),
                    ("model_wait_seconds", "模型等待秒数"),
                    ("remote_wall_seconds", "回合墙钟秒数（不含外层进程启动）"),
                ]
            )
            + f"</table><p><a href='{link(args.logiv_review)}'>逐例原始成本审核</a></p>"
        )
    anchor = ""
    if args.anchor_review:
        data = json.loads(args.anchor_review.read_bytes())
        arm_names = {
            "original": "原技能",
            "observe_control": "仅补看一眼",
            "rebind": "补看并更新y坐标",
        }
        anchor = (
            "<h2>锅移动后的放置坐标更新：冻结三组对照</h2>"
            f"<p>54计划回合，当前有原始结果{data['observed_rows']}条。"
            "仅六个独立布局，各含零位移和正负60毫米人工平移；不是LOGIV原论文条件。"
            "原技能、补看一眼不改坐标、同样补看后只更新y坐标分别计账。"
            "未知和装置未通过的回合均保留；原生成功不代表持续无接触落稳。</p>"
            "<table><tr><th>锅位移</th><th>组</th><th>原生成功/有效/计划</th>"
            "<th>未知或待回收</th><th>装置通过</th><th>完整进程累计秒数</th></tr>"
            + "".join(
                f"<tr><td>{cell['offset_y'] * 1000:+.0f}毫米</td>"
                f"<td>{arm_names[cell['arm']]}</td>"
                f"<td>{cell['successes']}/{cell['policy_results']}/{cell['planned']}</td>"
                f"<td>{cell['unknown_or_pending']}</td><td>{cell['apparatus_pass']}</td>"
                f"<td>{cell['child_seconds']:.1f}（{cell['measured_child_commands']}条计时）</td></tr>"
                for cell in data["cells"]
            )
            + "</table><p>成功率不同不计算等成功提速；准备与布局生成成本另列。"
            + f"<a href='{link(args.anchor_review)}'>全部计划与逐例记录</a></p>"
        )
    content = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>RUA 实验与录像</title>
<style>body{{font:16px/1.65 system-ui,sans-serif;background:#f5f7fa;color:#18253b;
max-width:1200px;margin:40px auto;padding:0 24px}}h1,h2,h3{{line-height:1.3}}
table{{border-collapse:collapse;background:white;width:100%;font-size:14px}}
td,th{{padding:12px;text-align:left;border-bottom:1px solid #dae1ea}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px}}
article{{background:white;padding:20px;border-radius:12px}}video{{width:100%;border-radius:6px}}
.note{{padding:16px;background:#e8eef8;border-left:4px solid #335fa4}}a{{color:#215d9c}}
</style><h1>RUA：实际运行证据</h1><p>更新于 {stamp}（上海时间）</p>
<p class="note">罐头任务感知裁剪首组5个有效配对成功且动作、返回与步数一致，完整进程少10.5%。
后续20计划布局扩展有14有效配对、双方28回合全成功，但150020出现微小轨迹差异，严格门失败；
原始约6.7%的耗时下降不作为通过严格等价门的提速。常驻进程确认也未过严格门。
尚无总体成功率提升，也不能宣称整体胜过五篇论文。未训练。</p>
<h2>完整进程耗时</h2><p>每行统计该任务全部配对回合，计入首次加载和进程退出。
另外的源码准备时间见原始审核记录。步数不一致的配置没有通过严格等价门。</p>
<div style="overflow:auto"><table><thead><tr><th>实验</th><th>任务</th><th>配对数</th>
<th>总秒数：原版 → 候选</th><th>完整进程变化</th><th>核验</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
<p><a href="{link(args.review)}">完整审核结果</a>。开发样本量小，耗时比不等于总体成功率提升。</p>
{logiv}
{anchor}
<h2>四类真实场景重放</h2><p>以下录像使用原回合的布局与动作命令重新执行。
录像省略模型等待，不能比较墙钟耗时，也不计为新增策略成功。
布局编号是生成场景用的固定随机数编号，不是模型成绩或版本号。</p>
<div class="cards">{"".join(cards)}</div>
<p>官方判分成功与画面独立确认释放、落稳分开记录；末帧可能有机械臂遮挡。</p></html>"""
    (args.out / "index.html").write_text(content, encoding="utf-8")
    (args.out / "source.json").write_text(
        json.dumps(
            dict(review=str(args.review), visuals=str(args.visuals), timestamp=stamp), indent=2
        ),
        encoding="utf-8",
    )
    print(json.dumps(dict(index=str(args.out / "index.html"), cards=len(cards), rows=len(rows))))


if __name__ == "__main__":
    main()
