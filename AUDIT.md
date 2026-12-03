# 第 16 题终审报告

**审定日期** 2026-12-03（北京时间）。**审定版本** v1.0.0。**作者** 梁家聪（Jiacong Liang）。

**审定结论** 研究报告通过内容与复现终审。主分析和重新计时均未建立稳定的吞吐优势。论文发布两次实际测量和相同的模拟轨迹，明确区分原测量条件下的网格观察、跨会话可复测结果和单批次安全证明。

## 主张、证据与判定

| 主张 | 对照、假设与口径 | 原始证据与核验方式 | 状态或修订 |
| --- | --- | --- | --- |
| 历史条件分位数改变分页 KV 的分块准入 | I 为当前活动解码，D 是下一步实际新页，H 被物理余量和比例上限裁剪。候选按词元数降序，时延条件使用经过单调化的成本估计。原引擎、固定分块、Sarathi 式、截止时间、固定块余量、静态类别和驻留上限基线共享池、内核、FIFO 与恢复路径。 | [决策](src/policy.py)、[提交和回收](src/engine.py)、[主协议](config/protocol.json)、[开发选择](results/development.csv)。 | 与公式 (1)–(4) 一致。候选和本地基线对应已发表机制，比较范围限于本引擎。 |
| 缓存预测的增量可与只保留块余量或降低并发对照 | C 与 R 共享同一历史分位水平、0.50 预留上限、候选与截止时间，只改变分位数是否按已经生成的数量重新取样。F 以固定比例保留实际空闲块。L 使用两驻留位。所有实验用共同 64 词元及最多 16 驻留位，L 的人为约束是其干预。 | 开发集同一 3 个种子、3 种流量、2 档容量。每个可调家族三个参数，原引擎默认一点。C 的开发平均达标吞吐最高。测试基线共享配对迹线、随机顺序与硬件。[开发数据](results/development.csv) · [冻结选择](results/frozen.json) · [测试对照](results/cells.csv) | 核对通过。表 II 的并发和重算数据只作机制诊断。R 忙期平均活动解码 1.29，C 1.26，L 1.20；均值不能分离重算和队列机制。 |
| 数据划分及在线信息隔离 | 历史 1,536、校准 960 个请求，随后开发选参，再生成独立测试实例。Azure 按不重叠原行号作划分，测试 CPU 窗口是对应模拟窗口的前缀。模拟与 CPU 两种证据共享请求来源。历史或开发没有同一精确提示出现在测试。目标输出长度由外部驱动在发词后检查。 | [划分哈希](data/splits.csv) · [协议与时间记录](config/freeze-history.json) · [在线视图](src/policy.py) · [反事实检查](validation/workload_review.py) · [检查输出](results/review/workload-check.json)。 | 各划分的 Azure 行及精确合成提示交集均为空。只改变未来停止长度，到首个改变了完成状态的发词之前，八个策略的调度前缀均相同。共享长度生成规律属于设定的一部分。冻结日期取自本地记录。 |
| 合成负载控制平均长度，Azure 轨迹提供另一个压力条件 | 每八个请求提示／输出均值 24／12。两档离散程度的分布各有两点支撑，提示与输出相关系数随分布由 0.50 变为 0.33。突发和常规到达各用相同种子的到达差随机数，归一到同一输入率。Azure 使用有许可的时间与长度并缩放、整取和截断。 | [流量生成器](src/workload.py) · [原始 Azure 及映射说明](data/README.md) · [复算](validation/workload_review.py)。 | 把旧稿的“重尾”改为“高离散”，区分尾部幅度与提示／输出构成。公开轨迹用于长度回放，生产级长提示和自然 EOS 保留为待测。 |
| 达标吞吐与统计口径 | 完成且 TTFT ≤85 ms 且请求内相邻发词间隔最近秩 p95 ≤6 ms。分母为 `max(N/rate,last_terminal_s)`，包括排空。拒绝、容量失败、超时计作未达标。总体 p95 先在每次运行的完成请求内聚合，再跨运行取均值。配对双侧 95% Student-t 用八个种子差、df=7。仅冻结主比较给出判定。 | [独立公式实现](validation/claim_check.py) 从 [原始事件](results/raw) 复算 3,072 次，336 个策略对照，并用 [原汇总](results/paired.csv) 交叉核对。 | 统计单位是种子块，同一主机的时间漂移不会由配对区间覆盖为跨会话误差。相对提升以未舍入的 C 吞吐为分母。 |
| 主测点 R 的吞吐点估计增大 | 高离散突发、16 块、100 请求/秒。原测量 R=70.3153、C=64.3340 达标请求/秒。配对差 +5.9813，95% 区间 [−7.8510, 19.8135]，相对 +9.30%。固定余量 F 的测试基线均值最高，为 66.60，R−F 为 +3.72 [−11.44,18.87]。 | [独立复算](results/review/independent.json) · [原始逐种子结果](results/runs.csv) · [自动判定](results/decision.json) · [原测量向量图](paper/goodput.pdf)。 | 点估计与舍入无误。吞吐差下界未超过 3，短提示达标率差为 +7.8 个百分点 [−5.3,20.9]，下界低于 −2。原测量没有通过主判据。 |
| 可承受输入速率依赖负载与会话 | 每个通过的速率及所有更低网格点须有至少 90% 的到达请求达标。原高离散突发 R=65、C=30；配对重采样网格差区间 [−30,70]。Azure 两者均为 65，100 请求/秒时差值 −3.05 [−9.97,3.87]。 | [网格数据](results/capacity.csv) · [容量 bootstrap](src/capacity_interval.py) · [配对差](results/capacity-interval.csv)。 | 将最大速率限定为离散网格的描述量。零是低于最小观测点的标记。复测两种流量在最低点均未达 90%，两次测量不可合并解释。 |
| 绝对端到端速率在终审复测中明显变化 | 同一主机、同一冻结耗时表、八策略 × 八种子、相同权重及轨迹。在干净 Python 3.13.13、NumPy 2.5.4 环境重新计时 512 次 CPU 与重跑 2,560 次模拟。NumPy 前向和 OpenBLAS 二进制分别与原环境一致。 | [复测 CPU 逐轮日志](results/review/raw-cpu) · [复测配对结果](results/review/repeat-paired.csv) · [复测摘要](results/review/repeat-audit.json) · [会话后耗时剖析](results/review/posthoc-profile.json) · [复算入口](validation/review_repeat.py)。 | 主测点 R=6.11、C=5.87，差值 +0.24 [−1.36,1.85]，判据再次失败。Azure R=3.96、C=5.09，差值 −1.13 [−7.87,5.60]。16,384 个 CPU 请求中 4,504 个超时，均计入。复测后测得空闲解码时 32 词元预填充的中位数 11.12 ms，原值 3.24 ms。原因未测定。两次数据并列保留并在两版摘要披露。 |
| 未截断预测覆盖、实际预留和违约是不同的量 | 0.70 是历史分位候选中到达 90% 校准覆盖的最小值（2,657 个在途里程碑观测达到 91.6%）。实际主点预测覆盖 R 83.5%、C 65.4%。裁剪后 R 覆盖所在步的全部真实后续增页为 55.7%。至少抢占一次为 10.2%，违反延迟要求 18.4%。 | [校准记录](results/calibration.json) · [逐轮观测](results/raw/cpu) · [分母说明](results/README.md)。 | 数值、单位、分母一致。没有把基于逐请求历史样本的边际覆盖当作未来整批覆盖保证。 |
| 模拟在较宽缓存下结果收敛 | 主负载 16 块、100 请求/秒下 R−C 模拟差 +7.62 [1.26,13.99]。48 块、100 请求/秒的五个负载均持平。原模拟及重跑均四次超时。 | [模拟批次](results/raw/sim) · [表 III](paper/sim-rows.tex) · [模拟时间线摘要](results/review/independent.json)。 | 复测 2,560 条模拟的事件差分一致。规范化摘要排除宿主计算时间列，保留全部虚拟时刻和决策。GPU 性能需实测。 |
| 重算和混批不会改变被测贪心输出 | CPU 按已发词元历史重建缓存。比较每个实际发出的词元，包括未完成前缀。512 个独立输入的去调度 FP64 结果另用固定提交的作者 FP32 逐词元 C 推理核验证。 | [原审计](results/audit.json) · [复测审计](results/review/repeat-audit.json) · [作者实现审计](results/upstream-audit.json) · [C 包装](validation/oracle.c) · `python reproduce.py --figure`。 | 原 212,864、复测 158,206 个已发词元全部逐 ID 一致。独立参考的 6,652 个词元一致。适用范围为当前权重、贪心与外部停止。 |
| 发出的当批不会超出快照容量 | 假设单一分配器独占快照，used + F = K，块数为自然数，D+H ≤ F，候选的页开销由同一计量口径计算。由守卫得提交后 H 仍可用。 | [Reserve.pickedFits 与 Reserve.currentBatch](formal/Reserve.lean) · [假设映射](formal/README.md) · [干净构建与公理输出](results/review/repeat-lean-build.log) · [Lean/Python 差分](results/review/repeat-lean-differential.log)。 | Lean 4.19.0 无外部依赖，`lake build` 通过。只用 `propext`、`Classical.choice`、`Quot.sound`，没有证明占位或自设结论。108,800 次 Python 物理页枚举及 10,530 次 Lean 差分通过，两次实验逐轮均未见容量越界。越界检查只覆盖当前批。 |

