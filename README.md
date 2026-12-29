# lit-bilingual-translation

把英文论文 PDF 翻译成「中英逐段对照 + 图表保真 + 可版本化 Markdown + 可编译 PDF」的双语材料，并产出结构化导读的 skill。

> 作品提交材料（按「作品提交模板」填写，含优化对比、三臂对照实测与效果图）见 [docs/作品提交.md](docs/作品提交.md)。

## 效果示例

![七步流程](docs/images/pipeline.png)

| 读懂本文（PDF 第 3 页，独立一页） | 正文：逐段对照 + 原图 |
|---|---|
| ![读懂本文页](docs/images/guide-page.png) | ![正文页](docs/images/bilingual-body.png) |

![表格页：表题中英并列、原数据保留](docs/images/tables-page.png)

## 核心设计

- **忠实/准确是硬底线，雅化按文体分级**：实证/数据密集 → 严格保真；理论/概念密集 → 术语对齐优先；综述/技术报告 → 适度雅化。
- **七步流程**：判文体与学科 → 提取文本与页面图 → 逐段翻译 → 图表处理 → 组装 Markdown → 校验交付（数字闸门 + 字号自检）→ 读懂与导读。
- **三条硬约束**：不增删内容、可回查原文、不编造（读不出写「未解读」，推断标「推断」）。
- **动态选图 + 模型复核**：裁图脚本不写死位图/矢量先后，按面积动态取更完整者；裁出疑似子图/缩略图时打 `⚠ 复核`，交 read_image 人工判断，不靠固定阈值下结论。
- **首页一页读懂 + 主题由模型判**：md 顶部放「读懂本文 · 一页导读」（框架图 + 一句话 / 问题 / 方法 / 关键结果 / 结论与边界），md 首行由模型按文章类别标注 `<!-- theme: clinical|ml|general -->`，`build_pdf.py` 优先读标注，关键词打分只作兜底。

## 目录

| 路径 | 说明 |
|---|---|
| `SKILL.md` | 主指令（触发条件、按文体分级、七步流程、三条硬约束） |
| `references/translation-standard.md` | 详细翻译与交付规范 |
| `scripts/extract_pdf.py` | pdftotext + pdftoppm 提取文本与页面图 |
| `scripts/crop_figure.py` | 自动裁剪单张图件（位图/矢量动态选、兜底栏、越界夹页） |
| `scripts/check_numbers.py` | 数字闸门：英文段 → 中文块逐段比对，漏译必须为 0 |
| `scripts/paper_digest.py` | 导读：章节树、图/表清单、交叉引用检查、待填模板 |
| `scripts/guide_diagram.py` | 首页导读的论证框架图（竖向流程，支持主题） |
| `scripts/selftest.py` | 自检：主题判定、题注写法、交叉引用、闸门等 25 项断言 |
| `scripts/build_pdf.py` | 多篇 Markdown → 单文件 PDF（KaTeX + 分学科模板 + 字号自检） |
| `scripts/table_to_plot.py` | 从表格解析数据重绘图（导读用） |
| `assets/guide_template.md` | 首页「读懂本文」一页导读模板（含主题标注与分页符） |
| `assets/术语表模板.md` | 跨论文术语一致性模板 |
| `assets/templates/*.css` | clinical / ml / general 三套 PDF 版式模板 |
| `assets/fixtures/` | selftest 样例（题注、主题、闸门、列表引用） |
| `docs/性能对比报告.md` | 性能数据与市场方案对比 |
| `docs/对比测试报告.md` | 与机模（裸跑）、同类公开 skill 的三臂对照测试 |
| `docs/作品提交.md` | 按提交模板填写的作品介绍（任务 / 作品 / 效果 / 优化对比 / 行业对比） |

## 性能

![三臂墙钟耗时对比](docs/images/bench-time.png)

- **三臂对照**（2026-12-16，同模型、同一 5 页 6 图 2 表论文）：本 skill 592 s、机模（裸跑）1,472 s、同类公开 skill 1,093 s；三臂均保留 6 图 2 表，差异主要在耗时、流程留痕与可复现性（n=1，详见 [docs/对比测试报告.md](docs/对比测试报告.md)）。
- **脚本步骤**（提取/裁剪/编译/闸门/导读）：分钟级。
- **全流程**（翻译 + 图定位裁剪 + 校验 + 导读）：小时级，是主要成本。

详见 [docs/性能对比报告.md](docs/性能对比报告.md)。

## 依赖

- **Python 包**：`markdown`、`pymupdf`（自动裁图 + 字号自检）、`matplotlib` + `numpy`（表格重绘、框架图）、`Pillow`（兜底图标注）
- **系统**：`pdftotext` / `pdftoppm`（Poppler）、Edge（`msedge.exe`，打印 PDF）
- **联网**：KaTeX 公式渲染走 CDN，离线时公式显示为源码

## 使用

1. 将 `SKILL.md` 连同 `references/`、`scripts/`、`assets/` 装入 Agent 的 skill 目录。
2. 翻译：`python scripts/extract_pdf.py <论文.pdf> <输出目录>` → 逐段翻译 → `crop_figure.py` 裁图 → 组装 Markdown（首页「读懂本文」见 `assets/guide_template.md`）。
3. 校验：`python scripts/check_numbers.py <对照md>`（漏译必须为 0）→ `paper_digest.py <md> --out <导读md>`（无悬挂引用）。
4. 编译：`python scripts/build_pdf.py <输出.pdf> <md文件...> [--theme auto|clinical|ml|general]`。
5. 改脚本后：`python scripts/selftest.py`，25 项断言必须全 PASS。

## 许可证

木兰宽松许可证第 2 版（Mulan PSL v2），见 [LICENSE](LICENSE)。
