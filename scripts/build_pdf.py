"""把多篇中英对照 Markdown 编译成单个 PDF。

用法: python build_pdf.py <输出.pdf> <md1> [md2 ...]
- 自动处理 KaTeX 公式、表格、图片（figures/ 相对路径）
- 图片用绝对路径时自动改写为相对 figures/
- 需要本机有 Edge（msedge.exe）；KaTeX 走 CDN（联网）
"""
import html as html_lib
import os
import re
import subprocess
import sys

import markdown
import markdown.util

# 精简 Python 运行时下 importlib.metadata 可能触发 inspect.getmro 缺失；
# 跳过第三方扩展的 entry_points 探测，只用内置扩展（正常环境同样无害）。
markdown.util.get_installed_extensions = lambda: []

MATH_MARK = "\u0001"


def convert(text: str) -> str:
    maths = []

    def stash(m: "re.Match") -> str:
        maths.append(m.group(0))
        return f"{MATH_MARK}{len(maths) - 1}{MATH_MARK}"

    text = re.sub(r"\$\$[^$]+?\$\$", stash, text, flags=re.S)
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
    for i, m in enumerate(maths):
        body = body.replace(
            f"{MATH_MARK}{i}{MATH_MARK}",
            f'<div class="math-display">{html_lib.escape(m)}</div>',
        )
    return body


def get_title(text: str) -> str:
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return ""


def find_edge() -> str:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    # PATH 里找
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = os.path.join(d, "msedge.exe")
        if os.path.isfile(p):
            return p
    return ""


CSS = """
@page { size: A4; margin: 17mm 15mm; }
html, body { margin: 0; padding: 0; }
body { font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
       font-size: 10pt; line-height: 1.62; color: #181818; }
h1 { font-size: 16pt; line-height: 1.35; color: #123c66; border-bottom: 2px solid #2c6ea0;
     padding-bottom: 6px; margin: 0 0 0.6em; }
h2 { font-size: 12.5pt; color: #2c6ea0; margin: 1.1em 0 0.35em; border-left: 4px solid #2c6ea0;
     padding-left: 8px; }
h3 { font-size: 11pt; color: #333; margin: 0.9em 0 0.3em; }
h4 { font-size: 10pt; color: #444; margin: 0.7em 0 0.25em; }
p { margin: 0.45em 0; text-align: justify; }
blockquote { border-left: 3px solid #7fa8cc; background: #f4f8fc; margin: 0.4em 0;
     padding: 0.35em 0.8em; color: #2a4a6a; }
code { font-family: Consolas, "Courier New", monospace; font-size: 8.6pt;
       background: #f2f2f2; padding: 0 3px; border-radius: 3px; }
pre { background: #f6f6f6; border: 1px solid #ddd; border-radius: 4px; padding: 8px 10px;
      font-size: 8.4pt; overflow-x: auto; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; font-size: 8.4pt; margin: 0.55em 0; }
th, td { border: 1px solid #c5c5c5; padding: 3.5px 6px; text-align: left; vertical-align: top; }
th { background: #eaf1f8; font-weight: 600; }
img { max-width: 100%; height: auto; display: block; margin: 0.6em auto; }
.math-display { margin: 0.6em 0; text-align: center; overflow-x: auto; }
.cover { text-align: center; padding-top: 100px; page-break-after: always; }
.cover h1 { border: none; font-size: 24pt; color: #123c66; }
.cover .meta { font-size: 10.5pt; color: #667; margin-top: 40px; line-height: 2; }
.toc { page-break-after: always; }
.toc ol { font-size: 10.5pt; line-height: 2.1; padding-left: 1.4em; }
.toc a { color: #123c66; text-decoration: none; }
.paper { page-break-before: always; }
"""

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


def main() -> int:
    if len(sys.argv) < 3:
        print("用法: build_pdf.py <输出.pdf> <md1> [md2 ...]", file=sys.stderr)
        return 2
    out_pdf = os.path.abspath(sys.argv[1])
    md_files = [os.path.abspath(p) for p in sys.argv[2:]]
    for p in md_files:
        if not os.path.isfile(p):
            print(f"文件不存在: {p}", file=sys.stderr)
            return 1

    edge = find_edge()
    if not edge:
        print("未找到 msedge.exe，无法打印 PDF", file=sys.stderr)
        return 1

    papers = []
    for p in md_files:
        raw = open(p, encoding="utf-8").read()
        papers.append((get_title(raw), convert(raw)))

    toc = "".join(
        f'<li><a href="#p{i+1}">{i+1}. {t}</a></li>' for i, (t, _) in enumerate(papers)
    )
    sections = "".join(
        f'<section class="paper" id="p{i+1}">{b}</section>' for i, (_, b) in enumerate(papers)
    )
    stem = os.path.splitext(os.path.basename(out_pdf))[0]

    html = (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<title>{html_lib.escape(stem)}</title>\n"
        "<link rel=\"stylesheet\" href=\"https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css\">\n"
        "<script defer src=\"https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js\"></script>\n"
        "<script defer src=\"https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js\"></script>\n"
        f"<style>{CSS}</style>\n</head>\n<body>\n"
        f'<div class="cover"><h1>{html_lib.escape(stem)}</h1>'
        f'<div class="meta">中英逐段对照 · 共 {len(papers)} 篇<br>公式 KaTeX · 图表保留</div></div>\n'
        f'<div class="toc"><h1>目录</h1><ol>{toc}</ol></div>\n'
        f"{sections}\n{SCRIPT}\n</body>\n</html>"
    )

    # HTML 写在与第一篇 md 同目录，使 figures/ 相对路径可解析
    html_path = os.path.join(os.path.dirname(md_files[0]), f".{stem}.build.html")
    open(html_path, "w", encoding="utf-8").write(html)

    url = "file:///" + html_path.replace("\\", "/").replace(" ", "%20")
    subprocess.run(
        [
            edge, "--headless", "--disable-gpu", "--no-pdf-header-footer",
            "--virtual-time-budget=30000", f"--print-to-pdf={out_pdf}", url,
        ],
        check=True,
    )
    if os.path.isfile(out_pdf):
        print(f"已生成 PDF: {out_pdf}  ({os.path.getsize(out_pdf)//1024} KB)")
    else:
        print("PDF 未生成", file=sys.stderr)
        return 1
    try:
        os.remove(html_path)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
