# 交接说明：ex/pipeline_Zhengyi_CHEN.ipynb 改进清单

## 工作方式
- 一次只做一项，做完停下等用户检查；每次开始新的一项时，提示下一项要做什么。用户也可以指定几项一起做。
- 用中文回复，notebook 保持中文。
- 用 Python 脚本把 notebook 当 JSON 编辑，按 cell id 定位，原样写回：`json.dumps(nb, indent=1, ensure_ascii=False) + "\n"`，`newline="\n"`。改之前先备份到 scratchpad。
- 环境：虚拟环境 D:/AI/data-matching-gpu（site-packages 里有 laya、kev、opendecision、vegaml），16GB GPU。

## 用户已定的决定
- 阈值（初筛 0.40/0.95，复筛 0.50/0.90）和 6.2 的中途真值查看是有意为之，不改。
- 不加简单基线；重点是比较大语言模型和决策模型。
- 两套评分并存（原始 2,606 对 / 归一化 2,392 对），在 7.1 用 `grey_variant` 选用哪个灰区；**默认改为归一化（对数少的 2,392 对）**，跑模型前先比较两种灰区（待做，见下方"待做改动"）。
- 40 对快速抽查放在 dev/quick_check.ipynb，不放进主 notebook。
- Ollama 已经完全去掉。
- 生成式模型的提示词默认用 `criteria`（7.3 的 `generative_prompt`），`short` 可以切换。
- 并发运行不公平，已完全去掉：7.8 只串行（一次一个模型），没有 `schedule_mode` 了；主 notebook 的速度用 7.8 串行实测（8.3 效率表），重复多遍的测速在 dev/quick_check.ipynb。
- 过时、无用、有误的代码和说明直接删，不用保留旧版本。
- 不加一对一约束（第 11 项已取消）：真实匹配中事先不知道两表是否一对一，流程和评估都不能假设这一点。
- **全量重跑放到最后**（用户 2026-11-29 定）：第 8、9、12 项的代码全部改完后，用户再在本机用默认归一化灰区全量跑一次；第 13 项（选最优模型）用那次的结果。在此之前只用 quick_check 的 40 对验证。
- 最终交两个 notebook：主 notebook 是完整工作流；另一个是测试 / 基准工作流（由 dev/quick_check.ipynb 发展而来，40 对抽查 + 速度基准），这样主 notebook 不用每次都跑速度基准。

## 清单状态
1–5 已完成：候选覆盖核验、两套评分、原始概率、去掉 Ollama、加入 Gemma 3 1B（现在共七个模型）。

6. 串行计时改造与速度基准：**已完成，用户已认可**（实现见下方"第 6 项实现"）
7. 用户在本机全量重跑：**原始灰区 2,606 对、criteria 已跑完并保存（2026-11-29 20:21）**，结果见下方"第 7 项结果"。还没问要不要用 short 再跑；默认灰区已改成归一化 2,392 对（待做改动第 2 项），做完其余待做改动后需要再全量跑一次
8. 质量指标：AUC、PR-AUC、阈值 0.5 下的 F1、在一半灰区上选阈值再在另一半上报告的 F1、全判"是"的参照：**已完成，等用户检查**（见下方"第 8 项实现"）
9. 概率分布图与显著性检验（McNemar、bootstrap 置信区间）：**已完成，等用户检查**（见下方"第 9 项实现"）
10. 帕累托图和效率表改用第 6 项的实测值：**用户要求提前做，已完成，等用户检查**（见下方"第 10 项实现"）
11. ~~一对一约束单独成节，补上研究目的说明~~：**用户已取消**（2026-11-29）：真实匹配中事先不知道两表是否一对一，不加这个约束
12. 可选小项：**用户选了地址分消融 + 路径清理，已完成，等用户检查**（见下方"第 12 项实现"）；"每轮真实配对数一列"用户没选，不做；`versions` 变量复用早已做掉。用户已全量重跑（见下方"全量重跑结果"），下一步第 13 项
13. **最后的最后：在可比条件下选出最优模型**：**已实现**（见下方"第 13 项实现"），现在是 8.4。规则：各模型自己的判定（p ≥ 0.5）、灰区 F1 为主、bootstrap F1 差区间含 0 算打平、打平取每对推理最快的；McNemar 只作核对。
14. **同骨干对照 + 第 7 节整体重排**（用户 2026-12-01 要求）：**已实现，用户已整本重跑（2026-12-01 02:01），结论段已按用户要求写进 7.4、7.5、8.5、8.6 说明，等用户检查**（见下方"第 14 项后的整本重跑"）。

## 第 6 项设计（已经向用户讲过）
目标：质量评估（全量灰区，可以并行）和速度基准（子样本，严格串行）分开。并行会污染计时：Qwen 并行时 0.93 秒/对，单独跑约 0.07 秒/对。

- 在 7.9 之后新增 **7.10 速度基准**，参数：`speed_benchmark = True`、`benchmark_size = 300`、`benchmark_repeats = 3`、`benchmark_warmup = 5`。子样本从 review_rows 里等间隔抽取。
- 七个模型一个接一个跑，复用现有 runner：在 phase7-batches 的 `run_batches(name, rows, predict, batch_size=1)` 开头加一个基准钩子（放在 append `prepare_times` 之前）。钩子拿到 (name, rows, predict, 原生 batch)，不写 review_results，结果另出一张表。
- 时间拆成三段：加载（从 runner 开始到进入 run_batches，即 `prepare_started[name]`）、预热、稳定阶段的每对秒数。所有模型都测 batch=1；原生 batch 再测一组（Laya / OpenDecision / Vega 是 8，Qwen / Gemma / Kev 是 1）。每组重复 3 次取中位数。
- 显存：用 `torch.cuda.mem_get_info` 算整卡相对基线的增量，每次重复后采样一次（这样也能算进 Kev 的子进程）。
- 平均输入 token 数：生成式模型用输入长度；OpenDecision 用分词长度；Laya / Vega 读回复里的 `usage["input_tokens"]`（laya/agent.py 约 1678 行）；Kev 读服务回复的 `usage.input_tokens`（kev/predictors.py 第 207 行）。在各 predict 里写进一个旁路 dict。
- Kev 走本地 HTTP 服务（127.0.0.1:8008，`/v1/systemone`），用 GET `/v1/models` 测通信往返开销；把地址提成常量 `KEV_URL`。
- dev/quick_check.ipynb 的 quick-results 会跑 7.8 之后的所有主 cell，所以要让它跳过基准，或者让基准可以关掉。
- 验证：先用假 predictor，再在 jupyter_client 内核里用真实模型跑（子样本调小）。做完就停下，提示下一项是第 7 项。

