"""从中英对照 Markdown 生成「导读」骨架 + 可自动核对的清单。

用法:
    python paper_digest.py <md|txt> [--out 导读.md]

脚本只做可机械核对的部分：章节树、图/表清单、交叉引用检查、空模板。
题注识别同时支持：
    图 3（Figure 3）：… ／ 图 3：… ／ **Figure 3:** … ／ Figure 3. … ／
    Figure 3 Caption text … ／ Table II: … ／ Figure A1. … ／ Fig. 3 …
论证链、主张—证据对应、局限等判断由 agent 填写。
"""
import argparse
import os
import re
import sys

# 罗马数字分支也要 (?![A-Za-z])：否则「视图 View」会被读成「图 V」
ID = r"([IVX]{1,4}(?![A-Za-z])|[A-Z](?![A-Za-z])(?:\.[0-9]+|[0-9]+)?|[0-9]+(?:\.[0-9]+)?)"
# 中文「表」要排除词语里的用法（发表/代表/列表/图表…），否则「在线发表 2026-04-22」会被读成表 2026、04、22
KEY = r"(图|Figures?|FIGURES?|Figs?\.?|FIGS?\.?|Tables?|TABLES?|Tabs?\.?|TABS?\.?|(?<![发代列图报年仪手外电量价目钟])表)"
# 题注分隔：冒号/全角括号、句点+空格、竖线，或空格后接大写字母、希腊字母、数字、左括号（如「Figure 5 ηmax…」），
# 或「空格 + 左括号」（Figure 3 (a)…）。半角括号紧贴编号（Fig.3(a) summarises…）是正文引用，不算题注。
CAP_HEAD = re.compile(
    rf"^\*{{0,2}}\s*{KEY}\s*{ID}"
    rf"(\s*[：:（]|\s+[(（]|\s*\*{{0,2}}[.．]\*{{0,2}}\s|[|｜]"
    rf"|\s+(?=[A-ZΑ-Ωα-ω0-9(（])|\s+[a-z]\s*[.．])",
    re.UNICODE)
REF_ANY = re.compile(rf"{KEY}\s*{ID}", re.UNICODE)
# 列表续项：「, 2」「and 2」「–3」之类。逗号续项要过守门（见 iter_refs），
# 否则「Figure 6, 79.6% of …」会把 79.6 当图号、「Table 12, 64 distinct…」把 64 当表号。
_SEP_ID = re.compile(rf"\s*(?:,\s*and\b|and\b|&|,|、|–|—|-)\s*{ID}", re.UNICODE)
MAX_CAP_LEN = 160


def iter_refs(line: str):
    """产出 (kind, id)：单条引用 + and/逗号/区间列表（Table I and II、Figures 1, 2, and 3、Figures 1–3）。

    逗号续项只在后面跟编号式结尾（标点/行尾）时才收；后接 % 或小写词的按正文打断，
    例如「Figure 6, 79.6% of …」「Table 2, S hardly changes…」。
    """
    pos = 0
    while True:
        m = REF_ANY.search(line, pos)
        if not m:
            break
        kind = kind_of(m.group(1))
        seq = [m.group(2)]
        end = m.end()
        while True:
            s = _SEP_ID.match(line, end)
            if not s:
                break
            tok = s.group(0)
            if "and" not in tok and ("," in tok or "、" in tok):
                tail = line[s.end():s.end() + 12]
                if tail.startswith("%") or tail.startswith("％") or re.match(r"\s+[a-z]", tail):
                    break
                if "." in s.group(1):
                    break
            seq.append(s.group(1))
            end = s.end()
        for i in seq:
            yield kind, i
        # 区间展开（Figures 1–3），免得中间的号被报「从未被引用」
        for a0, b0 in re.findall(r"(\d+)\s*[–—-]\s*(\d+)", line[m.start():end]):
            a0, b0 = int(a0), int(b0)
            if 0 < b0 - a0 <= 12:
                for n in range(a0, b0 + 1):
                    yield kind, str(n)
        pos = max(end, m.end())

TEMPLATE = """
## 一句话结论

（一句话写出论文最终主张，不含「本文研究了」这类空话）

## 论证骨架

| 环节 | 内容 | 位置 |
|---|---|---|
| 问题 |  | §1 |
| 缺口 |  | §1 |
| 方法 |  | §2 |
| 主张 1 |  | § |
| 主张 2 |  | § |
| 主张 3 |  | § |
| 边界 |  | § |

## 主张—证据对照

| 主张 | 支撑证据（数字/图/表） | 出处 | 强度（强/中/弱） |
|---|---|---|---|
|  |  |  |  |

## 关键数字

| 量 | 数值 | 含义 | 出处 |
|---|---|---|---|
|  |  |  |  |

## 前提与局限

- 论文自己承认的：
- 读出来的（须标「推断」）：

## 可往下做的实验

| 补什么 | 回答什么问题 | 成本 |
|---|---|---|
|  |  |  |
"""


