"""交付闸门：核对中英对照稿的数字有没有漏译、表格数字是否可回溯、导读数字是否可溯源。

用法:
    python check_numbers.py <对照md> [--src <原文txt>] [--daodu <导读md>] [--strict]

退出码：
    0  数字无漏译（可交付）
    1  存在英文有、中文无的数字（必须修）
    2  用法或文件错误

判据：
- 逐段取「英文段 → 紧跟的中文引用块」配对，比较数字令牌多重集（去千分位）。
- 英文有、中文缺 = 漏译，算错。
- 中文有、英文无 = 多为英文数词写成阿拉伯数字（one→1），只提示。
- 含 $ 的段落（公式）跳过，单独计数。
"""
import argparse
import os
import re
import sys
from collections import Counter

# 前面是字母时不算数字：「Fig.1」应读作 1，不是 0.1
NUM = re.compile(r"(?<![A-Za-z])\d*\.?\d+%?")
# 术语型编号：字母 + 连字符 + 数字（top-1、N-1、GPT-4、COVID-19）。
# 这类数字随译法而变（「top-1」可译成「最优一项」），两侧一律不计，避免假漏译。
IDENT_NUM = re.compile(r"[A-Za-z]\s*[-\u2010\u2011\u2013\u2014\u2212]\s*(?=\d*\.?\d+)")
SKIP_PREFIX = ("#", "|", "!", "---", "**图", "**表", "![", ">[")
# 元数据行（**链接**：、**DOI**：、**出处**：…）不进数字比对，URL/DOI 里的数字不算正文数字
META_LINE = re.compile(r"^\*\*[^*]+\*\*[：:]")


RANGE_RE = re.compile(r"(\d+)(%?)\s*[\u2013\u2014-]\s*(\d+)(%?)")


def strip_thousands(s: str) -> str:
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)


def normalize_ranges(s: str) -> str:
    """把「25–30%」统一成「25%–30%」；无 % 的区间（0–4）原样保留，不臆造百分号。"""
    def _repl(m):
        if m.group(2) or m.group(4):
            return f"{m.group(1)}%–{m.group(3)}%"
        return f"{m.group(1)}–{m.group(3)}"
    return RANGE_RE.sub(_repl, s)


def norm_num(tok: str) -> str:
    """把一个数字令牌规范成可比形式：去千分位、去前导 +、补前导 0（.026 → 0.026）。"""
    t = tok.replace(",", "").lstrip("+")
    if t.startswith("."):
        t = "0" + t
    if "." in t and t.split(".")[0] == "":
        t = "0" + t
    return t


# 图/表/算法编号（Figure 1 / Fig. 1 / 图 1 / Table 2 / 表 2 / Algorithm 1 / Eq. 4）
# 是标签不是数据，两侧都不比对，避免「图 1（Fig. 1）」双语写法重复计数。
# 必须带复数与连词列表：英文常写「Tables 11 and 12」「Figures 1, 2, and 3」，
# 若只认单数或只认一个编号，英文侧「Tables 11 and 12」里的 12 会被当数据数字、
# 中文侧「表 12」被当标签，两边不对称造成假漏译。整段匹配后按跨度整体排除。
# 编号令牌：数字 / 罗马数字 / 单个大写字母（A、S1、A.1 这类附录编号）。
# [A-Z] 必须带 (?![A-Za-z])，否则「Tables 11 and 12, Figures 1…」里的 F 会被
# 当成裸字母编号吞掉，导致后面的 1、2、3 落出匹配范围、被当数据数字。
_NUM = r"(?:[0-9]+|[IVX]{1,4}|[A-Z](?![A-Za-z])(?:\.[0-9]+|[0-9]+)?)"
REF_NUM = re.compile(
    r"(?:Figures?|FIGURES?|Figs?\.?|FIGS?\.?|图|Tables?|TABLES?|Tabs?\.?|表|Algorithms?|算法|Eqs?\.?|Equations?)"
    r"\s*" + _NUM +
    r"(?:(?:\s*(?:[,、&–—-]|and)\s*)+" + _NUM + r")*",
    re.UNICODE)


