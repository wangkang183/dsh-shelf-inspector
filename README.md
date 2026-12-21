# 零食货架陈列识别 PoC（v2 · 分格堆叠）

> **2026-12-17 重要修正（当前采用 v2 分格堆叠识别）**：实际门店是「一个分隔（隔间）里堆着很多件同款商品」——一个隔间里很多个乡巴佬鸡蛋堆在一块、另一个隔间里很多袋薯片堆在一块。此前按「一个格位 = 一件商品」的排面识别假设不对；现已改为 **以隔间（堆）为识别单位**：自动找层带与竖直分隔板 → 汇总每个隔间内全部商品像素的颜色特征 → 堆头分类器识别主导 SKU → 对照分格 planogram 判定 正确 / 错放 / 未检出。
>
> - 新识别示意图：[outputs/shelf_plan_bins.png](outputs/shelf_plan_bins.png)（货架 C：4 层 × 3 隔间 = 12 个堆位，每个隔间画了多件同款堆叠）
> - 新设计说明与合成验证：[outputs/分格堆叠_识别设计说明.md](outputs/分格堆叠_识别设计说明.md)（标准场景 12/12 正确；异常场景 8 正确 / 2 整堆错放 / 2 空隔间，异常 4/4 命中；堆头分类器合成验证 99.0%）
> - 新机读 planogram：[config/planogram_bins.json](config/planogram_bins.json)；代码：`scripts/shelf_bin_check.py`、`scripts/train_pile_model.py`、`scripts/make_synthetic_bins.py`、`scripts/draw_shelf_bins.py`
> - 插件与左侧栏页面已切换到 v2；下文 v0.1 的四 SKU 排面级章节保留为历史记录，不再作为当前识别口径。



> **2026-12-21 工作台 v0.6（门店多排货架 + 每格堆多件）**：一个门店支持多排货架；内置「量贩零食店（示例门店）」4 排货架 × 4 层 × 4 格口 = 64 个格口、共 960 件。每排可独立改名/增减层数与每层格口数，每格口 = 1 种 SKU + 堆放件数（1–999，如一堆 20 个卤蛋、12 袋乐事）。二维网格逐格维护 SKU 与数量，支持添加/删除货架排、保存门店；三维查看新增「门店全览」同时显示多排货架与「当前排」放大，黄色钢架/亚克力隔板/真实包装堆叠与 `×N` 件数价签。数据存 `data/shelf_maintenance.json`（version 2）。截图：[门店维护总览](outputs/shelf_maintenance_2d.png)、[SKU+数量网格](outputs/shelf_maintenance_2d_grid.png)、[三维门店全览](outputs/shelf_maintenance_3d.png)。
> **2026-12-21 工作台 v0.5（三 Tab · 货架维护）**：新增 **货架维护** 页签。内置「四排四层货架（量贩零食店）」4 层 × 4 排 = 16 个格口与「货架 C · 识别场景」4 × 3；**二维维护** 用网格逐格下拉选择 SKU（空格口可选），可改层数/排数（1–8）、套用四排四层示例、新建/重置/保存；**三维查看** 参照量贩零食店公开实拍/资料改成零食店陈列道具样式：亮黄色钢架与灯箱招牌、米白层板、磨砂亚克力分隔板、黄色价签条，每格用真实包装图成堆摆放（乐事 4 袋 / 卤蛋 5 袋 / 奥利奥 3 盒叠放），支持拖拽旋转、视角预设、水平/俯仰/缩放滑块与悬停提示。数据存 `data/shelf_maintenance.json`（不覆盖识别用 planogram）。截图：[outputs/shelf_maintenance_2d.png](outputs/shelf_maintenance_2d.png)、[outputs/shelf_maintenance_3d.png](outputs/shelf_maintenance_3d.png)。
> **2026-12-17 工作台 v0.4（Ant Design 风格 · 双 Tab）**：左侧栏「货架陈列识别」改为 Ant Design 风格的两 Tab 页面。**特征录入**：上传单个商品特征图 + 单个格口（堆头）特征图 → 提取颜色构成与 119 维特征，生成商品特征信息并展示在列表中（内置 4 个 SKU，支持手动新增）。**真实验证**：上传一张验证图片 → 显示预测商品、置信度、全部 5 类概率与期望一致判定。实现：`dsh-shelf-inspector/client.js`、`dsh-shelf-inspector/index.js`、`scripts/shelf_feature_ops.py`、`data/feature_entries/`。