## 第 6 项实现
- `phase7-inputs`：新增 `input_token_counts = {name: []}`，各 predict 往里追加每对的输入词元数（OpenDecision 记为记录词元 + 2 + 两个选项行的词元）。
- `phase7-batches`：新增全局 `speed_probe = None`；`run_batches` 第一行在它不为 None 时把 (name, rows, predict, batch_size) 交给它并直接返回，不碰 review_results / prepare_times / inference_cost。
- `phase7-kev`：`KEV_URL = "http://127.0.0.1:8008/v1"`，启动命令的 host/port 从它解析。
- `phase7-launch`：运行列表提到模块层，叫 `judge_runners`，`run_judges` 里 `runners = judge_runners`。
- 新 cell `phase7-speed-doc` / `phase7-speed`（7.10，在 `055e6ecc` 之后，不计入各阶段耗时）：按 review_models 顺序逐个调用 `judge_runners[name](benchmark_rows)`，`speed_probe = benchmark_model`，finally 里复位。输出 `speed_table`（每个模型一行：加载 (秒)、预热 (秒)、批 1 (毫秒/对)、原生批大小、原生批 (毫秒/对)、原生批吞吐 (对/秒)、显存增量 (GB)、平均输入词元、本地通信 (毫秒)）和 `speed_repeats`（每遍明细）。基准开始前若 Kev 服务已在运行会打印提示（加载不含服务启动、显存不含其权重）。第 10 项用 `speed_table`。
- 7.2 说明加了一句：并发用时只作参考，速度比较见 7.10。
- dev/quick_check.ipynb：新参数 `BENCHMARK_SIZE = 0`（0 时把 `speed_benchmark = True` 换成 False；正数时替换 `benchmark_size`）。
- dev/real_quick_check.py：参数 `bench=N` 打开基准并打印 `speed_table`，可与 `short` 同用。
- 假 predictor 测试脚本在 scratchpad（会被清掉），检查过：计时与注入的 sleep 一致、主结果不被写入、异常时钩子复位、开关关闭时跳过。
- 显存改用 `nvidia-smi -i GPU-<uuid> --query-gpu=memory.used` 读整卡：本机驱动是 WDDM，`torch.cuda.mem_get_info` 只反映本进程（实测子进程占的 2 GB 它看不到），第一版因此把 Kev 测成 0.00 GB。没有 nvidia-smi 时显存列为 "—"。
- 本机 Qwen 串行实测约 125–155 毫秒/对（独立脚本复核过），不是设计里写的约 0.07 秒。原因之一：transformers 提示没装 `causal_conv1d` 和 `flash-linear-attention`，Qwen3.5 的线性注意力层走 PyTorch 参考实现。
- 真实验证（`real_quick_check.py bench=20`，跑了两次，40 对质量 F1 两次都与参考完全一致）。第二次的基准，毫秒/对（批 1 / 原生批）：Qwen 87 / 87，Gemma 79 / 79，Laya 34 / 13，OpenDecision 44 / 35，Kev 57 / 57（通信往返 1.5 毫秒），Vega-U 95 / 101，Vega Gemma 73 / 75。显存增量 GB：1.58、2.04、2.70、3.18、4.25、1.63、2.10。第一次进程内模型整体慢 1.5–1.7 倍（例如 Qwen 148），Kev 两次一样；同一次内各遍差约 10%，两次之间差得多，第 7 项用 300 对正式跑时留意。两款 Vega 用批 8 不比批 1 快，两次都这样。

## 第 10 项实现（用户认可第 6 项后要求一起做：并发计时不准的东西全部替换，旧帕累托图关掉，做公平对比）
- 删掉并发计时的记账：`prepare_started`、`prepare_times`、`inference_cost` 和 `run_batches` 里每对用时的 finally 都去掉了；7.9 不再显示"推理效率与模型规模"表，7.9 说明里的计时句子和参数规模折叠说明也移走。
- `model_specs` 移到 7.10，`speed_table` 现在直接 join 了参数量 / 参数精度 / 估算权重占用；参数规模折叠说明移到 7.10 说明末尾（顺手把"Qwen 和 Vega"改成"Qwen、Gemma 和两款 Vega"）。
- 旧帕累托图 `055e6ecc` 删掉，新 cell `phase7-pareto` 放在 `phase7-speed` 之后：纵轴 7.9 的灰区 F1，横轴 7.10 实测毫秒/对（横轴从 0 开始），横线是各遍最快到最慢。`pareto_batch = 1`（默认，七个模型都逐对，条件相同）或 `"native"`。没跑基准时打印提示不画图。
- 配色按 dataviz 规范改了：原来 teal/slate 两色色盲检查不过（ΔE 4.0），现在前沿为 teal 圆点、其他为灰色菱形，文字用墨色不用系列色；标注只写模型名，依次试四个方向避开其他标注、点和图例。
- dev/real_quick_check.py 的汇总不再打印 `efficiency`。
- 真实验证（`bench=20`）：全程无报错，40 对 F1 仍与参考完全一致，图正常画出。这次基准更快（Qwen 69、Gemma 54、Laya 27 / 10、OpenDecision 41 / 27、Kev 38、Vega-U 74 / 73、Vega Gemma 59 / 57 毫秒/对）。三次测试里 Qwen 分别是 148、87、69：绝对值在本机两次运行之间能差两倍，快慢顺序一直不变。第 7 项正式跑时建议关掉其他占 GPU 的程序。

## 全量重跑结果（归一化灰区 2,392 对：真 1,220 / 非 1,172，criteria，2026-11-30 01:06 保存）
- 全部代码改完后用户在本机重跑，整本 notebook 按顺序执行、无报错、七个模型 0 失败。全程 17 分 5 秒，其中 7.8 串行 16 分 31 秒。保存的版本里第 12 项的改动都在。
- 灰区 F1 @0.5（精确率 / 召回率）：Kev 91.70（100 / 84.67），Qwen 83.48（100 / 71.64），Vega Gemma 75.05（60.07 / 100），OpenDecision 74.23（100 / 59.02），Vega-U 69.17（100 / 52.87），Gemma 67.55（= 全判"是"），Laya 33.79（100 / 20.33）。全流程 F1：Kev 98.09，Qwen 96.42，OpenDecision 94.74，Vega-U 93.90，Vega Gemma 92.50，Gemma 89.51，Laya 89.23。
- 五个模型精确率 100%，错误全是漏判，说明 0.5 对它们偏严。AUC / PR-AUC：Qwen 0.9991 / 0.9989，OpenDecision 0.9987 / 0.9989，Kev 0.9986 / 0.9988（PR-AUC 区间基本重合），Vega Gemma 0.9957 / 0.9967，Vega-U 0.9873 / 0.99，Laya 0.8088 / 0.8671，Gemma 0.38 / 0.459。在一半灰区上选的阈值：Qwen 0.234、OpenDecision 0.235、Kev 0.392、Vega-U 0.371、Vega Gemma 0.608、Laya 0.257；另一半上的 F1：Kev 98.85，Qwen 98.45，OpenDecision 98.44，Vega Gemma 97.67，Vega-U 94.99，Laya 74.11。
- Gemma 3 1B 在 criteria 提示下几乎所有候选 p 都落在 0.95–1.0，AUC 0.38 只是饱和值之间的微小差别，不是有效排序。Laya 加载时的"温度参数无效"警告只涉及 `choice:11+`（11 个以上选项的选择题，0.10 被夹到 0.5）；我们的是非题用 `noul:2` = 1.98，正常，所以 Laya 差与这条警告无关（2026-12-01 核对 rl_agent_config.json）。
- 显著性：bootstrap 下其他六个模型与 Kev 的 F1 差区间都不含 0（Qwen −8.22，区间 −9.70 – −6.75）；McNemar 21 对全部显著（Qwen 对 Kev：23 对 182）。40 对时两种检验结论冲突的问题在全量上不存在，F1 @0.5 下 Kev 第一两种检验一致。
- 7.8 每对推理毫秒：Laya 11.2（批 8），OpenDecision 32.3（批 8），Kev 44.4，Gemma 53.5，Vega Gemma 69.3（批 8），Qwen 70.5，Vega-U 110.1（批 8）。和之前 300 对基准相比，大多相差 10% 以内，但 Vega-U（72.4）慢约一半、Vega Gemma（58.2）慢约两成，单遍有波动；Qwen 和 Vega Gemma 的先后在误差内。加载：Kev 28.0 秒（含服务启动），OpenDecision 12.7 秒，其余 1–4 秒。
- 第 13 项要和用户定的关键问题：统一阈值 0.5（不需要标注，就是流程实际用的规则）下 Kev 明显最好；如果允许用标注数据给每个模型选阈值，Kev / Qwen / OpenDecision 质量基本打平，再比速度就是 OpenDecision 最快。另外 short 提示词从没在全量上跑过（40 对上 Qwen 从 88.89 升到 97.44），选提示词和选阈值一样，都是在测试数据上调参。
- 阈值是否合理（2026-11-30 和用户讨论，用户还没定方案）：用户认为用 FEBRL4 的真值选阈值再在 FEBRL4 上报告，相当于拿测试集调参，不能作主结论；如果阈值是模型自身的特性则可以接受，也可以考虑 choice。核对过各库源码：两选项时各模型自己的判定都是取概率大的选项，等价于 p ≥ 0.5（Laya `evals.py` 按 `noul >= 0.5` 计分；Kev `api.py` choice 取 argmax，noul 是 ["no","yes"] 中 yes 的概率；OpenDecision `engine.py` 的 `best`/`selected` 是 policy 的 argmax，文档说 `value` 才是给阈值用的；Qwen/Gemma 读 true/false 两个词元的 softmax，与贪心生成一致）。所以现在的 0.5 就是各模型自己的判定。改成 choice 题型只换了模型看到的题目格式（Laya/Vega 的题型是模型输入，选项文字也不同），不会绕开阈值；看完结果再挑格式又成了在测试集上调参。向用户提的方案：主结论用模型自己的判定（Kev）；补充不用阈值的 AUC / PR-AUC；补充不看真值、只看各模型自己 p 分布的无标注阈值（如 Otsu）；按一半真值选的阈值改作"有标注时的上限"；另一份数据集上定阈值再搬到 FEBRL4、choice 题型对照都列为可选。

