# 查新记录与可证伪对照

核对日期为 2026-12-02。以 PagedAttention、Sarathi-Serve、SLOWeave 三篇原文为起点，追读联合首词/逐词延迟目标、按请求类别预留和解码时长度估计。检索还组合了“remaining output length”“KV reservation”“deadline”“prefill chunk”及作者名。检索到的最接近机制是 SLOWeave 的截止时间分块、Cheng 等的类别资源预留以及近期 Stint 的解码期估计。未找到可核实的、在同一单引擎用本文两条守卫、剩余长度条件化及同一 ITL 聚合所作的完整对照。检索范围不足以确立首创性。

| 已有工作做了什么 | 本题实际改变的变量 | 怎样推翻额外价值的主张 |
| --- | --- | --- |
| Kwon 等，PagedAttention，SOSP 2023，arXiv:2309.06180v1。按需物理分页，减少碎片，支持复用。 | 固定分页与回收实现，只改变每次决策时留出的可用块。 | 精确记账或共享原引擎预算即可达到相同达标吞吐。 |
| Agrawal 等，Sarathi-Serve，OSDI 2024，arXiv:2403.02310v3。分块预填充与解码混批。 | S 使用经开发集调优的总预算，X 调优提示分块上限。在相同内核加上在线物理余量判断。 | 最佳固定分块与在线策略相当，或在线策略仅通过推迟长提示改善词间延迟。 |
| Song 等，SLOWeave，arXiv:2609.07883v1。以最早下一词元期限和混批耗时选择最大可行分块。其参考设置使用 1,000 请求、五种子、请求内 p99 及不同 GPU 配置。 | 复原其单等待队列/单预填充、无可行分块时只解码的规则，共享 CPU 耗时表和有限候选。额外使用当前物理页数与剩余长度分位数。 | D 在同一压力下与 R 等效；增益仅来自延迟预测或只来自减少并发。 |
| Cheng、Do、Nguyen，arXiv:2607.16892v1。未知解码长度下，按类别做鲁棒预留，联动并行度及路由优化。 | 本地 C 取类别总长分位数后扣除进度；R 先筛选同类尚存活历史请求，再取剩余长度分位数。其余守卫、参数网格与上限相同。 | 开发集最强对手 C 与 R 的配对差下界未超过 3 请求/秒，或短请求不满足非劣界。此次两条均未通过。 |
| Shi 等，Stint，arXiv:2611.20106v1。用隐状态预测选择抢占对象并保存状态。SGLang 也提供控制请求准入保守程度的机制。 | 固定最新驻留者抢占与完整重算，不利用隐状态；L 直接限制并发，F 留出固定头寸，只在 R 使用条件分位数。 | 固定预留或两驻留位的测试吞吐相当，或收益不能与流量波动区分。 |

**可核对的实现与版本**

- [vLLM，1ed3bfe1f4950c00be2e149c4c0a9aabfb28445a](https://github.com/vllm-project/vllm/tree/1ed3bfe1f4950c00be2e149c4c0a9aabfb28445a)；[PagedAttention 原论文](https://arxiv.org/abs/2309.06180v1)。这里的 N 是本地运行引擎的默认 64 词元预算。
- [Sarathi-Serve，bf7ddaf1d3464aec61d0fb6b9d1312b3b149dc8a](https://github.com/microsoft/sarathi-serve/tree/bf7ddaf1d3464aec61d0fb6b9d1312b3b149dc8a)；[OSDI 论文](https://www.usenix.org/conference/osdi24/presentation/agrawal)。S 仅移植其混批预算原则。
- [SLOWeave 算法 1 及实验设置](https://arxiv.org/html/2609.07883v1)。作者文中描述了配套实现。论文可见链接、按题名及 SLOWeave 查询公开 GitHub 库均未定位到可核验的作者提交；D 按论文公式独立实现。未复现作者 A100/H100 的数值。
- [Cheng 等的鲁棒预留原文](https://arxiv.org/html/2607.16892v1)；[Stint 原文](https://arxiv.org/abs/2611.20106v1)。未取得用于本文实测的作者实现提交。C 为受前者启发的局部控制，未把任何作者的集群实验数值混入结果。
- [SGLang，e19bb0346f3c37282846e10df6ab5ca883b45102](https://github.com/sgl-project/sglang/tree/e19bb0346f3c37282846e10df6ab5ca883b45102)；[官方调参说明](https://docs.sglang.ai/advanced_features/hyperparameter_tuning.html)。[DistServe，82831f1604cc6b10bebd360f6c437a07790dde9f](https://github.com/LLMServe/DistServe/tree/82831f1604cc6b10bebd360f6c437a07790dde9f)；[OSDI 原文](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin)。这两个项目提供机制及指标背景。
- [模型、C 推理参考、Azure 数据与精确版本](data/README.md)。[共享 BibTeX 文献库](paper/references.bib)。[IEEE 会议模板入口](https://conferences.ieeeauthorcenter.ieee.org/write-your-paper/authoring-tools-and-templates/)。编译使用官方 IEEEtran.cls 1.8b、IEEEtran.bst 1.14。

