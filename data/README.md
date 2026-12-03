# 数据、权重和授权

**Azure 对话长度轨迹。** `azure-source.csv` 是 Microsoft Azure Public Dataset 的完整公开 conversation CSV，共 19,366 个单调时间戳，仅含时间、上下文词元数和生成词元数。文件内日期为 2023-11-16。数据说明页对采集日期的描述与 CSV 不一致，划分一律以文件行序及时间戳为准。原文件按 CC BY 4.0 授权，随附 [许可全文](LICENSE-Azure.txt)。署名 Pratyush Patel、Esha Choukse、Chaojie Zhang、Aashaka Shah、Íñigo Goiri、Saeed Maleki、Ricardo Bianchini，*Splitwise: Efficient Generative LLM Inference Using Phase Splitting*, ISCA 2024。[作者数据说明及版本](https://github.com/Azure/AzurePublicDataset/blob/77ed9f007086c68a9780a2091a1259523fef508d/AzureLLMInferenceDataset2023.md) · [原论文](https://doi.org/10.1109/ISCA59077.2024.00019)

**变换与划分。** Azure 请求使用 `min(80,max(4,ceil(P/32)))` 和 `min(40,max(2,ceil(O/8)))`；时间间隔乘以单一常数以匹配每个目标速率。CPU 的 256 个独立测试轨迹行中有 54 个提示和 25 个输出触及上截断之前的超限条件。模拟对应为 512 行中的 103 个和 54 个。每个种子读取一个连续窗口，窗口零基起点为 `band + 96*(seed%20)`，历史、校准、开发、测试的 band 分别为 0、2200、4800、9500。同一测试种子的短 CPU 窗口是模拟窗口的前缀；不同测试种子窗口不重合。测试容量和各策略重用同一份输入。历史池中的流量类别为轻尾、重尾和 Azure；生成器使用独立于服务时钟的种子。每个输入都是 BOS 加确定性的合成词元。原用户提示、个人信息和任何原始生成文本均非本数据的一部分。公开生成长度作为外部停止信号，请求的总输出长度不在调度视图中。

**校验。** [划分与请求哈希](splits.csv) 给出种子、首末行号、均值、尾部、间隔变异系数及每个划分在 100 请求/秒下的输入哈希。[全测试速率的输入校验和](../results/workload-checksums.csv) 另有各速率的实际到达时刻。二者的哈希字段顺序见对应写出脚本。原始 Azure 文件 SHA-256 为 `2f1e5b666d4e3055fdbba98598ce2ec307767b9064e03e2fa46676dbcc7d0bf8`。

**模型。** Andrej Karpathy 的 Stories260K 来自 tinyllamas 的固定修订 `0bd21da7698eaf29a0d7de3992de8a46ef624add`，模型卡标注 MIT。原始二进制权重 SHA-256 为 `b0a507e7ad0f626624f17112325e66691f9076d622e1d3274d103d00299f2696`。只分发此模型的权重和原作者 MIT 通知，不分发训练文本。原作者实现作为独立正确性对照放在 `validation/upstream`，该目录内含其许可证。Windows 的 `win.c` 使用与 MinGW 一致的 DWORD 参数类型并避免重复定义系统时钟，推理核 `run.c` 原样保留。[模型与许可](https://huggingface.co/karpathy/tinyllamas/tree/0bd21da7698eaf29a0d7de3992de8a46ef624add) · [权重说明](https://huggingface.co/karpathy/tinyllamas/blob/0bd21da7698eaf29a0d7de3992de8a46ef624add/stories260K/readme.md) · [C 参考实现](https://github.com/karpathy/llama2.c/tree/350e04fe35433e6d2941dce5a1f53308f87058eb)

在项目目录运行 `python data/get.py` 可验证两份原始文件；缺失时从固定版本下载。`python src/data_info.py` 重算划分清单并检查公开轨迹跨划分互斥。原始轨迹与其变换保留 CC BY 4.0。合成输入及本项目自行编写代码按根目录 MIT 许可证提供，报告与图表许可见 [LICENSES.md](../LICENSES.md)。