## 第 7 项结果（原始灰区 2,606 对，真匹配 1,812，criteria，7.8 串行）
- 灰区 F1：Qwen 82.98（精确率 100、召回 70.92），Gemma 82.03（全判"是"，P(true) 恒为 1.0），Laya 37.92，OpenDecision 71.72，Kev 93.35，Vega-U 76.52，Vega Gemma 86.76（召回 100，误配 553）。全流程 F1：94.44 / 92.64 / 83.88 / 91.32 / 97.69 / 92.60 / 94.76。
- 7.8 每个模型实耗（秒，含加载）：Qwen 498.5，Gemma 376.4，Laya 37.3，OpenDecision 102.9，Kev 154.8，Vega-U 492.0，Vega Gemma 152.7；本轮 1814.52 秒，全部阶段合计 1837.37 秒。
- 7.10 基准（300 对 × 3 遍，毫秒/对，批 1 / 原生批）：Qwen 68.5，Gemma 53.4，Laya 26.4 / 9.8，OpenDecision 41.4 / 29.6，Kev 45.4，Vega-U 74.0 / 72.4，Vega Gemma 57.3 / 58.2。显存增量 GB：1.62、2.12、2.73、3.99、4.17、1.80、2.15。各遍基本一致，个别离群（OpenDecision 第 3 遍 100.8，Vega-U 第 1 遍 157.3），中位数不受影响。
- **注意**：7.8 换算成每对后，Qwen 191、Gemma 144、Vega-U 189 毫秒/对，是基准的 2.5–2.8 倍；其余模型和基准对得上。Qwen 刚开始那几分钟和 Claude 当时跑的真实模型测试重叠（Claude 的问题，以后用户运行时不要跑任何 GPU 测试），但 Gemma、Vega-U 的慢不能用这个解释：Qwen3.5 系和 Gemma 在本机会出现整段变慢的阶段，之前几次测试也见过。所以"直接用 7.8 实测时间"做效率表和帕累托图前，要和用户说清：单遍实测没有重复，容易受这种整段变慢影响；基准的中位数更稳。**用户已定**：主 notebook 用 7.8 串行实测的时间（不再估计），显示总秒数 + 换算后的几小时几分几秒；稳定的中位数测速在 quick_check 里看。建议在主 notebook 效率表下注一句：单遍实测会受整段变慢影响，细的测速见 quick_check。

## 待做改动（用户已同意，等用户本机这次运行结束、在 VS Code 保存后再改 notebook）
用户正在运行的那次用的是原始灰区 2,606 对，输出要保留。改完提醒用户在 VS Code 里重新打开文件。
1. 新增 **6.3 两种灰区比较**（第 7 节之前，不重排第 7 节编号；stage_names 要加一个阶段名）：**已完成，等用户检查**（见下方"6.3 实现"）
   - 概况表，每种算法一行：灰区对数、其中真实配对 / 非匹配、前两阶段暂判匹配（及其中误配）、漏进暂判不匹配的真实配对、灰区全判对时的全流程召回上限。
   - 交叉表：行 = 原始判定，列 = 归一化判定（暂判不匹配 / 待复核 / 暂判匹配），格子写"对数（真实配对数）"。
   - 真值相关数字跟随 6.2 的 `show_interim_check`，关掉时只显示对数。
2. 7.1 `grey_variant` 默认改成 `"renormalized"`，第 7 节开头和 7.1 说明写清两批对数和默认值。quick_check 跟随主 notebook；40 对参考 F1 是原始灰区上的，换默认后会变，要重新记一次。**已完成，等用户检查**：`phase7-inputs` 默认改为 `renormalized`（注释里它排在前面并标"默认"）；第 7 节开头写"默认用归一化灰区 2,392 对，也可换成原始灰区 2,606 对"；7.1 说明写两批对数、默认值，以及"默认用对数较少的归一化灰区，两种灰区的比较见 6.3"。quick_check 的 `GREY_VARIANT = None` 本来就沿用主 notebook，代码不用改。CPU 上跑到 7.2 无报错（"当前灰区：归一化…2,392 对"）；新参考 F1 见文末。主 notebook 里 7.1、7.8、7.9、7.10 保存的输出仍是原始灰区那次的，要等下一次全量重跑才会换掉。
3. **所有时间都显示秒数 + 换算**（"X 小时 Y 分 Z 秒"，不足一小时不写小时，不足一分钟不写分钟）：在 stage-timing 单元格加换算函数；7.8 进度表加换算列和"本轮实耗"换算；7.9 各阶段耗时表加换算列，最后一行同时给总秒数和换算；7.10 基准结束提示、加载、预热列加换算。毫秒/对、本地通信毫秒、图横轴是速率，不换算。**已完成，等用户检查**：
   - `stage-timing` 新增 `format_duration(seconds)`（并 `import math`）：精确到 0.1 秒，先整体四舍五入再拆，所以 59.96 → "1 分 0.0 秒"、3605 → "1 小时 0 分 5.0 秒"（只省略开头的单位）；NaN / None → "—"。
   - 7.8：进度表在"已用秒数"后加"已用时间"列；结尾改为"本轮实耗 X 秒（换算），含模型准备与释放。"
   - 7.9：各阶段耗时表加"耗时"列（合计行也有）；最后一句改为"累计执行时间 X 秒（换算）。"；7.9 说明加了"同时给出秒数和换算成时分秒的写法（精确到 0.1 秒）"。
   - 7.10：结束提示加换算；显示表在"加载 (秒)""预热 (秒)"后各插一列"加载""预热"（只加在显示用的 `shown`，`speed_table` 仍全是数值，帕累托图照常用）；7.10 说明加一句。第 5 项搬家时这些一起搬。
   - 验证：单元测试 12 个边界值；CPU 内核里用假模型跑 7.8 → 7.9 → 7.10 → 帕累托图，全程无报错（假 Kev 服务用本地小 HTTP 服务代替）。只改显示，没有跑真实模型。