零售零食专卖店场景：先确定 3 个精准 SKU 的包装颜色特征并做预训练，再拿整张零食货架图识别每个排面，最后对照 planogram 判定陈列位置是否正确（正确 / 错放 / 缺货 / 待复核）。

所有图片来自公开网页搜索（仅用于本次 PoC 研究；来源记录在 `config/skus.json` 与 `data/raw/*/manifest.json`，正式商用需替换为自有拍摄图）。

## 一、先看这些结果

| 交付物 | 文件 | 说明 |
|---|---|---|
| 货架陈列示意图 | [outputs/shelf_plan.png](outputs/shelf_plan.png) | 零食专卖店货架 A：4 层 × 8 排面（32 个编号格 L1-01…L4-08），表示最初 3 个 SKU 的相对位置 |
| 机读 planogram | [config/planogram.json](config/planogram.json)、[config/planogram_xbl.json](config/planogram_xbl.json) | 每个格位的期望 SKU，规则引擎直接读取；B 为加入第 4 个 SKU 乡巴佬卤蛋的验证场景 |
| 四 SKU 颜色特征画像 | [outputs/features_skus.png](outputs/features_skus.png) | 前景分割后的真实像素颜色占比 + K-means 主色团（含乡巴佬卤蛋） |
| 增广样本示例 | [outputs/aug_examples.jpg](outputs/aug_examples.jpg) | 模拟远距、模糊、色偏、货架挡条、促销贴纸的合成样本 |
| 真实货架识别结果 | [outputs/real_shelf_012_annotated.jpg](outputs/real_shelf_012_annotated.jpg) | 真实乐事货架实拍（750×500），自动分层→节距→网格→逐排面分类，21/21 正确 |
| 标准陈列场景（合成） | [outputs/synthetic_correct_annotated.jpg](outputs/synthetic_correct_annotated.jpg) | 按 planogram 合成的整架图：32 个排面全部判定“正确” |
| 异常陈列场景（合成） | [outputs/synthetic_anomaly_annotated.jpg](outputs/synthetic_anomaly_annotated.jpg) | 2 错放 + 2 缺货：4/4 命中，0 误报 |
| 详细实验报告（三 SKU 阶段） | [outputs/实验报告.md](outputs/实验报告.md) | 方法、数据、指标、局限与下一轮迭代（后续已加入第 4 个 SKU，见下） |
| 乡巴佬卤蛋验证报告 | [outputs/乡巴佬卤蛋_验证报告.md](outputs/乡巴佬卤蛋_验证报告.md) | 第 4 个 SKU 真实素材逐图/ROI 验证 + 合成整架 + 回归（5 类模型） |
| 压力验证（畸变/远距/模糊） | [outputs/压力验证_畸变远距模糊.md](outputs/压力验证_畸变远距模糊.md) | 5 张真实困难图 + 16 个受控退化变体 |
| 验证原始输出 | [outputs/validation.json](outputs/validation.json) | 每个格位的期望/实际/预测/置信度/判定/坐标 |
| 决策日志 | [logs/validation_log.jsonl](logs/validation_log.jsonl) | 每行一个 slot 决策 + 每场景 summary；另见 `logs/preprocess.json`、`logs/stress_test_042.json` |

## 二、当前数字（2026-12-17 跑通）

| 场景 | 规模 | 识别 / 判定结果 |
|---|---|---|
| 真实货架实拍 `shelf_target/012.jpg`（750×500，带压缩模糊） | 自动检出 3 层 × 7 排面 = 21 格 | 上两层 14 格乐事原味、底层 7 格乐事黄瓜味，**21/21 正确**（5 类模型平均置信度 0.9638）；其中 2 个格位置信度 <0.85（L3-07 0.64、L3-03 0.84，建议复核）；无奥利奥/卤蛋误报 |
| 合成标准场景 `synthetic_correct.jpg` | 4 层 × 8 排面 = 32 格 | 分类 **32/32**，位置判定：正确 32 |
| 合成异常场景 `synthetic_anomaly.jpg` | 32 格，其中 2 错放 + 2 缺货 | 分类 30/30（非空格），判定：正确 28 / 错放 2 / 缺货 2；**异常命中 4/4，误报 0** |
| 预训练验证集（合成增广，5 类模型） | 2100 样本，1680 训练 / 420 验证 | 5 类（4 SKU + other）验证准确率 **96.4%**；4 个 SKU 类召回 98.8%–100%（乡巴佬卤蛋 84/84），other 类召回 83.3% |
| 乡巴佬卤蛋合成整架 B（4 SKU） | 32 格 | 标准场景 **32/32 正确**；异常场景（2 错放 + 2 缺货）正确 28 / 错放 2 / 未检出 2，异常 **4/4 命中** |
| 乡巴佬卤蛋真实素材（分类器逐 ROI） | 5 个同款紧裁 ROI + 9 张同品名不同包装 | 紧裁：达标且正确 2/5，误判为乐事原味 2/5，低置信 1/5；异包装：正确拒识 5/9，误报 4/9（含 1 次奥利奥） |
| 压力测试：奥利奥实拍货架 042（倾斜、多口味干扰） | — | **自动层线检测失败**（只找到 1 条全图带 → 1 格），已记入 `logs/stress_test_042.json`，不计入指标 |

