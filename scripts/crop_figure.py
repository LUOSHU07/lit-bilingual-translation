"""从页面 PNG 裁剪单张图件。

用法: python crop_figure.py <页面png> <x0> <y0> <x1> <y1> <输出png>
坐标用像素、左上原点。坐标越界或非正矩形时返回非零。
"""
import os
import sys

from PIL import Image


def main() -> int:
    if len(sys.argv) != 7:
        print("用法: crop_figure.py <页面png> <x0> <y0> <x1> <y1> <输出png>", file=sys.stderr)
        return 2
    page, out = sys.argv[1], sys.argv[6]
    try:
        x0, y0, x1, y1 = (int(v) for v in sys.argv[2:6])
    except ValueError:
        print("坐标必须是整数", file=sys.stderr)
        return 2
    if not os.path.isfile(page):
        print(f"页面图不存在: {page}", file=sys.stderr)
        return 1

    img = Image.open(page)
    w, h = img.size
    if x0 < 0 or y0 < 0 or x1 > w or y1 > h or x1 <= x0 or y1 <= y0:
        print(f"坐标越界: 页面 {w}x{h}, 裁剪 ({x0},{y0})-({x1},{y1})", file=sys.stderr)
        return 1

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    img.crop((x0, y0, x1, y1)).save(out)
    print(f"已裁剪: {out}  ({x1 - x0}x{y1 - y0}px)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
