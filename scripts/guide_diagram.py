"""把「读懂本文」的论证框架画成竖向流程图 PNG，嵌到首页导读。

用法:
    python guide_diagram.py <spec.json> <out.png> [--theme clinical|ml|general]

spec.json:
{
  "title": "论证框架",
  "nodes": [
    {"label": "问题", "text": "……"},
    {"label": "方法", "text": "……"}
  ],
  "edges": [[0, 1], [1, 2]]   # 可省略，缺省按顺序首尾相连
}
"""
import argparse
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

THEME = {
    "clinical": ("#1f6f8b", "#e9f3f7"),
    "ml": ("#262626", "#f0f0f0"),
    "general": ("#5a4636", "#f6f1ea"),
}


def wrap_cn(text: str, n: int) -> list:
    """按每行 n 个字符折行（中西混排按字符数近似，足够流程图用）。"""
    out, cur = [], ""
    for ch in text:
        cur += ch
        if len(cur) >= n:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out or [""]


def render(spec: dict, out: str, theme: str) -> None:
    title = spec.get("title", "论证框架")
    nodes = spec["nodes"]
    edges = spec.get("edges") or [(i, i + 1) for i in range(len(nodes) - 1)]
    color, bg = THEME.get(theme, THEME["general"])

    fig_w = 7.2
    box_w = 6.0
    box_x = (fig_w - box_w) / 2
    pad = 0.16
    label_h = 0.26
    text_h = 0.21
    gap = 0.34
    chars = 34

    boxes = []
    for nd in nodes:
        lines = wrap_cn(nd.get("text", ""), chars)
        h = pad * 2 + label_h + 0.06 + text_h * len(lines)
        boxes.append((nd.get("label", ""), lines, h))
    total_h = 0.55 + sum(h for _, _, h in boxes) + gap * max(0, len(boxes) - 1) + 0.15

    fig = plt.figure(figsize=(fig_w, max(2.4, total_h * 0.82)))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, fig_w)
    ax.set_ylim(0, total_h)
    ax.axis("off")

    ax.text(fig_w / 2, total_h - 0.08, title, ha="center", va="top",
            fontsize=14, fontweight="bold", color=color)

    y = total_h - 0.5
    centers = []
    for label, lines, h in boxes:
        y0 = y - h
        ax.add_patch(FancyBboxPatch(
            (box_x, y0), box_w, h, boxstyle="round,pad=0.02,rounding_size=0.1",
            fc=bg, ec=color, lw=1.3))
        ax.text(fig_w / 2, y - pad, label, ha="center", va="top",
                fontsize=13, fontweight="bold", color=color)
        ax.text(fig_w / 2, y - pad - label_h - 0.05, "\n".join(lines),
                ha="center", va="top", fontsize=11, color="#2b2b2b", linespacing=1.55)
        centers.append((fig_w / 2, y - h / 2))
        y = y0 - gap

    for a, b in edges:
        x, ya = centers[a]
        _, yb = centers[b]
        ax.annotate("", xy=(x, yb), xytext=(x, ya),
                    arrowprops=dict(arrowstyle="-|>", color=color, lw=1.6,
                                    shrinkA=0, shrinkB=0))

    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--theme", default="general")
    a = ap.parse_args()
    try:
        spec = json.load(open(a.spec, encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"读 spec 失败: {e}", file=sys.stderr)
        return 1
    render(spec, a.out, a.theme)
    print(f"已生成框架图: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
