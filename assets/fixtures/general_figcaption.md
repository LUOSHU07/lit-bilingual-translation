# Kong 等（2026）《VoltEDA：用 Volterra–Laguerre 建模分解非线性皮肤电活动》中英对照

- 原文题名：VoltEDA: Nonlinear Electrodermal Activity Decomposition Using Volterra–Laguerre Modeling
- 作者：Youngsun Kong, Yongbin Lee, I-Ping Chen, Ki H Chon
- 出处：arXiv 预印本，arXiv:2612.15453v1 [eess.SP]，2026-12-09

*（本节选仅用于流水线测试：摘要与首页三段，未覆盖全文。）*

## 摘要 Abstract

Common decomposition methods for electrodermal activity (EDA), which reflects sympathetic sudomotor activity, assume linear driver–response dynamics. We developed VoltEDA, a Volterra–Laguerre framework modeling nonlinear interactions among delayed sudomotor inputs. We compared VoltEDA with seven benchmarks using synthetic recordings, experimental heat-pain data (87 participants), and clinical dental-pain data (103 participants). In clean simulations, VoltEDA achieved significantly lower phasic errors than all benchmarks and lower tonic errors than most. The nonlinear third-order model achieved significantly higher median driver F1 (0.68) than the linear first-order model and all benchmarks (up to 0.49).

> 反映交感促汗活动的皮肤电活动（electrodermal activity, EDA），其常用分解方法假定驱动—响应为线性动态。我们提出 VoltEDA，一个用 Volterra–Laguerre 框架刻画延迟促汗输入之间非线性相互作用的模型。我们以合成记录、实验性热痛数据（87 名参与者）与临床牙痛数据（103 名参与者）将 VoltEDA 与七个基准比较。在干净仿真中，VoltEDA 的相位误差显著低于全部基准，基线误差低于多数基准。非线性三阶模型的驱动 F1 中位数（0.68）显著高于线性一阶模型与全部基准（最高 0.49）。

## I. 引言 Introduction

Electrodermal activity (EDA) reflects changes in the electrical properties of the skin associated with sympathetically mediated eccrine sweat-gland activity. Although eccrine sweating plays a major role in thermoregulation, sweating on the palms and soles is particularly responsive to psychological stimuli, including emotional arousal and mental stress [1]. Such sweating has been proposed to facilitate grip and locomotion by regulating skin moisture and friction [2].

> 皮肤电活动（EDA）反映与交感介导的外泌汗腺活动相关的皮肤电学性质变化。尽管外泌汗腺出汗在体温调节中起主要作用，手掌与足底的出汗对心理刺激尤其敏感，包括情绪唤起与心理压力 [1]。有研究提出，这类出汗通过调节皮肤湿度与摩擦来帮助抓握与运动 [2]。

**Figure 1:** VoltEDA decomposition pipeline. （图 1：VoltEDA 分解流程。）

FIG. 4. Spectrum I(Δ) versus hop rate k.

Figure 5 ηmax after every step of the algorithm.

Table 3

实验条件与参数设置。

**Figure 6.** Bold period figure caption. （图 6：粗体句点式图题。）

**Table 4.** Bold period table caption. （表 4：粗体句点式表题。）

The semantic-divergence metric is plotted in Fig. 3 for both models.

Fig. 2: Stability of Attack Success Rate Fig. 3: Semantic divergence score.

The ablation removing each component is shown in Fig. 7. Results are plotted below. Figure 7: Ablation study results across components.

The full pipeline is detailed in Fig. S1. We used a standard alignment protocol.