> 重要口径：真实图是一张独立网页实拍，但“每层期望是什么”来自人工目视核对（该图没有官方标注框）；合成图用于精确真值验证，但它的商品直接来自参考抠图（经缩放/旋转/压缩），因此结果偏乐观。目前只能说明这条颜色路线在“干净正面、整齐货架”上可行，不代表真实门店准确率；乡巴佬卤蛋的真实素材验证也显示金色封边在倾斜/多包画面会与乐事原味混淆，详见该报告。

## 三、方法一句话

**预处理抠图 → 119 维颜色构成特征 → 合成增广预训练 4 类小 MLP（纯 numpy）→ 自动分层/节距网格 → 逐格多窗口分类 → 规则引擎对照 planogram 判定。**

- 特征：Lab 4×4×4 直方图（64）+ 11 个 HSV 色系占比（11）+ 上/中下 4 个垂直条带的色系占比（44）。
- 颜色占比示例（前景像素实测，见特征画像）：
  - 乐事原味 70g：黄色 84.4%、橙色 6.4%、红色 5.0%
  - 乐事黄瓜味 70g：黄绿 35.0% + 绿色 33.4% + 黄色 18.0%（合计 86.4% 为黄绿谱，仍与纯黄的原味可分）
  - 奥利奥原味 97g：蓝色 46.7% + 黑/深色 30.4% + 白色/浅灰 20.4%
- 判定规则（规则层是确定性代码）：预测 SKU = 计划 SKU → 正确；≠ 计划且等于实拍 SKU → 错放；计划有货但未检出 → 缺货/待复核；低置信（<0.55）不强行判。

## 四、如何复现

环境：Windows，Python 3.15，`numpy`、`opencv-python(cv2)`、`Pillow`（不需要 torch / sklearn；模型是纯 numpy 小 MLP）。

```powershell
cd "C:\Users\ling'jiang\Desktop\模型"
$env:PYTHONIOENCODING = 'utf-8'

python scripts\preprocess.py          # 抠图 + 颜色特征 + outputs/features_skus.png
python scripts\draw_shelf.py          # outputs/shelf_plan.png + config/planogram.json
python scripts\train_model.py         # 增广 + 训练 models/sku_clf.npz + models/train_metrics.json
python scripts\make_synthetic_shelf.py# data/synthetic/*.jpg + *_gt.json
python scripts\run_validation.py      # 三场景验证 -> outputs/*_annotated.jpg, outputs/validation.json, logs/validation_log.jsonl
```

单独跑一张图（自动识别并输出标注图）：

```powershell
python scripts\auto_detect.py --image data\raw\shelf_target\012.jpg --tag real_lays_shelf
```

## 五、目录结构

```
config/
  skus.json                 已注册 SKU（当前 4 个）的定义、参考图路径、来源元数据；planogram_xbl.json 为卤蛋验证场景
  planogram.json            4层×8排面标准陈列图（机读）
data/
  raw/<key>/manifest.json   搜索候选与下载来源（含未选用候选）
  refs/<sku>/cutout.png     抠图（RGBA）
  refs/<sku>/profile.json   颜色特征画像数据
  synthetic/                合成货架图 + 精确 GT
models/
  sku_clf.npz               MLP 权重（119→48→4）+ 类别
  train_metrics.json        验证集指标与混淆矩阵
scripts/
  fetch_images.py           搜索/下载图片（Bing + 百度）
  contact_sheet.py          候选缩略图拼版（人工筛选）
  colorfeatures.py          119 维颜色特征提取（共享）
  preprocess.py             预处理与特征画像卡
  draw_shelf.py             货架示意图与 planogram
  train_model.py            合成增广与小模型训练
  make_synthetic_shelf.py   合成验证场景
  detect_shelf.py           v0.1 滑窗检测（已归档为基线）
  auto_detect.py            v0.2 自动分层/节距/网格/分类
  run_validation.py         三场景验证 + 标注图 + 日志
outputs/                    最终图/数据（_archive/ 为旧版中间产物）
logs/                       预处理、验证、压力测试日志
```

