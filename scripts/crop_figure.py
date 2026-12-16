"""从 PDF 里按题注定位并裁出图（或表）的位图。

用法: python crop_figure.py <pdf> <输出目录> [--prefix NAME] [--max 3] [--dpi 200]

题注只认同「行首」的 Figure N / Fig. N / 图 N（正文里的「Figure 3 shows」不算）；
裁切优先用嵌入位图的精确 bbox，矢量图则取题注上方或下方那段没有正文的空白带，
横向按题注所在栏的宽度取。

裁完必须自己看一眼：跨栏大图、一页多图、图与表混排可能裁得不准。
"""
import argparse
import os
import re
import sys

try:
    import pymupdf
except ImportError:  # 兼容旧包名
    import fitz as pymupdf

# 编号后必须是冒号/句点、行尾，或「空格 + 大写/希腊字母/数字」开头的题注正文；
# 「Figure 1A shows…」「Figure 3a shows…」这类紧接字母的正文引用不算题注。
# 另认「Fig. 9 a. Estimated…」这种编号后带子图字母（字母 + 空格 + 句点 + 大写）的题注：
# 必须「空格 + 单个小写字母 + 句点 + 空格 + 大写开头」，正文里的「Fig. 3a shows」不满足。
CAP = re.compile(
    r"^(?:Figure|FIGURE|FIG|Fig|FIG\.|Fig\.|图)\s*([0-9]+|[A-Z](?![A-Za-z])(?:\.[0-9]+|[0-9]+)?)"
    r"(?=[：:.|｜]|\s*[|｜]|\s+[A-ZΑ-Ω0-9(（]|\s*$"
    r"|\s+[a-z](?![A-Za-z])\s*[.．]\s+[A-ZΑ-Ω0-9(（])", re.UNICODE)


def group_rects(rects, hgap: float = 45) -> list:
    """把同一行上并排的多个位图（多面板图）合并成一个外框。"""
    groups = []
    for r in sorted(rects, key=lambda r: (round(r.y0 / 12), r.x0)):
        for i, g in enumerate(groups):
            overlap = min(g.y1, r.y1) - max(g.y0, r.y0)
            close_x = not (r.x0 > g.x1 + hgap or g.x0 > r.x1 + hgap)
            if overlap > 0.5 * min(g.height, r.height) and close_x:
                # 注意：pymupdf 的 Rect |= 返回新对象，必须写回列表
                groups[i] = g | r
                break
        else:
            groups.append(pymupdf.Rect(r))
    return groups


def caption_lines(page) -> list:
    """返回 [(图号, Rect), …]，只收行首即题注的行。"""
    out = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            text = "".join(s["text"] for s in line["spans"]).strip()
            m = CAP.match(text)
            if m and len(text) < 260:
                # 裸「Figure S1」「Figure A1」这种编号含字母、且数字后直接到行尾的，
                # 多半是正文「Figure S1 in ...」换行，不是题注（真题注「FIG. S1.」带句点）。
                if not m.group(1).isdigit() and text[m.end():].strip() == "":
                    continue
                out.append((m.group(1), pymupdf.Rect(line["bbox"])))
    return out


def is_body(block_rect, page_w: float, text: str) -> bool:
    return (block_rect.width > 0.42 * page_w) and len(text.strip()) > 25


