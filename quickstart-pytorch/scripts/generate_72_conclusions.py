import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate conclusion report for 72-run results")
    parser.add_argument("--merged-csv", type=Path, required=True, help="Path to merged_72_results.csv")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for report and figures")
    return parser.parse_args()


def load_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def as_index(rows: list[dict]) -> dict:
    ret = {}
    for r in rows:
        key = (r["mode"], int(r["clients"]), r["dataset"], r["strategy"])
        ret[key] = {
            **r,
            "clients": int(r["clients"]),
            "final_accuracy": float(r["final_accuracy"]),
            "final_loss": float(r["final_loss"]),
        }
    return ret


def write_gap_table(indexed: dict, out_csv: Path) -> list[dict]:
    datasets = sorted({k[2] for k in indexed})
    strategies = sorted({k[3] for k in indexed})
    clients = sorted({k[1] for k in indexed})

    rows = []
    for c in clients:
        for ds in datasets:
            for st in strategies:
                p = indexed[("plaintext", c, ds, st)]["final_accuracy"]
                m = indexed[("mkhe", c, ds, st)]["final_accuracy"]
                rows.append(
                    {
                        "clients": c,
                        "dataset": ds,
                        "strategy": st,
                        "plaintext_acc": p,
                        "mkhe_acc": m,
                        "gap_abs": abs(p - m),
                        "gap_signed": m - p,
                    }
                )

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "clients",
                "dataset",
                "strategy",
                "plaintext_acc",
                "mkhe_acc",
                "gap_abs",
                "gap_signed",
            ],
        )
        w.writeheader()
        for r in rows:
            w.writerow(
                {
                    "clients": r["clients"],
                    "dataset": r["dataset"],
                    "strategy": r["strategy"],
                    "plaintext_acc": f"{r['plaintext_acc']:.6f}",
                    "mkhe_acc": f"{r['mkhe_acc']:.6f}",
                    "gap_abs": f"{r['gap_abs']:.6f}",
                    "gap_signed": f"{r['gap_signed']:.6f}",
                }
            )

    return rows


def write_dataset_ranking(indexed: dict, out_csv: Path) -> list[dict]:
    datasets = sorted({k[2] for k in indexed})
    clients = sorted({k[1] for k in indexed})
    strategies = sorted({k[3] for k in indexed})

    rows = []
    for ds in datasets:
        p_vals = []
        m_vals = []
        for c in clients:
            for st in strategies:
                p_vals.append(indexed[("plaintext", c, ds, st)]["final_accuracy"])
                m_vals.append(indexed[("mkhe", c, ds, st)]["final_accuracy"])
        p_avg = sum(p_vals) / len(p_vals)
        m_avg = sum(m_vals) / len(m_vals)
        rows.append(
            {
                "dataset": ds,
                "plaintext_avg_acc": p_avg,
                "mkhe_avg_acc": m_avg,
                "gap_avg_abs": abs(p_avg - m_avg),
            }
        )

    rows.sort(key=lambda x: x["mkhe_avg_acc"], reverse=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["dataset", "plaintext_avg_acc", "mkhe_avg_acc", "gap_avg_abs"],
        )
        w.writeheader()
        for r in rows:
            w.writerow(
                {
                    "dataset": r["dataset"],
                    "plaintext_avg_acc": f"{r['plaintext_avg_acc']:.6f}",
                    "mkhe_avg_acc": f"{r['mkhe_avg_acc']:.6f}",
                    "gap_avg_abs": f"{r['gap_avg_abs']:.6f}",
                }
            )
    return rows


def write_clients_trend(indexed: dict, out_csv: Path) -> list[dict]:
    clients = sorted({k[1] for k in indexed})
    datasets = sorted({k[2] for k in indexed})
    strategies = sorted({k[3] for k in indexed})

    rows = []
    for c in clients:
        p_vals = []
        m_vals = []
        for ds in datasets:
            for st in strategies:
                p_vals.append(indexed[("plaintext", c, ds, st)]["final_accuracy"])
                m_vals.append(indexed[("mkhe", c, ds, st)]["final_accuracy"])
        p_avg = sum(p_vals) / len(p_vals)
        m_avg = sum(m_vals) / len(m_vals)
        rows.append(
            {
                "clients": c,
                "plaintext_avg_acc": p_avg,
                "mkhe_avg_acc": m_avg,
                "gap_avg_abs": abs(p_avg - m_avg),
            }
        )

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["clients", "plaintext_avg_acc", "mkhe_avg_acc", "gap_avg_abs"],
        )
        w.writeheader()
        for r in rows:
            w.writerow(
                {
                    "clients": r["clients"],
                    "plaintext_avg_acc": f"{r['plaintext_avg_acc']:.6f}",
                    "mkhe_avg_acc": f"{r['mkhe_avg_acc']:.6f}",
                    "gap_avg_abs": f"{r['gap_avg_abs']:.6f}",
                }
            )
    return rows