def find_numbers(s: str) -> list:
    """取数字令牌，跳过术语型编号（top-1 / N-1 / GPT-4）与图/表/算法编号。"""
    spans = {m.end() for m in IDENT_NUM.finditer(s)}
    ref_blocks = [(m.start(), m.end()) for m in REF_NUM.finditer(s)]
    return [m.group(0) for m in NUM.finditer(s)
            if m.start() not in spans
            and not any(b0 <= m.start() < b1 for b0, b1 in ref_blocks)]


def numbers(s: str) -> Counter:
    return Counter(norm_num(t) for t in find_numbers(normalize_ranges(strip_thousands(s))))


def load_pairs(md: str) -> list:
    pairs, cur = [], None
    for ln in md.splitlines():
        s = ln.strip()
        if s.startswith("# "):
            # 一级标题（论文题名）断开上一段：前置「读懂本文」一页导读里的列表行
            # 若不在这里清掉，会误配到标题后的第一个 > 引用块，制造假漏译。
            cur = None
            continue
        if not s or s.startswith(SKIP_PREFIX) or META_LINE.match(s):
            continue
        if s.startswith(">"):
            if cur:
                pairs.append((cur, s.lstrip("> ").strip()))
                cur = None
        else:
            cur = s
    return pairs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("--src", default="")
    ap.add_argument("--daodu", default="")
    ap.add_argument("--strict", action="store_true", help="中文多出数字也算失败")
    a = ap.parse_args()

    if not os.path.isfile(a.md):
        print(f"文件不存在: {a.md}", file=sys.stderr)
        return 2
    md = open(a.md, encoding="utf-8").read()
    pairs = load_pairs(md)
    if not pairs:
        print("未找到「英文段 + > 中文块」配对，跳过数字核对（请确认格式）", file=sys.stderr)
        return 2

    lost, added, skipped = [], [], 0
    tokens = 0
    for en, zh in pairs:
        if "$" in en or "$" in zh:
            skipped += 1
            continue
        A, B = numbers(en), numbers(zh)
        tokens += sum(A.values())
        if A - B:
            lost.append((en[:50], dict(A - B)))
        if B - A:
            added.append((zh[:50], dict(B - A)))

    print(f"配对段落 {len(pairs)}（公式段跳过 {skipped}）；英文侧数字令牌 {tokens}")
    print(f"漏译（英文有、中文缺）：{len(lost)}")
    for x in lost[:10]:
        print(f"   - {x[0]} … 缺 {x[1]}")
    print(f"中文多出数字：{len(added)} 段（多为数词写成阿拉伯数字）")
    for x in added[:5]:
        print(f"   - {x[1]} @ {x[0]}")

    if a.src and os.path.isfile(a.src):
        src = open(a.src, encoding="utf-8").read()
        tab = Counter()
        for line in md.splitlines():
            if line.startswith("|") and re.search(r"\|\s*-?[\d.]+\s*\|", line):
                tab.update(find_numbers(strip_thousands(line)))
        head = src.find("Full Results")
        body = src[head:] if head > 0 else src
        src_nums = Counter(find_numbers(strip_thousands(body)))
        only = tab - src_nums
        print(f"表格数字 {sum(tab.values())} 个；原文中找不到的：{dict(only) if only else '无'}")

    if a.daodu and os.path.isfile(a.daodu):
        dd = open(a.daodu, encoding="utf-8").read()
        md_nums = {norm_num(x) for x in find_numbers(normalize_ranges(strip_thousands(md)))}
        dd_nums = sorted({norm_num(x) for x in find_numbers(normalize_ranges(strip_thousands(dd)))})
        only = [n for n in dd_nums if n not in md_nums]
        print(f"导读数字 {len(dd_nums)} 个；仅见图内标注 {len(only)} 个：{only}")

    if lost or (a.strict and added):
        print("结论：不可交付，先修上面的漏译。", file=sys.stderr)
        return 1
    print("结论：数字无漏译，可交付。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