def drawings_bbox(page, cap_rect, prev_y: float):
    """矢量图：只取「上一题注与本图题注之间」的矢量路径并集。

    垂直以 prev_y 为下界，避免把同页上一张图的路径并进来。
    不做横向约束：跨栏大图、一页多栏并排仍靠上/下题注分段，横向误伤整宽图比漏掉另一栏更糟。
    """
    rects = []
    for d in page.get_drawings():
        r = d["rect"]
        if r.height < 3 or r.width < 3:          # 分隔线、下划线
            continue
        if r.y1 > cap_rect.y0 - 1:               # 只取题注上方
            continue
        if r.y0 < prev_y:                        # 上一张图的路径不算
            continue
        if r.width > 0.9 * page.rect.width and r.height < 15:
            continue
        rects.append(r)
    if len(rects) < 3:
        return None
    # 并排两图共享同一 y 段（左右题注几乎同高）：优先只取与本题注 X 重叠的路径，各归其位；
    # 若 X 重叠路径太少（跨栏整宽图，题注只占一段），回退到全部路径并集，保持原行为。
    xover = [r for r in rects if r.x1 > cap_rect.x0 - 3 and r.x0 < cap_rect.x1 + 3]
    src = xover if len(xover) >= 3 else rects
    u = src[0]
    for r in src[1:]:
        u |= r
    if u.height < 40 or u.height > 0.80 * page.rect.height:
        return None
    # 图表刻度/图例是短文字，常落在矢量路径并集之外，按路径并集裁会把刻度切掉。
    # 只对「明显偏窄」的并集补文字（否则易把相邻栏正文框进来）：横向限定在图自身
    # 周围一小圈（±48pt），竖向贴图（上 -8 / 下 +12）；用固定基准 u0 判断，防链式吞并。
    if u.width < 0.25 * page.rect.width:
        u0 = pymupdf.Rect(u)
        for b in page.get_text("blocks"):
            r = pymupdf.Rect(b[:4])
            t = b[4].strip()
            if len(t) < 1 or len(t) >= 50:
                continue
            if r.y1 < u0.y0 - 8 or r.y0 > u0.y1 + 12:
                continue
            if r.x1 < u0.x0 - 48 or r.x0 > u0.x1 + 48:
                continue
            u |= r
    r = pymupdf.Rect(u.x0 - 6, u.y0 - 6, u.x1 + 6, u.y1 + 6)
    # 夹到页面内：个别 PDF 的绘图对象越界（如超宽图 x1 到 818 > 页宽 595），
    # 不夹会报出比页还宽的裁切框，渲染时被 get_pixmap 静默截断。
    r.x0 = max(r.x0, 0)
    r.y0 = max(r.y0, 0)
    r.x1 = min(r.x1, page.rect.width)
    r.y1 = min(r.y1, page.rect.height)
    # 竖向 +6 留白会把题注首行切进图里（如 15364 图 2 底部残留半行题注），
    # 题注上沿留 1pt 缝，宁少 1pt 也不带半行字。
    r.y1 = min(r.y1, cap_rect.y0 - 1)
    return r


def prev_caption_y(caps_sorted, idx: int, cap_rect, page_top: float) -> float:
    """上一题注的下边界：跳过与本图题注在同一行（y 区间重叠）的并排题注。

    同页双栏并排的两张图，左右题注几乎同高，不能把对方当成本图的上边界，
    否则会把本图（在另一栏）的路径全部判成「上一张图」而漏掉。
    上下堆叠的图则无论是否同栏，上一题注就是本图的上边界。
    """
    for j in range(idx - 1, -1, -1):
        r = caps_sorted[j][1]
        if r.y1 > cap_rect.y0 and r.y0 < cap_rect.y1:   # 同一行 → 并排，跳过
            continue
        return r.y1
    return page_top


def column_x(page, cap_rect) -> tuple:
    """题注所在栏的横向范围，用同栏正文块估算，不用窄窄的题注标签宽。

    题注标签（如「FIG. 2.」）往往只有 20–50pt 宽，按它取横宽会裁出一条竖条。
    这里按题注中点落在左/右半页，取同半页正文块的最小/最大 x 作为栏宽。
    全宽题注则取整页文本宽。没有任何正文块时退回题注标签宽。
    """
    blocks = []
    for b in page.get_text("blocks"):
        r = pymupdf.Rect(b[:4])
        t = b[4].strip()
        if len(t) >= 20 and r.width < 0.9 * page.rect.width:
            blocks.append(r)
    if not blocks:
        return max(cap_rect.x0 - 6, 0), min(cap_rect.x1 + 6, page.rect.width)
    if cap_rect.width > 0.6 * page.rect.width:          # 全宽题注 → 整页文本宽
        return min(r.x0 for r in blocks) - 4, max(r.x1 for r in blocks) + 4
    mid = page.rect.width / 2
    cx = (cap_rect.x0 + cap_rect.x1) / 2
    col = [r for r in blocks if ((r.x0 + r.x1) / 2 < mid) == (cx < mid)]
    if not col:
        col = blocks
    return min(r.x0 for r in col) - 4, max(r.x1 for r in col) + 4


