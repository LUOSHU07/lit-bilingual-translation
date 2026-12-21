"""把中英对照 Markdown 编译成 PDF，按论文主题自动选择排版模板。

用法:
    python build_pdf.py <输出.pdf> <md1> [md2 ...] [--theme auto|clinical|ml|general]
    python build_pdf.py --list-themes

- 模板存放在 <skill>/assets/templates/*.css；主题由正文关键词判定，可用 --theme 覆盖
- 自动处理 KaTeX 公式、表格、图片（figures/ 相对路径）
- 图片用绝对路径时自动改写为相对 figures/
- 需要本机有 Edge（msedge.exe）；KaTeX 走 CDN（联网）
"""
import html as html_lib
import os
import re
import subprocess
import sys
from pathlib import Path

import markdown
import markdown.util

# 精简 Python 运行时下 importlib.metadata 可能触发 inspect.getmro 缺失；
# 跳过第三方扩展的 entry_points 探测，只用内置扩展（正常环境同样无害）。
markdown.util.get_installed_extensions = lambda: []

MATH_MARK = "\u0001"
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(SKILL_DIR, "assets", "templates")
THEMES = ("clinical", "ml", "general")
DEFAULT_THEME = "general"

# 判定用关键词：命中数最多且明显领先者胜；否则退回通用模板。
# 生物、人文等学科暂归通用模板，若需要可另加 assets/templates/<name>.css 并在 THEMES 注册。
KEYWORDS = {
    "clinical": [
        "患者", "病例", "临床", "诊断", "治疗", "队列", "血清", "免疫", "川崎", "患儿",
        "随访", "敏感性", "特异度", "列线图", "心电图", "动脉瘤", "炎症", "生物标志物",
        "入院", "回顾性", "前瞻性", "手术", "用药", "血压", "检验",
        "patient", "clinical", "diagnos", "cohort", "serum", "immun", "biomarker",
        "hospital", "therapy", "lesion", "pediatric", "nomogram",
    ],
    "ml": [
        "神经网络", "大模型", "语言模型", "预训练", "微调", "注意力", "编码器",
        "解码器", "优化器", "梯度", "数据集", "基准", "智能体", "泛化", "上下文窗口",
        "neural", "transformer", "pretrain", "fine-tun", "token", "decoder",
        "encoder", "embedding", "mixture-of-experts", "rollout", "混合专家",
    ],
    "general": [
        "语域", "社会语言", "敬语", "称呼", "方言", "母语者", "评分者", "被试",
        "参与者", "访谈", "问卷", "量表", "质性", "预注册", "伦理", "知情同意",
        "语言学", "课堂", "学生", "教师", "政策", "叙事", "文本分析",
        "register", "sociolinguist", "honorific", "participant", "rater", "intervi",
        "questionnaire", "qualitative", "preregistr", "ethic", "consent",
        "linguistic", "classroom", "narrative", "ethnograph",
    ],
}


# 模型判定优先：翻译时模型按文章类别（学科/期刊/内容）把主题写进 md 顶部注释，
# build_pdf 优先读它；关键词打分只在没有标注时兜底（医学论文常因通用词被误判 general）。
THEME_MARK = re.compile(r"<!--\s*theme\s*[:：]\s*(clinical|ml|general)\s*-->", re.I)


def theme_from_mark(text: str) -> str:
    """取 md 顶部模型写入的主题标注；没有则返回空字符串。"""
    m = THEME_MARK.search(text)
    return m.group(1).lower() if m else ""


def detect_theme(text: str) -> tuple:
    """返回 (主题, 各主题得分)。得分不足或差距不明显时退回通用模板。"""
    low = text.lower()
    scores = {t: sum(low.count(k.lower()) for k in KEYWORDS.get(t, [])) for t in THEMES}
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, top = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0
    # 短稿也能判：绝对门槛 5，且须领先第二名 2 倍（只压过一点点就退回通用）
    if top < 3 or top < 2 * max(second, 1):
        return DEFAULT_THEME, scores
    return best, scores


def load_css(theme: str) -> str:
    path = os.path.join(TEMPLATE_DIR, f"{theme}.css")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"模板不存在: {path}（可选: {', '.join(THEMES)}）")
    return open(path, encoding="utf-8").read()


