import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    run = args.run.absolute()
    report = json.loads((run / "report.json").read_text(encoding="utf-8"))
    if report["status"] != "completed":
        raise ValueError("Simulation did not complete")
    results = report["replay_results"]
    total_steps = report["action_steps"] + sum(16 + r["steps"] for r in results)
    displacement_cm = results[0]["disturbance_eef_displacement_m"] * 100
    rows = "".join(
        f"<tr><td>恢复 {r['repeat'] + 1}</td><td>{r['matching_steps']}/{r['steps']}</td>"
        f"<td>{r['max_state_abs_diff']}</td><td>{r['main_exact_frames']}/{r['steps']}</td>"
        f"<td>{r['wrist_exact_frames']}/{r['steps']}</td>"
        f"<td>{r['depth_exact_frames']}/{r['steps']}</td>"
        f"<td>{'成功' if r['final_native_success'] else '失败'}</td></tr>"
        for r in results
    )
    html = f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>RUA 实际仿真结果 · 2026-12-08</title>
<style>body{{font:17px/1.65 system-ui;max-width:1100px;margin:32px auto;padding:0 20px}}
video,img{{max-width:100%;height:auto}}td,th{{border:1px solid #bbb;padding:8px}}
table{{border-collapse:collapse}}code{{background:#eee;padding:2px 6px}}</style>
<h1>机械臂抓取、搬运、放入篮子：仿真已完成</h1>
<p>本机 Windows / LIBERO-PRO，object_swap task 0、seed 0。以下视频来自本次新运行。
动作来自已有真值脚本的固定记录，本轮没有调用 4B、大模型或 VLA。</p>
<p>总动作 {report["action_steps"]} 步，其中 {report["nonzero_translation_actions"]} 步有平移；
末端累计移动 {report["eef_path_length_m"]:.3f} 米，物体最大抬高
{report["object_max_lift_m"] * 100:.1f} 厘米，官方成功首次出现在第
{report["baseline_first_native_success_step"]} 步，结束仍成功。</p>
<p>原始轨迹模拟时长 {report["simulated_duration_s"]:.2f} 秒。
整个验证程序（原始轨迹＋{len(results)}次续跑＋录像编码等）墙钟
{report["wall_elapsed_s"]:.1f} 秒，
不能当作单任务延时或模型推理时间。</p>
<h2>完整抓放录像</h2><video controls preload="metadata" src="baseline.mp4"></video>
<p>每幅录像里左侧是外部相机，右侧是夹爪相机。录像按模拟时间播放。</p>
<h2>保存现场、执行其他动作、恢复后继续</h2>
<p>第 {report["checkpoint_step"]} 步保存现场，物体已被抬起。
每次测试从任务末尾再执行 16 步其他动作，夹爪位移约 {displacement_cm:.1f} 厘米，
然后恢复保存现场，
重放余下 {results[0]["steps"]} 步。下面左半是原始续跑，右半是恢复后的续跑。</p>
<video controls preload="metadata" src="replay_0.mp4"></video>
<table><tr><th>测试</th><th>全部检查匹配步数</th><th>最大物理状态误差</th>
<th>主相机一致</th><th>腕部相机一致</th><th>双深度一致</th><th>官方结果</th></tr>{rows}</table>
<p>这些重复共享一个现场和动作序列，不能算多个独立任务。
这里只验证已采集字段与该动作序列，不声称完成所有环境的状态恢复验证。</p>
<h2>关键画面</h2><img src="overview.png" alt="初态、接近、抬起、搬运、放入、撤回">
<p><a href="report.json">原始结果 JSON</a> · <a href="telemetry.jsonl">逐步日志</a> ·
<a href="baseline.gif">完整动图</a> · <a href="comparison.gif">恢复对比动图</a></p>
<p>本轮证明可运行的抓放仿真和该现场的续跑重现；
没有测量在线模型成功率、token 节省或十倍延时提升。</p>
</html>"""
    (run / "index.html").write_text(html, encoding="utf-8")
    readme = f"""# 2026-12-08 真实运动仿真结果

双击 `index.html` 查看本次完整录像、恢复对比、结果表和关键画面。

- 任务：抓取 alphabet soup 并放入 basket。本次新运行官方最终成功。
- {report["action_steps"]} 个动作，{report["nonzero_translation_actions"]} 步包含平移，
  末端累计移动 {report["eef_path_length_m"]:.3f} m。
- 物体最大抬高 {report["object_max_lift_m"]:.4f} m，
  第 {report["baseline_first_native_success_step"]} 步首次官方成功。
- 第 {report["checkpoint_step"]} 步存现场；末尾额外执行 16 步其他动作，
  再恢复并续跑 {results[0]["steps"]} 步，重复 {len(results)} 次。
- 逐次匹配步数：{[(r["matching_steps"], r["steps"]) for r in results]}。
  比较物理 state、控制输出、项目时钟、observable、双 RGB、双 depth 和 native success。
- 完整程序墙钟 {report["wall_elapsed_s"]:.1f}s，
  包含全部 {total_steps} 个执行步、观测、初始化和录像编码。
- baseline 模拟时长 {report["simulated_duration_s"]:.2f}s。
  整套验证耗时不能当作单次抓放延时。

本轮播放既有真值脚本记录的固定动作；未请求在线 4B、VLA 或大模型。
同现场重复是工程重现验证，不是独立成功率或新 benchmark 成绩，不证明 token/延时目标达成。
原始运行脚本的精确副本和 SHA 保存在本目录；活动代码的小修正不会覆盖此记录。

从项目目录重新运行（会创建独立带时间戳目录）：

```powershell
powershell -ExecutionPolicy Bypass -File deployment/hybrid/run_moving_demo.ps1
```
"""
    (run / "README.zh-CN.md").write_text(readme, encoding="utf-8")
    print(json.dumps({"viewer": str(run / "index.html"), "status": report["status"]}))


if __name__ == "__main__":
    main()
