# 自检样例：机器学习（主题应为 ml）

> 本文件是技能自检用的摘录，不是完整译文；数字须与英文一致。

Looped language models execute a block of layers several times per token, with shared weights. We scale looping to a 700B-parameter mixture-of-experts (MoE) language model built on the HySparse2 architecture: we add a second pass over a 22-layer block of its self-decoder.

> 循环语言模型让一个层块在每个 token 上执行若干次，且各次共享权重。我们把循环扩展到基于 HySparse2 架构的 700B 参数混合专家（MoE）语言模型：在自解码器的 22 层层块上增加第二遍执行。

**图 1（Figure 1）：** 自检用图题。