## 引用与归属

核对原文中的作者、版本、机制及对照适用性。Sarathi 式和 SLOWeave 的本地实现复现预算与截止时间规则。Cheng 等已有类别预留，Stint 已使用解码时估计。可引用的新证据是同一个有物理页池的 CPU 引擎上对“静态类别估计后扣进度”与“基于幸存历史更新剩余分位数”的配对比较、负结果及形式化的单批容量边界。公开仓库检索没有确定首创性或可验证的 SLOWeave 作者实现提交。[查新与固定链接](PRIOR-WORK.md)

- PagedAttention、Sarathi-Serve、DistServe 对应页式管理、混批分块和联合 SLO 的背景。 [PagedAttention](https://arxiv.org/abs/2309.06180v1) · [Sarathi-Serve](https://www.usenix.org/conference/osdi24/presentation/agrawal) · [DistServe](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin)
- SLOWeave、鲁棒类别预留和 Stint 的时延策略、到达时配置与抢占路径分别核对。 [SLOWeave](https://arxiv.org/html/2609.07883v1) · [鲁棒 KV 预留](https://arxiv.org/abs/2607.16892v1) · [Stint](https://arxiv.org/abs/2611.20106v1)
- Splitwise 与 Azure 发布页用于长度与时间戳的署名。模型卡、权重、逐词元 C 参考及相应许可固定到发行版本。 [Splitwise](https://doi.org/10.1109/ISCA59077.2024.00019) · [Azure 数据说明](data/README.md)
- 梁家聪确定研究问题、对照要求和公开发布安排。OpenAI Codex 辅助实现、实验、形式化、起草、翻译及终审。两版以研究报告署名，引用元数据的资源类型是 Software，DOI 指向同时包含两版论文的软件复现包。

## 编译、复现及公开范围

- 在锁定 Python 虚拟环境执行 `python reproduce.py --figure`。从原事件重新生成表 I–III、图 1、主判据、逐种子差与容量表，重新验证复测 CPU 数字、作者 C 参考和 Lean。第二次现场计时可用 `python reproduce.py --rerun` 独立复现。[依赖](requirements-review.lock) · [复现入口](reproduce.py)
- `python paper/build.py` 构建 IEEEtran conference 默认双栏。中文配置 CJK 字体，两版共用文献库、图表、公式与数值文件。逐页查看两版 PDF，核对页边距、公式、图表编号、中文字体及八条引文。辅助检查记录 PDF 摘要和相同的 BibTeX 输出。[版面与数值验收](results/paper-qa.json)
- 发布载荷由 Git 清单控制。仅含本题论文、源代码、经过授权的公开数据与权重、结果、允许分发的上游对照、复现工具和许可证。排除凭据、私有路径、安装目录、缓存、LaTeX 中间文件及其他研究。按数学项目惯例采用 MIT 与 CC BY 4.0，并保留第三方许可。[许可范围](LICENSES.md)