## 六、DSH 插件：`shelf-inspector`（已安装并生效）

PoC 能力已封装为 DSH 插件 `@local/shelf-inspector`（v0.3.0，v2 分格堆叠识别），源码在 [`dsh-shelf-inspector/`](dsh-shelf-inspector/README.md)。插件包含**左侧栏「货架陈列识别」整页工作台**（选分格堆叠示例/路径 → 选分格 planogram → 开始识别 → 看标注图、异常隔间、低置信提醒与逐隔间表）以及三个对话工具：

| 工具 | 用途 |
|---|---|
| `shelf_status` | 查看已注册 SKU（当前 4 个）的颜色特征、模型指标、planogram 与最近运行记录（只读） |
| `shelf_check` | 传入本地货架照片 `image_path`，可选 `planogram` **或** `expected`（逐层期望，每层一个 SKU，二选一不可同传）、`min_confidence`；自动分层→节距网格→SKU 分类→位置判定，返回中文摘要 + 标注图 + 结果文件，写入 `outputs/plugin_runs/<图片名>_<时间>/` 与 `logs/plugin_runs.jsonl`；已识别但置信度 <0.85 的格位会在摘要“置信度提醒”中建议复核 |
| `shelf_retrain` | 用户明确要求时：重跑预处理 + 颜色分类器训练，覆盖 `data/refs` 与 `models/sku_clf.npz`（约 25 秒） |

对话示例：

```
检查 data/synthetic/synthetic_anomaly.jpg，用 config/planogram.json 判定
检查 data/raw/shelf_target/012.jpg，期望为 ["lays_original","lays_original","lays_cucumber"]
货架识别插件现在是什么状态？
```

- 安装方式：DSH Plugins → Add plugin → 选择 `dsh-shelf-inspector` 目录（等价于 `plugin_manager install_bundle` 本目录）。已安装到当前 desktop profile，`application: applied`，3 个工具已可被对话直接调用。
- 位置约定：插件目录位于项目根目录下一级；若移动，设置 `SHELF_PROJECT_ROOT`；Python 解释器默认 `python`，可用 `SHELF_PYTHON` 覆盖。
- 依赖：仅 Python 的 numpy / opencv-python / Pillow；Node 侧无 npm 依赖，无联网调用、不上传图片。
- 插件侧新增 Python 入口：[scripts/shelf_plugin_check.py](scripts/shelf_plugin_check.py)（输出 `result.json` + `annotated.jpg`）。
- 已验证：`shelf_status`；`shelf_check` 的 planogram 模式（合成异常图 32 格→正确 28 / 错放 2 / 未检出 2）、expected 模式（真实 012 图 21 格→21 正确）、仅识别模式（32 格、仅分类）；错误路径（缺图、planogram 层数不匹配、042 斜拍图 warning）；`shelf_retrain`（重训后 5 类验证 96.4%）。
- 已知体验项：仅识别模式下摘要不会重复提示；斜拍 042 图只检出 1 格时会给 warning，仍建议人工复核。

## 七、压力验证：镜头畸变 / 远距离 / 模糊（2026-12-17 追加）

报告：[outputs/压力验证_畸变远距模糊.md](outputs/压力验证_畸变远距模糊.md)；机器可读结果：[outputs/stress_validation.json](outputs/stress_validation.json)；真实图来源配置：[config/stress_images.json](config/stress_images.json)。

- **5 张真实困难图**（鱼眼吸顶监控、便利店长通道广角远距、便利店监控俯拍、夜间低清黑白、零食店监控俯拍）：全部只在自动层线阶段得到 1 个全图带，0/5 形成可靠的层带/排面网格；插件均提示“布局不可靠，仅供排查”。其中 `cctv_034` 出现 1 个奥利奥原味假阳性（0.731，框在地面/人物区域）。
- **受控退化**（对真实 012 图做单因素变换，真值 21 格）：
  - 远距：500 / 375 / 250 / 188 px 宽（节距 76 / 57 / 38 / 29 px）时分别检出 21 / 19 / 20 / 18 格且检出格全部正确；150 px 宽（约 23 px/排面）时层线检测失败（只找到 2 层带）。
  - 模糊：σ=1.5 px 时检出 20 格全对；σ=2.5 px 起分层失败（2 层带→1 层带）。
  - 桶形畸变：k1=-0.15 时 18 格全对（覆盖 85.7%）；k1=-0.25 时 18 格中 16 对、1 错放、1 未检出（净正确 16/21）；k1=-0.35 时 15 格中 13 对、2 未检出（净正确 13/21，框跨袋）；k1=-0.45 时分层失败。
  - 组合：k1=-0.25 + 375px + σ1.7 + JPEG q60 → 3 层、17 格全对（覆盖 81%）；更重组合（k1=-0.35 + 250px + σ1.6 + 噪声）→ 分层失败。