4. ~~7.10 加"全量灰区估计用时"~~：用户说不用估计，7.8 已经串行跑完全量，直接用实测。
5. **速度基准移出主 notebook**（7.10 的 `phase7-speed-doc` / `phase7-speed` 和 `run_batches` 的 `speed_probe` 钩子用法搬到测试 / 基准 notebook）。主 notebook 改为记录 7.8 串行全量运行中每个模型的实测加载和推理用时（串行下是公平的），7.9 显示效率表（实测加载 / 推理 / 合计，秒数 + 换算，加模型规模）和帕累托图（横轴为 7.8 实测每对推理用时，注明 Laya、OpenDecision、两款 Vega 批大小 8，其余逐对）。批大小 1 的同条件对比、预热、显存、词元、Kev 通信留在基准 notebook。**用户已定：速度基准放进 dev/quick_check.ipynb**（不新建、不改名），它就是要交的第二个 notebook：40 对抽查 + 速度基准，代码写在 quick_check 自己的单元格里，主 notebook 只保留 `speed_probe` 钩子。quick_check 现在"只读主 notebook 代码、不写文件"的说明和参数（`BENCHMARK_SIZE` 等）要相应改写，dev/real_quick_check.py 同步。**已完成，等用户检查**（见下方"第 5 项实现"）

## 第 9 项实现（概率分布与显著性检验）
- 7.9 顺序现在是：质量表 → 概率指标（第 8 项）→ **概率分布**（`phase7-distribution-doc` / `phase7-distribution`）→ **显著性检验**（`phase7-significance-doc` / `phase7-significance`）→ 效率表与帕累托图 → 各阶段耗时。新单元格都在 measure_stage 8 内。
- 概率分布图：2 × 4 小图（第 8 格放图例），每个模型一格，镜像直方图：横轴 p、每格 0.05，真实配对在横线上方、非匹配在下方，纵轴为该类占比、各格共用同一纵轴（Gemma 全在 1.0 那一格，会顶到 100%），竖虚线为 0.5，小图标题带 AUC（取 `ranking_table`）。颜色用 dataviz 参考调色板分类色第 1、2 位（#2a78d6 / #eb6834），validate_palette.js 浅色全部通过（CVD ΔE 24.7）。每格都显示 x 刻度（右上那格下面没有小图，共享 x 轴会把它的刻度藏掉）。
- McNemar：21 组两两比较，A 对 B 错 / A 错 B 对 / 准确率差 / 双侧精确 p（`math.comb` 求二项尾，不加 scipy 依赖）/ Holm 校正 p / 显著，`mcnemar_table`。和 scipy.stats.binomtest 对过，差为 0；Holm 手算核对过（没装 statsmodels）。
- Bootstrap：`bootstrap_rounds = 2000`、`bootstrap_seed = 0`、`significance_level = 0.05`。整行重抽灰区候选，各模型共用同一批重抽，算 F1 和 PR-AUC 的分位数区间，以及各模型与灰区 F1 最高模型之差的配对区间（不含 0 记为显著），`bootstrap_table`。F1 区间和逐次循环的结果一致，PR-AUC 与 `ranking_table` 一致。全量 2,392 对规模的合成数据上整个单元格 3.2 秒。
- 验证：上一项存下的真实 40 对离线跑三个单元格；CPU 假模型按 quick_check 跑完全流程无报错，两张图都出图。这次没再占 GPU。
- **第 13 项要注意**：40 对里 Kev 全对，bootstrap 区间退化成 100–100，其他模型与它之差的区间因此偏窄，全都"显著"；而 McNemar 只看判定不同的那几对，Qwen 对 Kev 只有 4 对不同，p = 0.125（校正后 0.875）不显著。两者比较的东西也不同（McNemar 是准确率，bootstrap 是 F1）。全量灰区上不太会有模型全对，但选模型时要先和用户定好以哪个检验为准（初步建议：以 F1 差的 bootstrap 区间为主，McNemar 作辅助）。
- dev/real_quick_check.py 汇总多打印 `mcnemar_table`、`bootstrap_table`。

## 第 8 项实现（质量指标）
- 新 cell `phase7-ranking-doc`（"#### 概率指标与阈值"，列口径表）/ `phase7-ranking`，放在 `phase7-results` 之后、效率表之前，measure_stage 8 内。输出 `ranking_table`：AUC、PR-AUC、F1 @0.5 (%)、选出的阈值、报告半 F1 @0.5 (%)、报告半 F1 @选出阈值 (%)，最后一行"全判“是”（参照）"（AUC 0.5、PR-AUC = 真实配对占比，选出的阈值为"—"）。
- AUC（Mann–Whitney，并列取平均秩）和 PR-AUC（平均精确率，并列得分一起放入）用 numpy 写，没有加回 scikit-learn 依赖；和 sklearn 1.9.1 的 roc_auc_score / average_precision_score / f1_score 对过 399 组随机数据（含大量并列和常数得分），差在 1e-14 以内。
- 分半：按真实标签分层随机分两半，`threshold_split_seed = 0`。选阈值：候选为 0.5、最低得分（全判"是"）和相邻两个不同得分的中点，取 F1 最高，F1 相同取最接近 0.5 的。**第一版候选只用出现过的得分**，真实 40 对里 Kev 因此选到 0.5548（选阈值那一半里最低的真实配对），报告半从 100 掉到 82.35，已改掉；单元测试确认新规则的 F1 等于穷举最优、0.5 已最优时一定保留 0.5。
- 选出的阈值只作诊断，第 7 节判定和全流程指标仍统一按 0.5。
- 真实 40 对（criteria，真 20 / 非 20，每半 10 / 10）：AUC / PR-AUC / 选出阈值 / 报告半 F1 @0.5 → @选出阈值：Qwen 1.000 / 1.000 / 0.50 / 75.0 → 75.0（AUC 为 1 但 4 对 p < 0.5 的真实配对都落在报告半），Gemma 0.500 / 0.500 / 0.50 / 66.7 → 66.7，Laya 0.823 / 0.867 / 0.236 / 46.2 → 72.7，OpenDecision 0.995 / 0.996 / 0.255 / 57.1 → 94.7，Kev 1.000 / 1.000 / 0.50 / 100 → 100，Vega-U 0.993 / 0.993 / 0.371 / 75.0 → 95.2，Vega Gemma 0.993 / 0.994 / 0.616 / 76.9 → 94.7；全判"是" F1 66.67。40 对太少，只看是否合理，正式数字等全量重跑。
- dev/real_quick_check.py：汇总多打印 `ranking_table`；新参数 `dump=PATH` 把抽样的概率、判断和真值存成 pickle（列为 ("概率", 模型)、("判断", 模型)、真实配对）。本次 40 对 criteria 存在 scratchpad 的 sample40_criteria.pkl（会被清掉，没了就重跑）。

