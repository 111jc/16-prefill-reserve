# 如何从记录读出结论

| 文件 | 用途 |
| --- | --- |
| [pilot.csv](pilot.csv)、[profile.json](profile.json)、[calibration.json](calibration.json) | 开发小试、各格原始内核采时（ms）及单调 p50/p90、各分位候选与历史/校准样本数。 |
| [development.csv](development.csv)、[frozen.json](frozen.json)、[协议](../config/protocol.json) | 每个开发种子/参数/流量/容量的指标，以及测试前冻结的参数、方法代码哈希和主比较。全量测试记录另按种子保存。 |
| [CPU 逐请求与逐轮日志](raw/cpu)、[模拟日志](raw/sim)、[哈希](raw-checksums.csv) | 每种后端八份 gzip JSONL。每行一次完整运行。CPU 为墙钟，sim 为根据 profile p50 计算的虚拟时钟。运行内墙钟另有记录。 |
| [runs.csv](runs.csv)、[cells.csv](cells.csv)、[paired.csv](paired.csv) | 逐次运行、等权种子均值、每项 R 减该基线的配对差与 95% Student-t 区间。相对差以基线均值作分母。 |
| [capacity.csv](capacity.csv)、[capacity-interval.csv](capacity-interval.csv) | 各策略在四个输入速率的总达标比例、连续通过 90% 的最高网格点。0 表示低于最小网格点；最高点通过只表示至少达到该速率。附加的描述性区间用 5,000 次种子配对 bootstrap，跨全部速率及双方同步抽样。 |
| [reference.json](reference.json)、[作者实现差分](upstream-audit.json)、[审计](audit.json)、[判定](decision.json) | 每条独立 CPU 请求的无调度完整输出；FP32 作者实现和 FP64 本地串行推理的差分；逐步预算、逐请求身份、配对样本和输出的一致性；主检验。 |
| [environment.json](environment.json)、[Lean 构建](lean-build.log)、[Lean 差分](lean-differential.log)、[边界测试](correctness.json) | 主机、内核、依赖/BLAS 和编译器，形式化及实现差分。 |

## 原始行的字段与单位

每行顶层有 `mode, policy, param, stream, seed, cfg, horizon_ms, run_wall_ms, requests, steps`。一切毫秒时间戳从本次共同的轨迹起点算起。输入在脚本外部预先生成，按预定到达时间入队，无客户端背压；到达一个迭代中间时下一轮才可服务。暴露时长等于 `max(N/rate,last_terminal_ms/1000)`。测量覆盖预定到达后的空闲及窗口后的排空，排除装载权重和批外序列化。CPU 时间使用单调高分辨率时钟，包含 Python 调度、实际模型前向、运行内遥测与系统噪声。

每个 `requests` 元素依次为请求 ID、预定到达 ms、提示词元数、驱动目标输出词元数、源轨迹行号（合成为 -1）、首次获服务 ms（未服务为 -1）、终止 ms、状态、抢占次数、重算词元数、实际输出 ID 列表（模拟为空）、每个发词时刻 ms。请求级 p95 取有序间隔序列的第 `ceil(.95*n)` 项，空序列取零。仅 done 可达标。排队、重算、拒绝、容量不足和超时均有独立记录。表中跨请求 p95 在完成请求上计算；分母为所有到达的达标率另报。所有 CPU 请求均完成，四个模拟超时完整保留。

每个 `steps` 元素依次为调度时刻 ms、批完成 ms、分配前物理空闲块 F、解码新块 D、预填充新块 A、预留 H、本轮预填充词元 c、待预填充的请求 ID（无为 -1）、决策前驻留数、调度至输入准备完成的实际微秒、活动解码列表。活动行给出 ID、已生成数、缓存位置数、决策时剩余长度预测（不使用预测的策略为 -1）。给定请求 ID 可以关联到提示类别。即使一个词元不新增页也会占用计算预算。CPU “decision_us” 含视图构造、选择、页分配和输入整理，不能解释为单独的预测器耗时。模拟的 decision_us 是模拟程序自身的宿主耗时，不参与其虚拟时钟。

## 诊断分母

- `attain` 为达标数/所有到达；`short_ok` 的分母为提示不超过 24 的所有到达。`out_tok_s` 为实际流出的输出词元/观测时长。`active_busy` 用忙碌迭代的时长加权，`peak_res` 为各轮决策前的驻留峰值。
- `forecast_cover` 汇总有待预填充时的活动请求-迭代观测，并检验真实剩余长度是否小于等于当时的未截断预测。开发校准在固定生成里程碑采样，测试覆盖按实际服务机会加权，两种覆盖率的分母不同。
- `physical_cover` 在有待预填充且真实后续页增量大于零的迭代上，检查 H 能否容纳活动解码集合未来全部净增页数；离线计算不抵扣其间其他请求的提前释放。`preempt_rate` 是至少被抢占一次的请求比例，`violation` 是达标率的补数。预测覆盖、预留覆盖和实际违约不可互换。
- 次要对照均为描述性；主检验仅比较独立开发集选出的 C 与 R，使用八个运行差和 7 自由度，不把同一请求的词间间隔当作独立样本。模拟与实测样本量及计时方式不同。


## 交付复核

[已执行的最小复现命令输出](reproduction.log)记录了归档重算、C 参考比对、Lean 构建和配对判据。[论文检查](paper-qa.json)记录两版 PDF 的 SHA-256、字体、页数、5 个公式、3 张表、1 幅图及 8 条引用的编号。两版共享 BibTeX 输出完全一致。中文及英文各 4 页已用 Poppler 逐页渲染检查。

终审另做同规模独立复测，并保留 CPU 事件、复算结果及模拟一致性摘要。[终审复测说明](review/README.md) · [主张审计](../AUDIT.md)
