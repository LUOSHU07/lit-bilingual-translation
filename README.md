# lit-bilingual-translation

把英文论文 PDF 翻译成「中英逐段对照 + 图表保真 + 可版本化 Markdown + 可编译 PDF」的双语材料的 skill。

## 核心设计

- **忠实/准确是硬底线，雅化按文体分级**：实证/数据密集 → 严格保真；理论/概念密集 → 术语对齐优先；综述/技术报告 → 适度雅化。
- **六步流程**：判文体 → 提取文本与页面图 → 逐段翻译 → 图表处理 → 组装 Markdown → 回读校验。
- **两条硬约束**：不增删内容、可回查原文。

## 目录

| 路径 | 说明 |
|---|---|
| `SKILL.md` | 主指令（触发条件、按文体分级、六步流程） |
| `references/translation-standard.md` | v2 详细翻译规范 |
| `scripts/extract_pdf.py` | pdftotext + pdftoppm 提取文本与页面图 |
| `scripts/crop_figure.py` | 从页面图裁剪单张图件 |
| `scripts/build_pdf.py` | 多篇 Markdown → 单文件 PDF（KaTeX + 图表） |
| `assets/术语表模板.md` | 跨论文术语一致性模板 |
| `docs/性能对比报告.md` | 性能数据与市场方案对比 |

## 性能

- **脚本步骤**（提取/裁剪/编译）：合计约 2 分钟，其中 7 篇已译 Markdown 编译成 191 页 PDF 约 9.5 秒。
- **全流程**（翻译 + 图定位裁剪 + 校验）：小时级，是主要成本。

详见 [docs/性能对比报告.md](docs/性能对比报告.md)。

## 使用

1. 将 `SKILL.md` 连同 `references/`、`scripts/`、`assets/` 装入 Agent 的 skill 目录。
2. 翻译：`python scripts/extract_pdf.py <论文.pdf> <输出目录>` → 逐段翻译 → 裁剪图件 → 组装。
3. 编译合集：`python scripts/build_pdf.py <输出.pdf> <md文件...>`。
