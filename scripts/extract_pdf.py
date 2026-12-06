"""从 PDF 提取正文文本和每页 PNG。

用法: python extract_pdf.py <pdf路径> <输出目录>
产出: <输出目录>/full.txt + <输出目录>/p-01.png ... (每页一张)
失败时返回非零退出码。
"""
import os
import subprocess
import sys


def main() -> int:
    if len(sys.argv) != 3:
        print("用法: extract_pdf.py <pdf路径> <输出目录>", file=sys.stderr)
        return 2
    pdf, outdir = sys.argv[1], sys.argv[2]
    if not os.path.isfile(pdf):
        print(f"PDF 不存在: {pdf}", file=sys.stderr)
        return 1
    os.makedirs(outdir, exist_ok=True)

    txt = os.path.join(outdir, "full.txt")
    subprocess.run(["pdftotext", "-layout", pdf, txt], check=True)

    subprocess.run(
        ["pdftoppm", "-png", "-r", "150", pdf, os.path.join(outdir, "p")],
        check=True,
    )
    pages = sorted(f for f in os.listdir(outdir) if f.endswith(".png"))
    print(f"文本: {txt}")
    print(f"页面图: {len(pages)} 张 ({outdir})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