## 第 5 项实现（待做改动：速度基准搬进 quick_check）
- 主 notebook 删掉 `phase7-speed-doc`、`phase7-speed`、`phase7-pareto`。`run_batches` 的 `speed_probe` 钩子保留；`KEV_URL`、`judge_runners`、`input_token_counts` 的注释改成指向速度基准（dev/quick_check.ipynb）。
- 计时：`phase7-inputs` 新增 `judge_timings = {}`（和 review_results 一起在 7.1 重置）。`run_judges` 的 execute 记"启动""结束"时刻（结束就是进度表的 ends，所以合计 = 进度表的已用秒数）；`run_batches` 在非基准路径记"推理开始""推理结束"、"推理对数"、"批大小"（try/finally）。每个 runner 只调一次 run_batches（已核对），Kev 服务每次运行后都会关掉，所以加载含服务启动。
- 7.9 现在是：`phase7-results-doc` / `phase7-results`（质量表和前 10 对概率；"速度见 7.10"一句和各阶段耗时段落移走）→ 新 `phase7-efficiency-doc`（"#### 效率与模型规模"：列口径表、单遍实测会受机器负载影响一句、指向 quick_check、帕累托图说明、各阶段耗时段落、参数规模折叠说明，折叠里"实测见显存增量列"改为"实测显存增量见速度基准 Notebook"）→ 新 `phase7-efficiency`（measure_stage 8 内：`model_specs`、`efficiency_table`，显示加载 / 推理 / 合计各带换算列、每对推理 (毫秒)、批大小、模型规模；推理对数不等于范围时打印"用时来自补算"提示；然后帕累托图，横轴 7.8 每对推理用时，无误差线，批大小 > 1 的模型标注写"（批 8）"）→ 新 `phase7-stage-times`（各阶段耗时表，从 phase7-results 尾部移来，用户那次运行的旧输出也一起移过来了）。7.8 说明加了一句"加载和推理用时供 7.9 效率表使用"。
- `pareto_batch` 参数没有了（7.8 只有各模型自己的批大小）。
- quick_check：标题改成"灰区快速检查与速度基准"，说明重写；参数 `SAMPLE_SIZE = 40`、`GREY_VARIANT`、`BENCHMARK_SIZE = 300`（0 跳过）、`BENCHMARK_REPEATS = 3`、`BENCHMARK_WARMUP = 5`；quick-results 直接跑主 notebook 启动推理之后的全部单元格（不再打补丁）；新 `quick-speed-doc` / `quick-speed`（"## 4. 速度基准"），代码就是原 7.10 的，参数换成大写常量，去掉 model_specs 合并（模型规模在主 notebook 7.9），标题行带灰区名。**默认会跑 300 对基准**（它是交付的基准 notebook）。
- dev/real_quick_check.py：默认把 `BENCHMARK_SIZE = 300` 换成 0，`bench=N` 换成 N；汇总多打印 `efficiency_table`。
- 验证：CPU 假模型按 quick_check 原样跑完（30 对 + 12 对基准）：合计 − 加载 − 推理 = 注入的 0.1 秒释放、加载 = 注入的 0.3 秒、批大小与推理对数正确，基准跑完 `speed_probe` 复位、`judge_timings` 没被基准改动；人为标 3 对 Kev 失败后补算，效率表出现补算提示。真实模型 `real_quick_check.py bench=20` 无报错，40 对 F1 与新参考完全一致。这次机器在慢的阶段（quick-load 63 秒；基准批 1 毫秒/对：Qwen 148、Gemma 106、Laya 54 / 14、OpenDecision 82 / 36、Kev 56、Vega-U 150 / 151、Vega Gemma 119 / 112），7.8 的 40 对效率表里加载占大头（Kev 25 秒）。
- 主 notebook 的 7.9 效率表和图要等全量重跑才有输出（用户那次运行没有 judge_timings）。

## 6.3 实现（待做改动第 1 项）
- 新 cell `grey-compare-doc` / `grey-compare`，插在 `68b7621b`（6.2）之后；`stage_names` 加 "6.3 两种灰区比较"；6.1 说明加了一句"6.3 节比较两种灰区"。
- 概况表 `grey_overview`：灰区对数、灰区真实配对、灰区非匹配、灰区真实配对占比 (%)、前两阶段暂判匹配、其中误配、漏进暂判不匹配的真实配对、全流程召回上限 (%)（分母为全部 5,000 对真实配对）。占比一列是额外加的：两种灰区占比不同，灰区 F1 不宜跨灰区直接比较（说明里写了），第 13 项要用。交叉表 `grey_crosstab` 带"合计"行列。`show_interim_check = False` 时概况表只剩灰区对数和暂判匹配，交叉表只写对数。
- 结果：原始灰区 2,606 对（真 1,812 / 非 794，69.53%），归一化 2,392 对（真 1,220 / 非 1,172，51.00%）。两种算法暂判匹配都没有误配（3,188 / 3,780），暂判不匹配里都没有真实配对，召回上限都是 100%。交叉表：两种灰区共有 2,014 对（含全部 1,220 对归一化灰区真实配对）；原始灰区的 592 对真实配对在归一化下直接暂判匹配；原始暂判不匹配的 378 对（全是非匹配）在归一化下进了灰区。
- 验证：在 CPU 内核里跑主 notebook 第 0–6.3 节（`CUDA_VISIBLE_DEVICES=-1`，不碰 GPU），开关两种情况都无报错，数字与 6.2 汇总表一致；开着真值那次的输出写进了 `grey-compare`（execution_count 为空），其余单元格输出没动。注意：在 Windows 上设 `CUDA_VISIBLE_DEVICES=""` 会让 0.1 报 "Invalid device id"（is_available 为真、设备数为 0），要隐藏 GPU 用 `-1`。

