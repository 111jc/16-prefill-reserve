# 终审复测证据

复测使用单独创建的 CPython 3.13.13 虚拟环境，依赖见 [锁定列表](../../requirements-review.lock)。相同 NumPy 与 OpenBLAS 的二进制摘要核对结果见 [环境记录](environment.json)。原论文的 512 次 CPU 和 2,560 次模拟与复测完全相同规模，全部保留在汇总和比较中。

- [raw-cpu](raw-cpu) 是复测 512 次 CPU 运行的八组压缩日志（每组为一个固定种子）。原始文件并没有重新打包或改写。用 `python validation/review_repeat.py` 从这些日志重算两版稿件复测数值。
- [repeat-paired.csv](repeat-paired.csv)、[repeat-runs.csv](repeat-runs.csv) 和 [repeat-cells.csv](repeat-cells.csv) 用与原测量相同的脚本生成。[repeat-capacity.csv](repeat-capacity.csv) 的 0 表示最低输入网格点也未通过 90% 达标要求。
- [independent.json](independent.json) 从两个会话的所有原记录独立重算。模拟时间线去掉 `run_wall_ms` 和每轮宿主 `decision_us` 后的摘要完全相同。发行包保存一份完整的确定性模拟时间线（[原模拟日志](../raw/sim)），另保留复测模拟的逐运行汇总和原 gzip 摘要。后两项用于区分同一模拟轨迹与每次宿主运行的计时，`repeat-raw-checksums.csv` 保持复测输出目录下的原相对名称。
- [posthoc-profile.json](posthoc-profile.json) 用同一权重、相同测量脚本在复测结束后取得。它从未进入任何正式调参、预测或主要指标。
- [repeat-lean-build.log](repeat-lean-build.log) 和 [repeat-lean-differential.log](repeat-lean-differential.log) 均来自新的文件树和 Lean 构建。作者 FP32 和本地 FP64 的比对用同一固定模型与随机种子。[输出比对](repeat-upstream-audit.json)

