"""从 PDF 提取正文文本（两种顺序）和每页 PNG。

用法: python extract_pdf.py <pdf路径> <输出目录> [--no-pages]

产出:
  full.txt        按阅读顺序（pdftotext 默认）：正文翻译用这一份
  full_layout.txt 保留版面（pdftotext -layout）：表格、公式行用这一份
  p-01.png …      每页 200 dpi 页面图，供裁图与读图（--no-pages 时跳过）

会给出两类提示：
  双栏混行  —— full_layout.txt 里大量短行不以句末标点结尾
  无文本层  —— 平均每页可提取字符过少，疑似扫描版，需先 OCR
失败时返回非零退出码。
"""
import os
import re
import subprocess
import sys


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    no_pages = "--no-pages" in sys.argv[1:]
    if len(args) != 2:
        print("用法: extract_pdf.py <pdf路径> <输出目录> [--no-pages]", file=sys.stderr)
        return 2
    pdf, outdir = args
    if not os.path.isfile(pdf):
        print(f"PDF 不存在: {pdf}", file=sys.stderr)
        return 1
    os.makedirs(outdir, exist_ok=True)

    plain = os.path.join(outdir, "full.txt")
    layout = os.path.join(outdir, "full_layout.txt")
    try:
        subprocess.run(["pdftotext", pdf, plain], check=True, capture_output=True)
        subprocess.run(["pdftotext", "-layout", pdf, layout], check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        msg = (e.stderr or b"").decode("utf-8", "replace").strip()
        print(f"提取失败：PDF 可能损坏或下载不完整（{os.path.getsize(pdf)} 字节）。\n{msg}",
              file=sys.stderr)
        print("建议重新下载该 PDF 后重试；若仍失败，检查是否为加密或扫描版。", file=sys.stderr)
        return 2

    text = open(plain, encoding="utf-8", errors="replace").read()
    # 按块顺序再存一份：两栏 PDF 里 pdftotext 会把右栏题注接到左栏行尾，PyMuPDF 的块顺序不会
    try:
        import pymupdf
        doc = pymupdf.open(pdf)
        blocks = []
        for page in doc:
            for b in page.get_text("blocks"):
                t = (b[4] or "").strip()
                if t:
                    blocks.append(t)
        if blocks:
            with open(os.path.join(outdir, "full_blocks.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(blocks) + "\n")
    except Exception:
        pass

    pages = text.count("\f") + (1 if text and not text.endswith("\f") else 0)
    chars = len(text.replace("\f", "").strip())
    per_page = chars / max(pages, 1)
    if per_page < 100:
        print(f"警告: 平均每页仅 {per_page:.0f} 字符，疑似扫描版无文本层，需先 OCR",
              file=sys.stderr)

    lines = [l.rstrip() for l in open(layout, encoding="utf-8", errors="replace")]
    body = [l for l in lines if l.strip()]
    # 双栏混行的特征：一行里有两段以上被大段空白隔开的文字（左右栏被拼到同一行）
    def two_cols(line: str) -> bool:
        segs = [s.strip() for s in re.split(r" {10,}", line) if len(s.strip()) >= 20]
        return len(segs) >= 2

    merged = [l for l in body if two_cols(l)]
    if body and len(merged) / len(body) > 0.08:
        print(f"提示: full_layout.txt 有 {len(merged)/len(body):.0%} 的行含多段并排文字"
              "（双栏、表格或图注并排都可能）。正文一律用 full.txt，-layout 只看表格。",
              file=sys.stderr)

    if not no_pages:
        subprocess.run(
            ["pdftoppm", "-png", "-r", "200", pdf, os.path.join(outdir, "p")],
            check=True,
        )
        n = len([f for f in os.listdir(outdir) if f.endswith(".png")])
        print(f"页面图: {n} 张 200 dpi ({outdir})")

    print(f"正文: {plain}（{pages} 页，{chars} 字符）")
    print(f"版面: {layout}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