## 第 14 项后的整本重跑（2026-12-01 02:01 保存，归一化灰区 2,392 对，criteria）
- 整本按顺序执行、无报错、七个模型 0 失败。全程 13 分 40.6 秒，其中 7.8 串行 13 分 13.6 秒（上次 16 分 31 秒，这次机器没有变慢的阶段）。质量数字与 2026-11-30 那次完全相同。
- 8.3 每对推理毫秒：Laya 9.8（批 8）、OpenDecision 28.0（批 8）、Kev 36.8、Vega Gemma 49.7（批 8）、Gemma 51.3、Vega-U 65.5（批 8）、Qwen 66.1。Vega-U 这次和 Qwen 相近（上次 110.1 是变慢阶段），和 quick_check 基准一致。Kev 加载 41.7 秒（含服务启动）。
- 之后用户重跑 dev/quick_check.ipynb（2026-12-01 02:40 保存）：40 对 F1 与参考完全一致（Qwen 88.89、Gemma 66.67、Laya 33.33、OpenDecision 62.07、Kev 100、Vega-U 70.97、Vega Gemma 75.47），全程 80.6 秒。300 对基准（毫秒/对，批 1 / 原生批）：Qwen 67.0，Gemma 51.6，Laya 24.4 / 9.9，OpenDecision 36.4 / 28.2，Kev 37.3，Vega-U 69.3 / 67.6，Vega Gemma 56.2 / 56.2；显存增量 GB：1.72、2.07、2.77、3.57、4.26、1.70、2.19；Kev 本地通信 1.07 毫秒。比 11-29 的基准整体快一些、和 7.8 更接近（Kev 对 Qwen 从 1.5 倍变成 1.8 倍）；两款 Vega 用批 8 仍不比批 1 快。
- 8.4：Kev 最优，F1 91.70%（90.54 – 92.87），第二名 Qwen 差 −8.22（−9.70 – −6.75），McNemar 校正 p = 4.9e-31，两种检验一致。
- 8.5：无标注阈值 Qwen 0.363、OpenDecision 0.365、Kev 0.441、Vega-U 0.422、Vega Gemma 0.657、Laya 0.346、Gemma 1.0（无意义）；F1 @无标注阈值 Kev 97.44、Qwen 94.83、Vega Gemma 93.36、OpenDecision 90.97、Vega-U 90.60、Laya 65.57、Gemma 52.81。AUC 最高 Qwen 0.9991，Kev 0.9986。PR-AUC 区间：Qwen 0.9984 – 0.9994、OpenDecision 0.9981 – 0.9995、Kev 0.9979 – 0.9995。
- 8.6：Qwen 组 Kev F1 +8.22（6.75 – 9.70）、速度 1.80 倍 → "F1 更高、更快"；Vega-U −14.31（−16.70 – −12.08）、1.01 倍 → "F1 更低、速度相近"。Gemma 组 Vega Gemma +7.50（6.76 – 8.28）、1.03 倍 → "F1 更高、速度相近"，AUC 0.38 → 0.9957，但精确率 60.07%。编码器对 Qwen：OpenDecision −9.25（−11.39 – −7.29）、2.36 倍 → "F1 更低、更快"；Laya −49.69、6.73 倍，F1 不高于全判"是"。帕累托前沿：Laya、OpenDecision、Kev。图排版正常，无压线。
- 用户问 Laya 差是否因为"简陋、没微调"：不是基座，`typed-decisions` 是 ModernBERT-large（421M）在基础英文版上用 RLCD 微调的，但只针对发票、安全事件、客服、agent 运行记录四类流程；OpenDecision-Large 是 DeBERTa-v3-large cross-encoder（434M），训练数据主要是 OpenAI 模型标注的决策 + NLI 等公开数据。两者都是 encoder-only，归一类。Laya AUC 0.81、有标注上限也只有 74.11，是真的分不开；输入没有截断。
- 用户要求写明"Laya 为什么差、OpenDecision 还可以、编码器这类决策模型有潜力"：已写入（只改 markdown，代码和输出没动）。第 7 节模型表两行写上骨干；7.4、7.5 说明加了骨干、参数和训练数据；8.5 说明末尾加"按当前数据"一段（三个 AUC 相近、F1 @0.5 差在判定点、无标注阈值后的 F1）；8.6 说明给编码器下了定义（encoder-only，一次读完输入直接打分），末尾加"按当前数据"结论：两组同骨干、编码器一组（OpenDecision 区分能力相当、差在判定点，Laya 原因最可能在权重的训练领域，Laya 代表不了编码器一类，"从 OpenDecision 看编码器这类决策模型很有潜力"，要靠校准判定点 / 本领域微调兑现）、帕累托前沿、适用范围。

- 用户 2026-12-01 又提两点（已改，只动 markdown 和 8.6 输出顺序，不用重跑）：(1) 结论不该放在图表之前：6.3、8.5、8.6 的"按当前数据"结论段移到各自输出之后，新 markdown cell `grey-compare-conclusion`（grey-compare 后）、`ranking-conclusion`（phase7-distribution 后）、`backbone-compare-conclusion`（backbone-compare 后）；8.6 代码改为先画图、再打印表和前沿一句，保存的输出按新顺序重排（图在前），说明也改为"先看图……图下的表逐个列出数字"。quick_check 只跑 code cell，不受影响。(2) 用户认为结论太保守，要就这批数据直说：8.6 结论改为开头直接写"在这批数据上，决策模型优于直接生成的大模型，质量和成本两方面都是"，依据：Kev 比最好的大模型 Qwen F1 高 8.22（区间 6.75 – 9.70，McNemar 也显著）且快 1.8 倍、同时胜过两个大模型；帕累托前沿上全是决策模型；两组同骨干里最好的决策版本都超过直接生成；编码器段保留（OpenDecision 有潜力，Laya 原因在权重领域）。反例（Vega-U −14.31、Laya 不如全判"是"）作为事实一句写在最后，适用范围压成一句。 之后按用户要求在反例段前补一段：速度基准（quick_check，300 对、逐对、3 遍中位数）也印证速度结论，6af74bf 提交时用的是 2026-11-29 的旧基准。用户 2026-12-01 重跑 quick_check 后换成新数字（Kev 37.3 / Qwen 67.0，快 1.8 倍，和 7.8 一致；Vega-U 69.3、Vega Gemma 56.2 与 67.0、51.6 相差不到 10%；OpenDecision 36.4，批 8 为 28.2），并补一句：成本只算用时，按整张显卡的显存增量 Kev 最多（4.26 GB，含本地服务进程），Qwen 1.72 GB。8.6 的图和表仍用 7.8 实测、不用改：换成基准的批 1 或原生批数字，结论列和帕累托前沿（Laya、OpenDecision、Kev）都不变，只是 Vega Gemma 从比 Gemma 略快变成略慢（仍在 10% 内）。主 notebook 不用重跑。