def convert(text: str) -> str:
    """Markdown -> HTML。公式（$$…$$ 与行内 $…$）先整体藏起来，避免下划线被当作斜体。"""
    maths = []

    def stash(tag: str, cls: str):
        def _repl(m: "re.Match") -> str:
            maths.append((tag, cls, m.group(0)))
            return f"{MATH_MARK}{len(maths) - 1}{MATH_MARK}"
        return _repl

    # 块级公式先藏（可跨行）
    text = re.sub(r"\$\$[^$]+?\$\$", stash("div", "math-display"), text, flags=re.S)
    # 行内公式 $…$：不跨行，避免把两处货币符号/孤立 $ 配成一对
    text = re.sub(r"(?<!\$)\$(?!\$)([^$\n]+?)(?<!\$)\$(?!\$)",
                  stash("span", "math-inline"), text)
    # 图片绝对路径 -> 相对 figures/
    text = re.sub(r"[A-Za-z]:/[^)]*/figures/", "figures/", text)

    body = markdown.markdown(
        text,
        extensions=[
            "markdown.extensions.tables",
            "markdown.extensions.fenced_code",
            "markdown.extensions.sane_lists",
            "markdown.extensions.attr_list",
        ],
    )
    for i, (tag, cls, code) in enumerate(maths):
        body = body.replace(
            f"{MATH_MARK}{i}{MATH_MARK}",
            f'<{tag} class="{cls}">{html_lib.escape(code)}</{tag}>',
        )
    return body


FIG_RE = re.compile(r"(<p><img[^>]*></p>\s*<p><strong>(?:图|Figure|FIGURE|Table|TABLE).*?</p>)", re.S)


def wrap_figures(body: str) -> str:
    """把「图 + 图题」包进同一块，避免图与图题被分页拆开。"""
    return FIG_RE.sub(r'<div class="figwrap">\1</div>', body)


def get_title(text: str) -> str:
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return ""


