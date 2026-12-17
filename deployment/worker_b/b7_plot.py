import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--review',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    report=json.loads(args.review.read_text())
    args.out.mkdir(exist_ok=False)
    fig,axes=plt.subplots(1,2,figsize=(11,4),layout='constrained')
    for offset,mode,label,color in [(-.2,'vla_only','VLA only','#636363'),
                                    (.2,'hybrid','Hybrid','#3182bd')]:
        tasks=sorted(p['task'] for p in report['pairs'])
        runs=[report['episodes'][f'{mode}_t{task}_s0']['result'] for task in tasks]
        bars=axes[0].bar([i+offset for i in range(len(tasks))],
                         [r['control_s'] for r in runs],width=.38,label=label,color=color)
        axes[0].bar_label(bars,labels=[f"{r['control_s']:.1f}"+(
            '\nfailed: budget' if not r['environment_success'] else '') for r in runs])
        bars=axes[1].bar([i+offset for i in range(len(tasks))],
                         [r['vla_calls'] for r in runs],width=.38,label=label,color=color)
        axes[1].bar_label(bars)
    for axis in axes:
        axis.set_xticks(range(len(tasks)),[f'Task {task}' for task in tasks])
        axis.legend()
    axes[0].set_ylabel('Control wall time (seconds)')
    axes[1].set_ylabel('VLA requests (five actions per chunk)')
    fig.suptitle('Two development tasks; task3 baseline failed, so no task3 speed ratio')
    fig.savefig(args.out/'paired_control.png',dpi=170)
    plt.close(fig)


if __name__=='__main__':
    main()