def band_for(page, cap_rect) -> tuple:
    """在题注上方/下方找空白正文带，横向按题注所在栏取宽。"""
    blocks = []
    for b in page.get_text("blocks"):
        r = pymupdf.Rect(b[:4])
        if is_body(r, page.rect.width, b[4]):
            blocks.append(r)
    above = max((r.y1 for r in blocks if r.y1 < cap_rect.y0 - 1), default=page.rect.y0 + 36)
    below = min((r.y0 for r in blocks if r.y0 > cap_rect.y1 + 1), default=page.rect.y1 - 36)
    gap_a, gap_b = cap_rect.y0 - above, below - cap_rect.y1
    limit = 0.85 * page.rect.height
    x0, x1 = column_x(page, cap_rect)
    x0 = max(x0, 0)
    x1 = min(x1, page.rect.width)
    if gap_a >= gap_b and 60 < gap_a < limit:
        return pymupdf.Rect(x0, above + 2, x1, cap_rect.y0 - 2), f"题注上方 {int(gap_a)}pt"
    if 60 < gap_b < limit:
        return pymupdf.Rect(x0, cap_rect.y1 + 2, x1, below - 2), f"题注下方 {int(gap_b)}pt"
    return None, f"上下空白不足（上 {int(gap_a)}pt / 下 {int(gap_b)}pt）"


def padded_band(page, cap_rect, pad: float = 560) -> tuple:
    """兜底策略：定位不出图区时，连同题注一侧的周围正文一起裁下，并在图上标注。

    宁可给一张带正文的图并写明，也不给一张错图或空手返回。
    不做精确边界推断，直接以题注为锚点向上或向下取 pad 点，保证不漏图。
    """
    mid = page.rect.height * 0.45
    if cap_rect.y0 > mid:                      # 题注偏下，图多半在上方
        y0 = max(cap_rect.y0 - pad, page.rect.y0 + 20)
        y1 = min(cap_rect.y1 + 26, page.rect.y1 - 20)
    else:                                      # 题注偏上，图多半在下方
        y0 = max(cap_rect.y0 - 26, page.rect.y0 + 20)
        y1 = min(cap_rect.y1 + pad, page.rect.y1 - 20)
    # 兜底也按题注所在栏取宽；用同栏正文块估栏宽，避免窄标签裁成竖条
    x0, x1 = column_x(page, cap_rect)
    return pymupdf.Rect(x0, y0, x1, y1), "兜底：含周围正文"


def annotate(path: str, note: str) -> None:
    """在图上加一条灰色说明条，并写同名 .txt 记录裁切框与原因。"""
    from PIL import Image, ImageDraw
    img = Image.open(path).convert("RGB")
    bar = 26
    canvas = Image.new("RGB", (img.width, img.height + bar), "white")
    canvas.paste(img, (0, 0))
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, img.height, img.width, img.height + bar], fill="#ececec")
    d.text((8, img.height + 8), "CROP INCLUDES SURROUNDING TEXT - see the .txt note", fill="#333333")
    canvas.save(path)
    with open(os.path.splitext(path)[0] + ".txt", "w", encoding="utf-8") as f:
        f.write(note + "\n")