- **结论**：颜色特征对中轻度退化有容忍度；瓶颈是层线与网格几何。高置信 ≠ 结果可信：far_w188 均置信度 0.988 却只覆盖 18/21；cctv_034 以 0.731 假报奥利奥。
- 插件同步改进：`result.json` 新增 `reliability.layout_reliable / reasons`；`shelf_check` 在布局不可靠时置顶提示“不要用于合规判定”；修复黑白/夜视图无饱和像素时的崩溃（`horizontal_span` 回退全宽）；`low_conf` 提醒仍保留。
- 复现：`python scripts\make_stress_variants.py` → `python scripts\run_stress_batch.py`。

## 八、乡巴佬卤蛋（第 4 个 SKU）验证（2026-12-17 追加）

报告：[outputs/乡巴佬卤蛋_验证报告.md](outputs/乡巴佬卤蛋_验证报告.md)；结果：[outputs/xbl_validation.json](outputs/xbl_validation.json)；拼版：[outputs/xbl_roi_results.jpg](outputs/xbl_roi_results.jpg)。

- 口径：检索发现“乡巴佬卤蛋”有多个厂家/包装版本，本次只锁定 **金顶黑袋真空单枚款** (`xiangbala_egg`，参考图 `data/raw/xbl_shelf2/051.jpg`)；红黑香卤蛋、蓝黑袋、京叶 XiangBaLao、吉蛋哥等按精准 SKU 口径归为非本 SKU。
- 特征：黑/深色 34.2%、黄色 27.8%、橙色 17.3%、白 9.7%、蓝 5.0%；参考抠图 262×297、纵横比 0.882。训练已泛化为按 `config/skus.json` 动态生成类别与形状先验。
- 5 类模型（4 SKU + other）：验证 96.4%；乡巴佬卤蛋 84/84；旧三场景回归通过（真实 012 21/21、合成标准 32/32、合成异常 28 正确+2 错放+2 未检出）。
- 新增合成场景 `data/synthetic/synthetic_xbl_correct.jpg` / `synthetic_xbl_anomaly.jpg` + `config/planogram_xbl.json`：标准 32/32 正确；异常（2 错放 + 2 缺货）4/4 命中，见 `outputs/plugin_runs/xbl_synthetic_anomaly/annotated.jpg`。
- **真实素材才暴露问题**：同款留出单包紧裁 1.00 正确；实拍多包 030 的 4 个 ROI 中 2 个被高置信判成乐事原味（0.96/0.99），1 个低于阈值（0.54），1 个勉强正确（0.56），整图判 other。同品名不同包装 9 张中误报 4 张（3 次判成卤蛋、1 次判成奥利奥）。
- 未找到清晰真实“多排面货架图”含此 SKU → 真实门店整架验证待用户提供实拍；当前不能用合成结果代替。

## 九、下一步（按优先级）

1. **补真实标注**：每个 SKU 采集 20–50 张现场排面（不同照明、角度、距离、遮挡），按门店/光照划分训练/测试，替换网页图的“目视期望”。
2. **把启发式几何换成学习模型**：用少量标注训练轻量检测/分割（如 YOLO11n-seg 级）来定位排面、层线和盒装/袋装；当前 auto 层线在倾斜复杂货架（042）会失败，是已记录的首要技术债。
3. **加真实难负样本**：同色系其他口味/品牌、促销牌、价签、反光/透明包装；校准 other 类和置信度阈值（误报/漏报成本由业务定），低置信进人工复核。
4. **按实际摄像头做色彩标定**：现场白平衡/曝光归一 + 每店少量模板；先量“单件商品像素数”是否达到 30–40px 宽。
5. **产品化**：复核工作台（低置信回流训练）、模型/特征库版本管理、边缘盒子部署、看板与告警。线上 VLM + skill 仅用于冷启动预标注、疑难复核与报告，不用于口算颜色占比或最终拍板。
