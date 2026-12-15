"""把中英对照 Markdown 里的表格重绘成图（论文数据的再表达）。

用法:
    python table_to_plot.py <md> --table "表 E.1" --metric "验证损失" --out out.png \
        [--ylabel "验证损失"] [--title "SFT 实验：验证损失随训练 token"] [--preview]

- --table  表格题注里出现的关键字（如「表 E.1」）
- --metric 指标列里出现的子串（如「验证损失」），同一子串的行画成多条线
- 表头首列=系列名，次列=指标，其余列=横轴（列名里的数字即刻度，如 27B → 27）
- 「–」「-」「—」视为缺测，跳过该点不断线
- --preview 只打印解析结果，不出图
"""
import argparse
import os
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

PALETTE = [
    ("vanilla", "#111827"),
    ("upcycling", "#8b5cf6"),
    ("expert", "#f97316"),
    ("model", "#22c55e"),
    ("layer", "#3b82f6"),
    ("18-layer", "#0ea5e9"),
]
FALLBACK = ["#ef4444", "#14b8a6", "#a855f7", "#eab308"]
MISSING = {"–", "-", "—", "", "n/a", "N/A", "NA", "nan"}
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def color_for(name: str, i: int) -> str:
    low = name.lower()
    for key, c in PALETTE:
        if key in low:
            return c
    return FALLBACK[i % len(FALLBACK)]


def find_table(lines: list, key: str) -> list:
    """返回题注含 key 的那张表的所有行（不含题注本身）。"""
    start = None
    for i, line in enumerate(lines):
        if key in line and line.strip().startswith("**"):
            start = i
            break
    if start is None:
        raise ValueError(f"未找到题注含「{key}」的表格")
    rows, begun = [], False
    for line in lines[start + 1:]:
        s = line.strip()
        if s.startswith("|"):
            rows.append(s)
            begun = True
        elif begun:
            break
    if not rows:
        raise ValueError(f"「{key}」题注后没有表格")
    return rows


def parse(rows: list) -> tuple:
    def cells(r: str) -> list:
        return [c.strip() for c in r.strip().strip("|").split("|")]

    header = cells(rows[0])
    body = [cells(r) for r in rows[1:] if not set("".join(cells(r))) <= set("-: ")]
    return header, body


def to_num(cell: str) -> float:
    if cell.strip() in MISSING:
        return float("nan")
    m = NUM_RE.search(cell)
    return float(m.group()) if m else float("nan")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("--table", required=True)
    ap.add_argument("--metric", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--ylabel", default="")
    ap.add_argument("--xlabel", default="", help="横轴标签，缺省不写（旧版写死「训练 token（B）」）")
    ap.add_argument("--title", default="")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--exact", action="store_true", help="指标列须完全等于 --metric")
    a = ap.parse_args()

    lines = open(a.md, encoding="utf-8").read().splitlines()
    header, body = parse(find_table(lines, a.table))

    xlabels = header[2:]
    xs = []
    for i, lab in enumerate(xlabels):
        m = NUM_RE.search(lab)
        xs.append(float(m.group()) if m else float(i))

    series = []
    hit_metrics = []
    for row in body:
        if len(row) < 3:
            continue
        ok = (row[1].strip() == a.metric.strip()) if a.exact else (a.metric in row[1])
        if not ok:
            continue
        if row[1] not in hit_metrics:
            hit_metrics.append(row[1])
        ys = [to_num(c) for c in row[2:2 + len(xs)]]
        series.append((row[0], ys))

    if not series:
        print(f"没有行的指标列包含「{a.metric}」", file=sys.stderr)
        return 1

    def canon(m: str, all_hits: list) -> str:
        """「留出损失」与「留出损失 Held-out loss」是同一指标，归并。"""
        for other in all_hits:
            if other != m and (m.startswith(other) or other.startswith(m)):
                return other if len(other) < len(m) else m
        return m

    groups = {canon(m, hit_metrics) for m in hit_metrics}
    if len(groups) > 1:
        print("「%s」命中了多个指标，请用更长的 --metric 或加 --exact：" % a.metric,
              file=sys.stderr)
        for m in sorted(groups):
            print(f"  - {m}", file=sys.stderr)
        return 3

    if a.preview:
        print(f"横轴: {list(zip(xlabels, xs))}")
        for name, ys in series:
            print(f"{name}: {ys}")
        return 0

    if not a.out:
        print("需要 --out 指定输出图片", file=sys.stderr)
        return 2

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(6.4, 3.5), dpi=200)
    for i, (name, ys) in enumerate(series):
        ax.plot(xs, ys, marker="o", markersize=4.5, linewidth=1.7,
                color=color_for(name, i), label=name)
    ax.set_xlabel(a.xlabel) if a.xlabel else None
    ax.set_ylabel(a.ylabel or a.metric)
    if a.title:
        ax.set_title(a.title, fontsize=10.5, loc="left")
    ax.grid(True, color="#e5e7eb", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(frameon=False, fontsize=8.5)
    ax.tick_params(labelsize=8.5)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    fig.savefig(a.out, bbox_inches="tight")
    print(f"已生成: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