## 第 14 项实现（第 8、9 节重排 + 8.6 同骨干对照，2026-12-01）
- 用户的问题："决策模型是否优于普通大模型"。不能笼统地说（按 0.5 只有 Kev 超过 Qwen；AUC 最高的是 Qwen；有标注上限 Kev / Qwen / OpenDecision 打平）。用户要的比法：同一骨干下直接生成 / 决策头 / 决策引擎，看聪明程度（F1）和成本（速度）；Laya、OpenDecision 是编码器、没有直接生成版本，单列一组，以直接生成中 F1 最高的模型为基线。
- 重排原因：第 7 节混了不看真值的推理（7.1–7.8）和要用真值的核验（原 7.9–7.10），计时里早就叫"8. 真值核验与汇总"却没有第 8 节标题；原 7.9 一节塞了五块（含效率）；显著性排在阈值、分布两块解释之后；各阶段耗时表在 7.10 后、说明却在 7.9 效率说明里；帕累托图和同骨干图会重复。
- 现在的结构：第 7 节 7.1–7.8 不变（七个模型顺序不变，改了要重跑模型）。**## 8. 真值核验与模型比较**：8.1 匹配效果（`phase7-results`）→ 8.2 显著性检验（`phase7-significance`）→ 8.3 效率与模型规模（`phase7-efficiency`，只剩效率表）→ 8.4 选出最优模型（`phase7-selection`）→ 8.5 判定边界：概率指标、阈值与分布（`phase7-ranking` + `phase7-distribution`）→ 8.6 同骨干对照（新 `backbone-compare-doc` / `backbone-compare`）。**## 9. 各阶段耗时**（新 `stage-times-doc` + `phase7-stage-times`，去掉了代码里的 `<h4>` 标题）。cell id 没改名。
- 计时阶段名 "8. 真值核验与汇总" 全部改为 "8. 真值核验与模型比较"（stage_names 和各 measure_stage）。
- 8.2：bootstrap 只算 F1（去掉 PR-AUC，`average_precision` 不再在 8.2 用）；`draws`、`quantiles` 留作全局，8.5、8.6 复用同一批重抽。
- 8.4：`selection_table` 去掉 AUC、PR-AUC、F1 @无标注阈值三列和"补充"一句，只留规则用到的列；说明里那段补充改成指向 8.5、8.6。
- 8.5：`ranking_table` 加 "PR-AUC 95% 区间"（用 8.2 的 `draws`）；表下一句写 AUC 最高的模型和无标注阈值下 F1 最高的模型（和 8.4 的 `chosen_model` 比较）。说明开头写明"区分能力相近而 F1 @0.5 差很多时，差距在判定点"。
- 8.6：`speed_tolerance = 0.10`、`backbone_groups`（Qwen3.5-0.8B：Qwen / Kev 决策头 / Vega-U 决策引擎；Gemma 3 1B：Gemma / Vega Gemma 决策引擎；编码器：OpenDecision / Laya），与 review_models 不一致时报错。基线：组内直接生成的模型；编码器组用 `best_direct`（直接生成中 observed_f1 最高的）。`backbone_table`（两级索引 骨干 × 模型）：判定方式、参数量、批大小、每对推理、速度（基线 = 1，基线用时 / 该模型用时）、F1 @0.5、对照、F1 差及配对 bootstrap 区间、AUC、结论（"F1 更高/更低/相当" + "更快/更慢/速度相近"，F1 不高于全判"是"时注明）。表下一句列帕累托前沿上的模型。图：横轴 7.8 每对推理、纵轴灰区 F1，颜色 + 点形按判定方式（直接生成 #2a78d6 圆、决策头 #eb6834 方、决策引擎 #1baf7a 菱形、编码器灰 #898781 三角；前三色 validate_palette.js 全两两比较通过，aqua 对比度 < 3:1，靠直接标注和表补救），箭头从直接生成指向同骨干的决策版本，阶梯线是帕累托前沿（前沿上的标注加粗），虚线是全判"是"的 F1。原 8.3 的帕累托图代码搬到这里，标注避让多了箭头上的采样点。
- 其他文字：第 7 节开头"两组同骨干对照"一句指向 8.6；7.2 说明补了共用函数那一格；`phase7-inputs` 注释和 7.8 说明里的"7.9 效率表"改为 8.3。quick_check 的 quick-results 注释、quick-speed-doc 的"7.9 的效率表"改了；`real_quick_check.py` 汇总多打印 `backbone_table`。
- 上次全量结果套进 8.6 的预期（待整本重跑确认）：Qwen 组 Kev F1 +8.22、快约 1.6 倍（两项都更好），Vega-U F1 −14.31、7.8 单遍慢约 1.6 倍（quick_check 基准里和 Qwen 差不多）；Gemma 组 Vega Gemma F1 +7.50、慢约 1.3 倍，AUC 0.38 → 0.996；编码器 OpenDecision 比 Qwen 快约 2.2 倍、F1 −9.25、AUC 相当，Laya 快约 6 倍但 F1 33.79 不高于全判"是"（67.55）。帕累托前沿：Laya、OpenDecision、Kev。
- 验证（只用 CPU，`CUDA_VISIBLE_DEVICES=-1`，解释器要用 D:/AI/data-matching-gpu/Scripts/python.exe，系统 Python 缺依赖）：`restructure_fake.py`（scratchpad）按 quick_check 跑 40 对假模型 → 注入 40 对真实概率（旧 scratchpad 的 sample40_criteria.pkl）重跑第 8–9 节 → 把上次全量的 F1 和每对用时套进 8.6 单独重画看排版。全程无报错。40 对真实概率：8.4 仍选 Kev；8.5 表下一句"AUC 最高的是 Qwen（1.0000），Kev 为 1.0000；无标注阈值下 F1 最高的是 Kev，与 8.4 相同"；8.6 Kev 对 Qwen F1 +11.11（2.44 – 25.00），Vega-U −17.92，Vega Gemma 对 Gemma +8.81（3.45 – 16.19），编码器都低于 Qwen 且 F1 不高于全判"是"（假模型的用时不代表真实速度）。第一版图里全判"是"虚线穿过 Vega-U 标注、前沿竖线压到 OpenDecision 标注，已把前沿线段和虚线加进标注避让，前沿线改成浅色粗线（alpha 0.18、线宽 3.2）以区别于箭头；改后两张图都没有压线。

## 第 13 项实现（选出最优模型，2026-11-30）
- 用户的看法：用 FEBRL4 真值选阈值再在 FEBRL4 上报告，相当于在测试集上调参，不能作主结论；阈值若是模型本身的特性则可以接受。用户问"0.5 是不是模型自己就在这里切"：是，两选项概率和为 1，取大者就是 p ≥ 0.5，各库源码如此（见"全量重跑结果"最后一条）。
- 第 7 节开头（`phase7-grey-models`）加了 0.5 的来历：p ≥ 0.5 就是取概率大的选项，与各模型自己的回答一致（Laya 评测按 `noul ≥ 0.5`，Kev / OpenDecision 取概率最大的选项，Qwen / Gemma 在 true / false 两个词元中取大的），不是另外调的阈值。
- `phase7-ranking`：新函数 `unlabeled_threshold`（Otsu：在相邻两个不同得分的中点切开，取组间方差最大的切点；得分全相同返回 NaN），不看真值、用全部灰区的 p。`ranking_table` 列改为 AUC、PR-AUC、F1 @0.5 (%)、无标注阈值、F1 @无标注阈值 (%)（全部灰区）、有标注阈值（上限）（原"选出的阈值"）、报告半 F1 @0.5 (%)、报告半 F1 @有标注阈值 (%)（原"@选出阈值"）。说明表同步改写，写明三种阈值中只有 0.5 是模型自己的判定。这个单元格保存的旧输出已清空。
- 新 `phase7-selection-doc`（"### 7.10 选出最优模型"，四条规则 + 两项补充的读法）/ `phase7-selection`（measure_stage 8 内，放在效率表之后、`phase7-stage-times` 之前）：按 `observed_f1` 排序，第一名须等于 7.9 的 `f1_leader`；与第一名"差异显著"为"否"的算打平，打平且都有实测用时时取 `efficiency_table` 每对推理最快的为 `chosen_model`。输出 `selection_table`（结果、F1 @0.5 及区间、与第一名的 F1 差及区间、McNemar 校正 p、每对推理、AUC、PR-AUC、F1 @无标注阈值）和结论句：不打平时写第二名的差和区间，以及 McNemar 是否同样显著（不一致时照实写"两种检验结论不一致"）；最后一句补充无标注阈值下谁最高，与最优模型相同时写"仍是"。
- 撞名修正：7.9 效率单元格摆标签的循环用了 `best`，会覆盖显著性单元格的全局 `best`。显著性单元格里改名 `f1_leader`，效率单元格循环里改名 `placement`。`phase7-ranking` 的 `tuned_threshold` 里还有局部 `best`，在函数内，不影响。
- dev/quick_check.ipynb 的 quick-results 注释加了"选出最优模型"；`real_quick_check.py` 汇总多打印 `selection_table`。
- 验证（只用 CPU，没跑真实模型）：Otsu 与穷举 400 组随机数据一致（不一致的只是组间方差相等的并列切点）；双峰 0.15 / 0.65 → 0.408，常数 → NaN。`item13_fake.py`（新 scratchpad）：quick_check 假模型 40 对全打平 → 取最快的 Qwen；注入 40 对真实概率（旧 scratchpad 的 sample40_criteria.pkl）→ Kev 第一，40 对上 McNemar p = 0.875 不显著，结论句如实写出不一致；让 OpenDecision 复制 Kev → 打平，取更快的 OpenDecision。40 对真实概率上的无标注阈值：Qwen 0.454、OpenDecision 0.364（F1 62.07 → 88.89）、Kev 0.439、Vega-U 0.421（70.97 → 91.89）、Vega Gemma 0.664（75.47 → 91.89）、Laya 0.335（33.33 → 70.97）、Gemma 1.0（无意义）。
- 用户本机还没跑：全量数据上的无标注阈值和 7.10 结论要等用户跑完 7.9 起的单元格（内核还在就不用重跑 7.8；只重跑后半段时，各阶段耗时表里"8. 真值核验与汇总"会把两次都加进去）。

