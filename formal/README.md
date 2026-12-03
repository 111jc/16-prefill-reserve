# 当前批次的物理容量

Lean 4.19.0，标准库，无第三方依赖。`lean-toolchain` 和 `lake-manifest.json` 固定版本。执行 `lake build`；`lake env lean Reserve.lean` 可单独输出公理。结果在 [构建记录](../results/lean-build.log) 和 [差分记录](../results/lean-differential.log)。

| Lean 对象或假设 | Python 中对应的量或行为 |
| --- | --- |
| `free`, `capacity`, `used+free=capacity` | 单线程引擎持有快照直至提交。`len(pool.available)` 是实际空闲物理页数，每个页号至多属于一个活动页表。无共享页、异步分配与并发写入。 |
| `decode` | `sum(charge(cached,1,B))`。解码优先；硬需求超出空闲时先回收并重新取快照。 |
| `held`, `decode+held ≤ free` | `choose()` 将预留截断到解码后的空间。无预留时为零。 |
| 有序候选的 `charges` | 依次取已经通过截止时间及其他调度约束的候选，其成本为 `charge(x,c,B)`。有限候选中首个满足物理守卫的候选被取用。块开销可以为零而词元数为正。Lean 只投影页数；候选的时延预测和排序质量没有纳入证明。 |
| `admissible`, `pick`, `pickedFits` | `fits` 的整数布尔守卫与回退到零新增块。`engine.run` 在提交前检查守卫，提交后再次检查实际自由列表减少量恰为 D+A。普通固定预算路径直接截断到可用页的词元数，也执行同一提交核查。 |
| `currentBatch` | 只要页表记账、独占快照和基础解码可行，本批物理占用不超过 K，且留下 H。预测命中、未来页释放、未来抢占、服务公平及吞吐均不由此推出。 |

`pickedFits` 输出依赖 Lean 标准公理 `propext`。`currentBatch` 输出依赖 `propext, Classical.choice, Quot.sound`。没有占位证明或自设公理。一个显式反例用 2 个空块支付本轮 1 个解码块及 1 个预填充块，下一轮再需 1 块便超出原有余量。

`Probe.lean` 枚举空闲块 0–12、解码与保留 0–8、候选最大开销 0–9，各自输出布尔判定和选择。Python 对 10,530 条逐项比较。另用显式词元位置集合计算实际页差，执行 108,800 次守卫边界检查。两种检查及完整构建均包含在根目录的一条复现命令中。