def find_edge() -> str:
    """探测 Edge / Chrome 可执行文件（Windows / macOS / Linux）。

    优先环境变量 EDGE_PATH / CHROME_PATH / BROWSER，其次常见安装路径与 PATH。
    """
    for var in ("EDGE_PATH", "CHROME_PATH", "BROWSER"):
        p = os.environ.get(var)
        if p and os.path.isfile(p):
            return p
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    names = (
        ["msedge.exe", "chrome.exe"]
        if os.name == "nt"
        else ["microsoft-edge", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
    )
    for d in os.environ.get("PATH", "").split(os.pathsep):
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return ""


SCRIPT = """
<script>
document.addEventListener('DOMContentLoaded', function () {
  if (typeof renderMathInElement !== 'undefined') {
    renderMathInElement(document.body, {
      delimiters: [{left:'$$',right:'$$',display:true},{left:'$',right:'$',display:false}],
      throwOnError: false
    });
  }
});
</script>
"""


def parse_args(argv: list) -> tuple:
    theme, cover_note, positional, i = "auto", "", [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--list-themes":
            print("可用模板:", ", ".join(THEMES))
            print(f"默认: auto（判定失败退回 {DEFAULT_THEME}）")
            sys.exit(0)
        if a.startswith("--theme="):
            theme = a.split("=", 1)[1]
        elif a == "--theme":
            i += 1
            if i >= len(argv):
                print("--theme 缺少取值", file=sys.stderr)
                sys.exit(2)
            theme = argv[i]
        elif a.startswith("--cover-note="):
            cover_note = a.split("=", 1)[1]
        elif a == "--cover-note":
            i += 1
            if i >= len(argv):
                print("--cover-note 缺少取值", file=sys.stderr)
                sys.exit(2)
            cover_note = argv[i]
        else:
            positional.append(a)
        i += 1
    if theme != "auto" and theme not in THEMES:
        print(f"未知模板: {theme}（可选: auto, {', '.join(THEMES)}）", file=sys.stderr)
        sys.exit(2)
    return theme, cover_note, positional


def check_scale(pdf_path: str) -> str:
    """事后量正文中位字号，检测整份 PDF 被 Edge 整体缩小的缺陷。

    返回空字符串表示正常；非空字符串是给 stderr 的告警/失败原因。
    不静默吞异常：pymupdf 不可用或检查失败都要显式说明，不能假装检查过。
    """
    try:
        import pymupdf
    except Exception as e:  # 旧解释器下 pymupdf 可能抛 AttributeError 而非 ImportError
        return f"字号自检未执行：pymupdf 不可用（解释器 {sys.executable}，{e}）"
    try:
        doc = pymupdf.open(pdf_path)
        sizes = []
        for pno in range(min(6, doc.page_count)):
            for block in doc[pno].get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line["spans"]:
                        if span["text"].strip():
                            sizes.append(round(span["size"], 1))
        doc.close()
    except Exception as e:
        return f"字号自检失败：{e}"
    if not sizes:
        return "字号自检：未取到字号"
    sizes.sort()
    median = sizes[len(sizes) // 2]
    if median < 9.0:
        return (f"警告：正文中位字号 {median}pt（低于 9pt），整份 PDF 被缩放——"
                f"多半有超宽元素（未渲染公式、长串、宽表）把页面撑开，请查该页")
    return ""


def main() -> int:
    theme_arg, cover_note, positional = parse_args(sys.argv[1:])
    if len(positional) < 2:
        print("用法: build_pdf.py <输出.pdf> <md1> [md2 ...] [--theme auto|clinical|ml|general]",
              file=sys.stderr)
        return 2
    out_pdf = os.path.abspath(positional[0])
    md_files = [os.path.abspath(p) for p in positional[1:]]
    for p in md_files:
        if not os.path.isfile(p):
            print(f"文件不存在: {p}", file=sys.stderr)
            return 1

    edge = find_edge()
    if not edge:
        print("未找到 Edge/Chrome，无法打印 PDF（可设 EDGE_PATH 或 CHROME_PATH 指向浏览器）", file=sys.stderr)
        return 1

    raw_texts = [open(p, encoding="utf-8").read() for p in md_files]
    if theme_arg == "auto":
        marked = theme_from_mark("\n".join(raw_texts))
        if marked:
            theme = marked
            print(f"主题模板: {theme}（模型判定，来自 md 标注 <!-- theme: {marked} -->）")
        else:
            theme, scores = detect_theme("\n".join(raw_texts))
            detail = ", ".join(f"{k}={v}" for k, v in scores.items())
            print(f"主题模板: {theme}（关键词兜底判定；{detail}；建议在 md 顶部加 <!-- theme: … -->）")
    else:
        theme = theme_arg
        print(f"主题模板: {theme}（手动指定）")
    css = load_css(theme)

    papers = [(get_title(raw), wrap_figures(convert(raw))) for raw in raw_texts]

    toc = "".join(
        f'<li><a href="#p{i+1}">{i+1}. {t}</a></li>' for i, (t, _) in enumerate(papers)
    )
    sections = "".join(
        f'<section class="paper" id="p{i+1}">{b}</section>' for i, (_, b) in enumerate(papers)
    )
    stem = os.path.splitext(os.path.basename(out_pdf))[0]

    if len(papers) == 1:
        cover_title = papers[0][0] or stem
        note = cover_note or "中英逐段对照 · 图表保留"
        cover_meta = f"{html_lib.escape(stem)}<br>{html_lib.escape(note)} · 模板 {theme}"
    else:
        cover_title = stem
        note = cover_note or "中英逐段对照 · 图表保留"
        cover_meta = f"{html_lib.escape(note)} · 共 {len(papers)} 篇<br>模板 {theme}"

    html = (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<title>{html_lib.escape(stem)}</title>\n"
        "<link rel=\"stylesheet\" href=\"https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css\">\n"
        "<script defer src=\"https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js\"></script>\n"
        "<script defer src=\"https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js\"></script>\n"
        f"<style>{css}</style>\n</head>\n<body>\n"
        f'<div class="cover"><h1>{html_lib.escape(cover_title)}</h1>'
        f'<div class="meta">{cover_meta}</div></div>\n'
        f'<div class="toc"><h1>目录</h1><ol>{toc}</ol></div>\n'
        f"{sections}\n{SCRIPT}\n</body>\n</html>"
    )

    # HTML 写在与第一篇 md 同目录，使 figures/ 相对路径可解析
    html_path = os.path.join(os.path.dirname(md_files[0]), f".{stem}.build.html")
    open(html_path, "w", encoding="utf-8").write(html)

    url = Path(html_path).resolve().as_uri()
    subprocess.run(
        [
            edge, "--headless", "--disable-gpu", "--no-pdf-header-footer",
            "--virtual-time-budget=30000", f"--print-to-pdf={out_pdf}", url,
        ],
        check=True,
    )
    try:
        os.remove(html_path)
    except OSError:
        pass
    if os.path.isfile(out_pdf):
        print(f"已生成 PDF: {out_pdf}  ({os.path.getsize(out_pdf)//1024} KB)")
        msg = check_scale(out_pdf)
        if msg:
            print(msg, file=sys.stderr)
        return 0
    print("PDF 未生成", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