## 第 12 项实现（地址分消融 + 路径清理）
- 用户要求明确告诉他地址分到底有没有用：**结论是有用**（已告知用户，6.3 说明里也写了结论段）。
- `grey-compare`：`ablation_weight = 0.0`，`zones_with_address_weight(variant, weight)` 按给定权重对初筛灰区重算复筛分，再用 `variant_zone`（同样的 0.50/0.90 阈值和归一化的"可用字段太少不判匹配"规则）得到判定。按 `address_weight` 重算的结果必须和 6.2 的"判定"一致，否则报错（自检）。概况表行索引改成两级："初筛算法" × "复筛地址权重"（10% 实际设置 / 0%（消融））；交叉表不变，只比较实际设置。
- 消融结果（10% → 0%）：原始灰区 2,606 → 3,509 对（真 1,812 → 1,648，非 794 → 1,861），暂判匹配 3,188 → 3,350，漏进暂判不匹配的真实配对 0 → 2，召回上限 100 → 99.96%；归一化 2,392 → 3,706（真 1,220 → 1,077，非 1,172 → 2,629），暂判匹配 3,780 → 3,922，漏 0 → 1，召回上限 100 → 99.98%。两种设置暂判匹配都没有误配。即地址分让灰区少 26% / 35%，主要去掉非匹配，并救回 3 对漏判；代价是约 150 对真实配对不能直接暂判匹配，要交给模型。
- 不随阈值变的旁证（只在 scratchpad 的 ablation_check.py 里算，没进 notebook）：在初筛灰区内（原始 41,590 对 / 归一化 49,162 对），"真假刚好分开所需的最窄区间"（最低真实配对分到最高非匹配分之间的对数）不用地址分时为 12,634 / 16,341 对，用 10% 地址分后为 791 / 1,164 对；AUC 0.9997 / 0.9998 → 约 1.0000；地址分单独的 AUC 只有 0.98。说明作用来自地址信息本身，不只是阈值收窄。权重扫描（固定阈值，计数口径和 notebook 略有出入，最多差 10 对）：15–20% 灰区还能再小（原始约 2,300–2,400，归一化约 1,900–2,070）且不漏，30% 又开始漏；但这是看着真值挑权重，没改 `address_weight`，也没向用户建议改。
- 路径清理：删掉 7.8 说明（`phase7-launch-doc`）里重复的解释器路径句；0.1 说明保留一次本机内核路径（运行前核对用），0.2 / 0.3 的 HF 缓存路径是给本机的默认值、其他电脑可改，保留。
- 验证：CPU 内核（`CUDA_VISIBLE_DEVICES=-1`）跑第 0–6.3 节，`show_interim_check` 开关两种情况都无报错，自检通过；开着真值那次的输出写进了 `grey-compare`。

## 串行化与清理（第 10 项之后，用户要求）
- 7.8 只串行：去掉 `schedule_mode`、`review_runs`、`round_id`、`model_load_lock`（五个 runner 的 `with model_load_lock:` 已展开）；`run_judges` 用一个后台线程按 review_models 顺序跑，主线程每秒刷新进度。7.9 不再检查调度模式，没跑推理时由"还有候选未取得有效判断"那条报错兜底。
- 文档：0.1、7.2、7.8、7.9、7.10 里关于并发的句子都改掉了。
- 其他删除：0.1 依赖清单里的 scikit-learn（本 Notebook 没直接用）；0.2 重复的 A/B 文件检查；1.1 `read_dataset` 里不可能触发、提示又有误的文件检查；6.2 备用的 MiniLM 加载（0.4 已载入）。
- 第 4 节清洗对照表的字典从 `versions` 改名为 `preview_parts`，不再覆盖 0.1 的依赖版本记录（第 12 项里的"versions 变量复用"因此已经做掉）。
- dev/quick_check.ipynb：去掉 `SCHEDULE_MODE` 参数和 `round_id`。
- 验证：假测试确认 7.8 同一时刻只有一个模型、按顺序、结果全写入；真实 `bench=20` 无报错，串行 40 对的 F1 与并行时完全一致。串行 7.8 跑 40 对用 102 秒（大头是七次加载，Kev 服务启动约 25 秒）；全量 2,606 对估计 20–30 分钟。这次机器更忙（quick-load 66 秒，平时 23–34 秒），进程内模型又慢到 Qwen 143 毫秒/对，Kev 在独立进程里受影响小，批 1 下 Kev 和 OpenDecision 的先后会因此对调。小模型受 CPU 负载影响大，第 7 项正式跑前关掉其他程序。

## 相关代码位置（cell id）
- `grey-compare`（6.3）：ablation_weight、zones_with_address_weight、grey_overview（两级行索引）、grey_crosstab
- `phase7-inputs`（7.1）：review_models、grey_variant、measured_specs
- `phase7-scope`（7.2）：off / all
- `phase7-batches`：decision_threshold、yes_probability、measure_parameters、pending_rows、run_model、run_batches、local_session、local_json、cached_snapshot
- 7.3 生成式模型（run_generative / run_qwen / run_gemma），`phase7-laya`、`phase7-open`、`phase7-kev`，以及 Vega runner
- `phase7-launch`（7.8）：`judge_runners` 字典和串行运行 `run_judges`
- `phase7-results`（8.1）：灰区与全流程质量表（gray_rows、count、votes、review_probabilities、actual）、前 10 对概率
- `phase7-significance`（8.2）：mcnemar_exact、holm、p_text、mcnemar_table、bootstrap_table、observed_f1、f1_draws、draws、quantiles、f1_leader（灰区 F1 最高的模型）、bootstrap_rounds / bootstrap_seed / significance_level
- `phase7-efficiency`（8.3）：model_specs、efficiency_table（来自 judge_timings）
- `phase7-selection`（8.4）：selection_table、chosen_model、tied
- `phase7-ranking`（8.5）：roc_auc、average_precision、f1_at、tuned_threshold（有标注上限）、unlabeled_threshold（Otsu，无标注）、ranking_table（含 PR-AUC 区间）、all_yes、threshold_split_seed
- `phase7-distribution`（8.5）：概率分布小图
- `backbone-compare`（8.6）：speed_tolerance、backbone_groups、best_direct、baselines、backbone_table、同骨干图（含帕累托前沿）
- `phase7-stage-times`（第 9 节）：各阶段耗时
- dev/quick_check.ipynb `quick-speed`：串行速度基准，`speed_table` / `speed_repeats` / `benchmark_rows`，通过 `speed_probe` 接管 run_batches

## 测试工具和参考结果
- dev/real_quick_check.py：在真实内核里跑 dev/quick_check.ipynb 并打印汇总（质量表、概率均值、效率表；有基准时加速度表）。默认把基准关掉；加参数 `short` 就切换提示词，`bench=N` 同时跑 N 对的速度基准，`dump=PATH` 保存抽样的概率和判断。
- **参考 F1（默认归一化灰区，40 对：真 20 / 非 20，2026-11-29 记录）**，criteria：Qwen 88.89（召回 80，无误配），Gemma 66.67（全判"是"），Laya 33.33，OpenDecision 62.07，Kev 100.00，Vega-U 70.97，Vega Gemma 75.47（误配 13）。换成 short 后：Qwen 97.44，Gemma 66.67（仍全判"是"，但非匹配的平均 P(true) 是 0.916，不再恒为 1），其余不变。串行 7.8 跑 40 对 41 秒。
- 原始灰区（`GREY_VARIANT = "original"`）的旧参考 F1，criteria：Qwen 78.26，Gemma 82.35（全判"是"），Laya 35.29，OpenDecision 66.67，Kev 96.30，Vega-U 75.56，Vega Gemma 91.80；short：Qwen 98.25，Gemma 87.50，其余不变。