def kind_of(word: str) -> str:
    w = word.lower().rstrip(".")
    if word == "图" or w.startswith("fig"):
        return "fig"
    return "tab"


def caption(line: str):
    """识别题注行，返回 (kind, id) 或 None。"""
    s = line.strip()
    m = CAP_HEAD.match(s)
    if not m:
        # 独占一行的「Table 1」也算题注（题注文字换到下一行）
        bare = re.fullmatch(rf"\*{{0,2}}\s*{KEY}\s*{ID}\s*\*{{0,2}}", s, re.UNICODE)
        return (kind_of(bare.group(1)), bare.group(2)) if bare else None
    # 「编号 + 空格 + 大写词」这种写法只认短行，避免把正文首句当题注
    if m.group(3) == "" or (m.group(3).isspace() and len(s) > MAX_CAP_LEN):
        return None
    return kind_of(m.group(1)), m.group(2)


def split_suspect(ids: list, caps: set) -> tuple:
    """把「6.5」这类带小数、但整数部分有题注的引用划为疑似提取噪声。"""
    suspect, real = [], []
    for i in ids:
        if "." in i and i.split(".")[0] in caps:
            suspect.append(i)
        else:
            real.append(i)
    return sorted(real), sorted(suspect)


def split_supplementary(ids: list, text: str) -> tuple:
    """S1、S2 与「Supplementary Fig. 4」这类是补充材料编号，题注通常在单独的 SI 文件里，不算悬挂。"""
    sup = [i for i in ids if re.fullmatch(r"S[0-9]+", i)]
    for i in list(set(ids) - set(sup)):
        if re.search(rf"Supplementary\s+(?:Fig\.?|Figure|Table)\s*{re.escape(i)}\b", text, re.IGNORECASE):
            sup.append(i)
    return sorted(set(ids) - set(sup)), sorted(sup)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("--out", default="")
    ap.add_argument("--layout", default="",
                    help="同一篇的 full_layout.txt；两栏 PDF 的行内题注在版面文件里是行首")
    a = ap.parse_args()

    text = open(a.md, encoding="utf-8", errors="replace").read()
    lines = text.splitlines()

    # 版面文件补齐：两栏 PDF 的纯文本提取会把题注挤进正文行中间，-layout 版本则保留行首
    layout = a.layout
    if not layout:
        guess = os.path.join(os.path.dirname(a.md), "full_layout.txt")
        layout = guess if os.path.isfile(guess) else ""
    if layout:
        text += "\n" + open(layout, encoding="utf-8", errors="replace").read()
    blocks = os.path.join(os.path.dirname(a.md), "full_blocks.txt")
    if os.path.isfile(blocks):
        text += "\n" + open(blocks, encoding="utf-8", errors="replace").read()

    headings = [(len(l) - len(l.lstrip("#")), l.lstrip("# ").strip())
                for l in lines if l.startswith("#")]

    figs, tabs = [], []
    refs = {"fig": [], "tab": []}
    for line in lines:
        cap = caption(line)
        if cap:
            (figs if cap[0] == "fig" else tabs).append(cap[1])
            continue
        for kind, i in iter_refs(line):
            refs[kind].append(i)

    # 两栏 PDF 的纯文本提取会把题注挤到行中间；先按竖线式题注（Figure 2 | …）补一次，
    # 这种写法在正文里几乎不会出现，误报风险低。冒号式不做行内恢复，避免把引用当题注。
    inline_fig, inline_tab = [], []
    for target, kind, bucket, inline in (
            (set(refs["fig"]) - set(figs), "fig", figs, inline_fig),
            (set(refs["tab"]) - set(tabs), "tab", tabs, inline_tab)):
        for num in sorted(target):
            pat = re.compile(
                rf"(?:Figure|FIGURE|Fig\.?|图)\s*{re.escape(num)}\s*[|｜]" if kind == "fig"
                else rf"(?:Table|TABLE|Tab\.?|表)\s*{re.escape(num)}\s*[|｜]")
            if pat.search(text):
                bucket.append(num)
                inline.append(num)

    # 并排图的题注会被挤进同一行（Fig. 2: … Fig. 3: …）；同一条提取行里出现 ≥2 个
    # 题注样式时，把它们都算题注。单个冒号式仍不恢复，避免把「as shown in Fig. 3: …」当题注。
    glued = re.compile(rf"{KEY}\s*{ID}\s*[：:|｜]", re.UNICODE)
    for line in text.splitlines():
        found = glued.findall(line)
        if len(found) >= 2:
            for k, i in found:
                if re.fullmatch(r"S\d+", i, re.IGNORECASE):
                    continue
                if kind_of(k) == "fig":
                    if i not in figs:
                        figs.append(i)
                        inline_fig.append(i)
                else:
                    if i not in tabs:
                        tabs.append(i)
                        inline_tab.append(i)

    # 单个题注胶粘在正文行尾（…the ratio Figure 4: Ablation…）。冒号/句点后接大写词是
    # 题注的强信号：正文引用图几乎不用「Figure N:」，而是「Figure N shows / in Fig. N / (Fig. N)」。
    # 只认冒号/句点 + 空格 + 大写字母，避开「Figure 4: we plot…」这类正文冒号。
    # 句点式另要求 KEY 与编号间有空格：正文「in Table1. It can be seen…」里紧贴的 Table1.
    # 是引用不是题注，否则会凭空多出一条表 1。
    # 补充材料编号（S1、Table S2）不是本文主图/主表题注，跳过，交给 split_supplementary 归 S 系列。
    midcap_colon = re.compile(rf"{KEY}\s*{ID}\s*[：:]\s+(?=[A-ZΑ-Ω])", re.UNICODE)
    midcap_dot = re.compile(rf"{KEY}\s+{ID}\s*[.．]\s+(?=[A-ZΑ-Ω])", re.UNICODE)
    for line in text.splitlines():
        for k, i in midcap_colon.findall(line) + midcap_dot.findall(line):
            if re.fullmatch(r"S\d+", i, re.IGNORECASE):
                continue
            if kind_of(k) == "fig":
                if i not in figs:
                    figs.append(i)
                    inline_fig.append(i)
            else:
                if i not in tabs:
                    tabs.append(i)
                    inline_tab.append(i)

    figs = list(dict.fromkeys(figs))
    tabs = list(dict.fromkeys(tabs))
    fig_used = {i: refs["fig"].count(i) for i in set(refs["fig"])}
    tab_used = {i: refs["tab"].count(i) for i in set(refs["tab"])}

    miss_fig0, suspect_fig = split_suspect(list(set(refs["fig"]) - set(figs)), set(figs))
    miss_tab0, suspect_tab = split_suspect(list(set(refs["tab"]) - set(tabs)), set(tabs))
    miss_fig, sup_fig = split_supplementary(miss_fig0, text)
    miss_tab, sup_tab = split_supplementary(miss_tab0, text)
    never_fig = sorted(i for i in set(figs) if fig_used.get(i, 0) == 0)
    never_tab = sorted(i for i in set(tabs) if tab_used.get(i, 0) == 0)

    out = ["# 导读（自动清单）\n", "## 章节树\n"]
    for lvl, h in headings:
        if lvl <= 3:
            out.append(f"{'  ' * (lvl - 1)}- {h}")
    out.append(f"\n- 图 {len(figs)} 张：{', '.join('图 ' + f for f in figs) or '未识别到题注'}")
    out.append(f"- 表 {len(tabs)} 张：{', '.join('表 ' + t for t in tabs) or '未识别到题注'}")

    out.append("\n## 交叉引用检查\n")
    out.append(f"- 正文引用了但找不到图题：{miss_fig or '无'}")
    out.append(f"- 正文引用了但找不到表题：{miss_tab or '无'}")
    out.append(f"- 疑为提取噪声（如 Figure 6.5）：图 {suspect_fig or '无'}；表 {suspect_tab or '无'}")
    out.append(f"- 补充材料引用（S 系列，题注不在本文）：图 {sup_fig or '无'}；表 {sup_tab or '无'}")
    out.append(f"- 有图题但正文从未引用：{never_fig or '无'}")
    out.append(f"- 有表题但正文从未引用：{never_tab or '无'}")
    top = sorted(((v, k) for k, v in fig_used.items()), reverse=True)[:5]
    out.append(f"- 被引用最多的图：{', '.join(f'图 {k}（{v} 次）' for v, k in top) or '无'}")
    out.append(TEMPLATE)

    body = "\n".join(out)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(body)
        print(f"已生成: {a.out}")
    else:
        print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
