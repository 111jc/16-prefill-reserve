# 第 16 题　KV 缓存预留与分块预填充

[终审报告](AUDIT.md) · [引用信息](CITATION.cff) · [版本文件清单](SHA256SUMS) · [GitHub Release](https://github.com/111jc/16-prefill-reserve/releases/tag/v1.0.0)

**相同延迟门槛下，动态更新 KV 预留的平均收益随负载改变，独立 CPU 实测尚不能确认稳定提升。** 本项目实现了真实分页 KV 的本地 CPU 推理引擎，在固定 Stories260K 权重、请求、输出与资源预算下比较八种策略。流量开环到达，主指标要求一个请求完成且同时满足首词不超过 85 ms、该请求相邻发词间隔的 p95 不超过 6 ms。

| CPU 实测，16 个 KV 块，输入 100 请求/秒 | 动态预留 R | 类别预留 C | R−C 配对差（95% 区间） |
| --- | ---: | ---: | ---: |
| 高离散突发流的达标请求/秒，测试前在本地冻结的主测点 | 70.32 | 64.33 | +5.98 [−7.85, 19.81] |
| 缩放后的 Azure 对话轨迹，达标请求/秒 | 65.39 | 68.44 | −3.05 [−9.97, 3.87] |

表中是原测量。差值由未舍入的逐种子指标计算。主测点的点估计为 +9.3%。C 是独立开发集选出的最强基线；测试均值最高的其他策略是固定块余量 F（66.60）。R 相对 F 为 +3.72 [−11.44, 18.87]。短提示达标率相对 C 的差值为 +7.8 个百分点，区间 [−5.3, 20.9]。预定的实时收益下界 >3 请求/秒、公平下界 ≥−2 个百分点均未达到。90% 合格率下，高离散突发流最高通过的已测速率为 R 65、C 30 请求/秒；Azure 上均为 65。这些是短窗口的离散网格结果。

独立终审复测沿用相同种子和冻结参数。在高离散突发流上，R 为 6.11、C 为 5.87 达标请求/秒，配对差 +0.24 [−1.36, 1.85]。Azure 上差值为 −1.13 [−7.87, 5.60]。复测 CPU 共 16,384 个请求，11,880 个完成。两次绝对吞吐差异明显，未合并估计。[复测原始 CPU 日志](results/review/raw-cpu) · [对照与区间](results/review/repeat-paired.csv)。

## 论文与证据

- [中文论文 PDF](paper/paper-zh.pdf) · [中文 LaTeX](paper/paper-zh.tex) · [English paper PDF](paper/paper-en.pdf) · [English LaTeX](paper/paper-en.tex) · [共享文献库](paper/references.bib)。两稿共用五个公式、三张表、一幅图和来自日志的数值宏，采用 IEEEtran conference 双栏版式。
- [源代码](src) · [在线决策](src/policy.py) · [分配器与调度循环](src/engine.py) · [模型前向](src/model.py) · [实验驱动](src/experiment.py) · [实际 CPU、OS、内核及软件版本](results/environment.json)。
- [预定指标与停止规则](config/protocol.json) · [开发选择与代码哈希](results/frozen.json) · [数据来源、转换及许可](data/README.md) · [查新与可证伪对照](PRIOR-WORK.md)。
- [逐运行结果](results/runs.csv) · [各组均值](results/cells.csv) · [配对区间](results/paired.csv) · [最大输入速率](results/capacity.csv) · [原始记录与字段字典](results/README.md) · [自动判定](results/decision.json)。
- [Lean 4 定理](formal/Reserve.lean) · [假设与实现映射](formal/README.md) · [构建与公理输出](results/lean-build.log) · [输出复核](results/audit.json) · [作者 C 实现差分](results/upstream-audit.json)。

## 最小复现

在本目录运行以下命令。在本机的复现流程中，完整读取 512 次 CPU 和 2,560 次模拟的压缩原始记录，重新生成 3,072 行汇总、区间、边界和论文数字；实际重跑八种策略的小型正确性用例、去调度推理、作者 C 参考及 Lean 构建和差分。验证在项目内部的临时目录进行，保存的正式测量保持可供复核。

```powershell
python reproduce.py --figure
```

全量重新计时使用同一份冻结耗时表、策略和阈值，新的原始测量会进入单独的 `reproductions/run-*`。CPU 系统计时会随机器负载变化。冻结的确定性模拟可重算原时间轴，宿主运行时间不参与模拟终点。

```powershell
python reproduce.py --rerun
```

复现论文表格及图 1 的完整原始日志验证使用干净虚拟环境，先运行 `python -m pip install -r requirements-review.lock`。仅使用 NumPy 的数值验证可运行 `python reproduce.py`。

实验依赖 Python 3.13、NumPy（原机 2.5.4）、C 编译器（原机 MinGW GCC 15.2.0）、Lean 4.19.0 / Lake。干净环境可运行 `python -m pip install -r requirements.txt` 并安装同版本 Lean；归档自带校验过的权重及长度数据。复现器按 `config/archive.sha256` 验证证据和主要实现。模拟、真实推理、串行参考均固定一个 BLAS 线程。要在另一台机器重新开发校准，在独立复制目录按 `python src/profile_cpu.py`、`python src/experiment.py pilot`、`python src/experiment.py tune` 的顺序执行，得到另一份设备校准实验。

论文表和数值可用 `python src/paper_data.py` 生成。作图可安装 `requirements-figures.txt` 后运行 `python src/figure.py`，已归档矢量图可直接用于编译。运行 `python paper/build.py` 重编两稿，支持 Tectonic 或 XeLaTeX + BibTeX。需要 IEEEtran、amsmath、booktabs、fontspec、xeCJK、Times New Roman 或 TeX Gyre Termes，以及宋体/黑体/楷体或 Fandol 字体。项目不分发操作系统字体。

## 验证覆盖与实机边界

- 8 个测试种子，按运行配对。真实 CPU 端到端测量覆盖 16,384 次请求，212,864 个贪心发词全部与串行参考一致；在 512 个独立请求上，作者 FP32 的 6,652 个词元与本地 FP64 完全一致。模拟扩展到五种流量、16/48 两档缓存；四个超时均含在指标中。
- 108,800 次物理页边界枚举，10,530 次 Lean/Python 差分，1,420,423 个 CPU 与模拟批次预算复核通过。当前批次安全的证明依赖独占分配快照，未来是否抢占仍由实际负载决定。在主测点，R 的未截断预测覆盖 83.5%，截断后对正增长决策机会的整批覆盖为 55.7%，实际 10.2% 的请求曾被抢占，18.4% 违反延迟门槛。
- 真实 CPU 上主测点 R 的忙碌期活动解码均值为 1.29，C 为 1.26，单纯两驻留位对照为 1.20。预测、收缩并发和避免重算的效果不能仅凭吞吐点估计作因果拆分。48 块的模拟网格在输入 100 请求/秒时 R 与 C 的差值均为零。
- **待测配置。** 计划在一张 A100 80 GB、7B 稠密模型、固定版本 vLLM 上验证长提示与自然 EOS；采用 16 词元一页、4,096 / 16,384 页，测量 1 s TTFT 与 25 ms 请求内 p95 ITL。以开发负载选三档输入率，重尾突发和公开轨迹各一组。8 策略 × 3 速率 × 2 容量 × 2 流量 × 5 次 ×（2 分钟预热 + 8 分钟测量）合计 80 卡时，另预估 2 卡时剖析。此项未运行；生产模型、长窗口稳态、自然停止及跨设备收益均有待验证。

署名为梁家聪（Jiacong Liang）。本版本为双语研究报告及软件复现包。自有代码、Lean 证明和合成输入采用 MIT；两版论文和自制图表采用 CC BY 4.0。早期版本已经授予的许可继续有效。[完整许可范围](LICENSES.md) · [外部材料归属](data/README.md)。