def crop(pdf: str, outdir: str, prefix: str, max_figs: int, dpi: int, pad: bool = True) -> int:
    doc = pymupdf.open(pdf)
    zoom = dpi / 72.0
    seen, done, fails = set(), 0, 0

    for pno in range(len(doc)):
        if done >= max_figs:
            break
        page = doc[pno]
        try:
            caps = caption_lines(page)
        except Exception:                 # 个别 PDF 的对象异常，跳过该页
            print(f"第 {pno + 1} 页解析失败，跳过")
            continue
        if not caps:
            continue
        rasters = []
        try:
            for img in page.get_images(full=True):
                try:
                    rects = page.get_image_rects(img[0])
                except Exception:
                    continue
                if not rects:
                    continue
                r = rects[0]
                if r.width > 40 and r.height > 40:
                    rasters.append(r)
        except Exception:
            rasters = []          # 个别 PDF 的图像对象损坏，退回矢量/空白带判据

        caps_sorted = sorted(caps, key=lambda c: c[1].y0)
        for idx, (num, cap_rect) in enumerate(caps_sorted):
            if num in seen or done >= max_figs:
                continue
            prev_y = prev_caption_y(caps_sorted, idx, cap_rect, page.rect.y0)
            # 位图、矢量两个候选都取，再动态比较，不再固定「位图优先」。
            # 位图常只是矢量大图里的一个小缩略图（如 15486 图2 的 Pointmap，79×57pt）。
            # 位图候选：先用「未合并」的位图按 X 与题注对齐，再只合并本图的并排面板。
            # 若先 group_rects 再选，两张并排图（各有题注）会被合成一块，导致两题注同图。
            above = [r for r in rasters
                     if r.y1 > prev_y and r.y1 <= cap_rect.y0 + 20]
            if above:
                xover = [r for r in above
                         if r.x1 > cap_rect.x0 - 8 and r.x0 < cap_rect.x1 + 8]
                raster = max(group_rects(xover or above), key=lambda r: r.width * r.height)
            else:
                raster = None
            vector = drawings_bbox(page, cap_rect, prev_y)
            rect, why = None, ""
            if raster and vector:
                if vector.width * vector.height >= raster.width * raster.height:
                    rect, why = vector, "矢量路径并集（面积大于位图候选）"
                else:
                    rect, why = raster, "嵌入位图（面积大于矢量候选）"
            elif raster:
                rect, why = raster, "嵌入位图（并排面板已合并）"
            elif vector:
                rect, why = vector, "矢量路径并集"
            if rect is None:
                rect, why = band_for(page, cap_rect)
            padded = False
            if rect is None and pad:
                rect, why = padded_band(page, cap_rect)
                padded = True
            if rect is None:
                print(f"图 {num}（第 {pno + 1} 页）未裁出：{why}")
                fails += 1
                continue
            # 低置信度信号：裁得比整页 1/4 还窄，多半是子图/缩略图，交模型复核，不写死拒绝
            if rect.width < 0.25 * page.rect.width:
                print(f"⚠ 复核  图 {num}（第 {pno + 1} 页）偏窄 {int(rect.width)}×{int(rect.height)}pt，"
                      f"整页宽 {int(page.rect.width)}pt；{why}", file=sys.stderr)
            # 统一夹到页面内：位图分支的越界位图（x1 > 页宽）不会被矢量分支的夹取覆盖
            rect.x0 = max(rect.x0, 0)
            rect.y0 = max(rect.y0, 0)
            rect.x1 = min(rect.x1, page.rect.width)
            rect.y1 = min(rect.y1, page.rect.height)
            out = os.path.join(outdir, f"{prefix}_fig{num}.png")
            pix = page.get_pixmap(clip=rect, matrix=pymupdf.Matrix(zoom, zoom))
            pix.save(out)
            if padded:
                annotate(out, f"{os.path.basename(out)} 第 {pno + 1} 页 图 {num}\n"
                              f"裁切框 {[round(v) for v in rect]}\n"
                              f"原因：{why}。图中含题注周围正文，引用读数前请核对 Fig {num} 原页。")
            seen.add(num)
            done += 1
            print(f"{os.path.basename(out)}  第 {pno + 1} 页  {why}  "
                  f"{int(rect.width)}×{int(rect.height)} pt → {pix.width}×{pix.height} px")
    if not done:
        print("未裁出任何图")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("outdir")
    ap.add_argument("--prefix", default="")
    ap.add_argument("--max", type=int, default=3)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--no-pad", action="store_true", help="定位失败时不裁带正文的图，直接报错")
    a = ap.parse_args()
    prefix = a.prefix or os.path.splitext(os.path.basename(a.pdf))[0]
    os.makedirs(a.outdir, exist_ok=True)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    return crop(a.pdf, a.outdir, prefix, a.max, a.dpi, pad=not a.no_pad)


if __name__ == "__main__":
    sys.exit(main())