def plot_gap_distribution(gap_rows: list[dict], out_png: Path) -> None:
    vals = sorted(r["gap_abs"] for r in gap_rows)
    if not vals:
        return
    n = len(vals)
    cdf = [(i + 1) / float(n) for i in range(n)]

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.plot(vals, cdf, marker="o", linewidth=2)
    ax.set_title("CDF of |Accuracy Gap| (Plaintext vs MKHE)")
    ax.set_xlabel("|gap|")
    ax.set_ylabel("Cumulative Ratio")
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(out_png, dpi=220)
    plt.close(fig)


def plot_clients_trend(client_rows: list[dict], out_png: Path) -> None:
    x = [r["clients"] for r in client_rows]
    p = [r["plaintext_avg_acc"] for r in client_rows]
    m = [r["mkhe_avg_acc"] for r in client_rows]

    fig, ax = plt.subplots(figsize=(7.8, 4.8))
    ax.plot(x, p, marker="o", linewidth=2, label="plaintext")
    ax.plot(x, m, marker="o", linewidth=2, label="mkhe")
    ax.set_title("Accuracy Trend vs Participants (avg over datasets+strategies)")
    ax.set_xlabel("Participants")
    ax.set_ylabel("Average Final Accuracy")
    ax.set_ylim(0.0, 1.0)
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_png, dpi=220)
    plt.close(fig)


def write_markdown_report(gap_rows: list[dict], ds_rows: list[dict], client_rows: list[dict], out_md: Path) -> None:
    gaps = [r["gap_abs"] for r in gap_rows]
    mean_gap = sum(gaps) / len(gaps)
    max_gap = max(gaps)
    min_gap = min(gaps)

    by_strategy = defaultdict(list)
    for r in gap_rows:
        by_strategy[r["strategy"]].append(r["gap_abs"])

    lines = []
    lines.append("# 72组实验结论报告（论文可用）")
    lines.append("")
    lines.append("## 1. 明密文精度差距统计")
    lines.append("")
    lines.append(f"- 平均绝对差距: {mean_gap:.4f}")
    lines.append(f"- 最大绝对差距: {max_gap:.4f}")
    lines.append(f"- 最小绝对差距: {min_gap:.4f}")
    lines.append("- 分策略平均绝对差距:")
    for st in sorted(by_strategy):
        vals = by_strategy[st]
        lines.append(f"  - {st}: {sum(vals)/len(vals):.4f}")
    lines.append("")

    lines.append("## 2. 数据集排名与敏感性")
    lines.append("")
    lines.append("按 MKHE 平均精度排序（高到低）:")
    for idx, r in enumerate(ds_rows, start=1):
        lines.append(
            f"- {idx}. {r['dataset']}: mkhe={r['mkhe_avg_acc']:.4f}, plaintext={r['plaintext_avg_acc']:.4f}, |gap|={r['gap_avg_abs']:.4f}"
        )
    lines.append("")

    lines.append("## 3. 参与方数量增长趋势")
    lines.append("")
    lines.append("- 参与方规模增长下，明文与密文平均精度如下:")
    for r in client_rows:
        lines.append(
            f"  - clients={r['clients']}: plaintext={r['plaintext_avg_acc']:.4f}, mkhe={r['mkhe_avg_acc']:.4f}, |gap|={r['gap_avg_abs']:.4f}"
        )
    lines.append("")

    lines.append("## 附件")
    lines.append("")
    lines.append("- gap_stats.csv")
    lines.append("- dataset_ranking.csv")
    lines.append("- clients_trend.csv")
    lines.append("- plot_gap_distribution.png")
    lines.append("- plot_clients_trend_overlay.png")

    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = load_rows(args.merged_csv)
    indexed = as_index(rows)

    gap_rows = write_gap_table(indexed, out_dir / "gap_stats.csv")
    ds_rows = write_dataset_ranking(indexed, out_dir / "dataset_ranking.csv")
    client_rows = write_clients_trend(indexed, out_dir / "clients_trend.csv")

    plot_gap_distribution(gap_rows, out_dir / "plot_gap_distribution.png")
    plot_clients_trend(client_rows, out_dir / "plot_clients_trend_overlay.png")

    write_markdown_report(
        gap_rows,
        ds_rows,
        client_rows,
        out_dir / "REPORT_72_conclusions.md",
    )

    print(f"report_dir={out_dir}")


if __name__ == "__main__":
    main()
