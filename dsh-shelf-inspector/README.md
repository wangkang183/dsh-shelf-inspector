# 货架陈列识别 · shelf-inspector（DSH 插件 v0.3）

把零食货架陈列识别 PoC 封装成 DSH 插件：包含 **左侧栏「货架陈列识别」整页工作台** 与三个本地对话工具（shelf_status / shelf_check / shelf_retrain）。无外部服务、无 npm 依赖；图片在本机 CPU 处理，不上传。

> **v0.3 识别口径修正（重要）**：真实门店货架是「一个分隔（隔间）里堆着很多件同款商品」——一个隔间里很多个乡巴佬鸡蛋堆在一块，或很多袋薯片堆在一块。识别单位改为 **隔间（堆）**，不再按单件包装/排面切分。新示意图见 [outputs/shelf_plan_bins.png](../outputs/shelf_plan_bins.png)，设计验证见 [outputs/分格堆叠_识别设计说明.md](../outputs/分格堆叠_识别设计说明.md)。

## 页面：左侧栏「货架陈列识别」（v0.4 · Ant Design 风格 · 双 Tab）

- 左侧全局面板列表里的 **货架陈列识别** 按钮进入主栏整页工作台。首次激活自动选中一次（localStorage 标记 `shelf-inspector:auto-opened-v4`，之后不再抢占主栏）。
- 视觉为 Ant Design 风格：白色卡片、`#1677ff` 主色、蓝色下划线 Tabs、表单/上传/按钮/Alert/Progress/Table 样式；顶部展示版本 v0.4。
- **Tab 1 · 特征录入**：填写商品名称，上传「单个商品特征图」与「单个格口特征图」（点击或拖拽，JPG/PNG/WebP ≤ 8 MB），点击「生成商品特征」。后端为两张图各提取主色构成与 119 维颜色特征，计算商品/格口一致度，写入 `data/feature_entries/entries.json` 并把图片保存到 `data/feature_entries/`。下方「商品特征信息列表」以 Ant Design 表格承载：商品名称（内置/手动录入标签）、商品特征图、格口特征图、商品特征信息（主导色 + 颜色占比标签 + 119 维 + 尺寸）、格口特征信息、一致度进度条、录入时间。内置 4 个 SKU 的特征记录（参考抠图 + 货架 C 单隔间堆头图）；手动录入自动排在最前并高亮。
- **Tab 2 · 真实验证**：上传一张验证图片（建议为单个格口/堆头区域），可选期望商品；点击「开始验证」后调用隔间堆头分类器，显示最高置信度预测、置信度大号数字与进度条、期望一致/不一致判定、全部 5 个类别的概率条、特征库相似度参考（与已录入特征列表比较）；置信度 < 85% 或预测为 other 时给出复核提醒。
- **Tab 3 · 货架维护（v0.5）**：顶部「货架列表」可切换/新建多个货架，默认内置「四排四层货架（量贩零食店）」（4 层 × 4 排 = 16 个格口）和「货架 C · 识别场景」（4 层 × 3 隔间）。编辑器支持修改货架名称、层数（行）与排数（列）1–8 可调（改维度时保留已有格口，新增格补为空）、「套用四排四层示例」、重置与保存（显示未保存标记）。**二维维护**：`L1..Ln` × `C1..Cm` 网格，每个格口卡片带 ID 与色条，通过下拉选择 SKU（乐事原味 / 乐事黄瓜味 / 奥利奥原味 / 乡巴佬卤蛋 / 空格口）。**三维查看**：按量贩零食店（零食很忙 / 零食有鸣 / 赵一鸣等公开实拍与门店资料）的常见陈列样式建模——亮黄色钢架与顶部灯箱招牌、米白敞口层板、黄色价签条、磨砂亚克力分隔板、白色价签贴片；每个格口用**真实包装图**贴在前脸并成堆摆放：乐事前后两排 4 袋、卤蛋前后两排 5 袋、奥利奥 3 盒叠放。支持鼠标拖拽旋转、双击复位、「斜视 / 正面 / 俯视」预设、水平旋转/俯仰/缩放滑块；悬停包装显示格口 ID 与 SKU。数据保存在 `data/shelf_maintenance.json`（GET/POST `/shelf-inspector/api/shelves`），**不会自动改动识别用 config/planogram_bins.json**。界面截图见 [outputs/shelf_maintenance_2d.png](../outputs/shelf_maintenance_2d.png) 与 [outputs/shelf_maintenance_3d.png](../outputs/shelf_maintenance_3d.png)。
- 页面 API：`GET /shelf-inspector/api/features`（列表）、`POST /shelf-inspector/api/features`（JSON dataURL 提交两张图 + 名称）、`GET /shelf-inspector/api/feature-image?id=&kind=product|slot`、`POST /shelf-inspector/api/validate`（JSON dataURL 图片 → 预测 + 置信度 + 概率 + 相似度）；均走 DSH connection.requestRejection 校验。验证记录写 `logs/feature_validations.jsonl` 与 `outputs/feature_validations/`。新增货架维护 API：`GET /shelf-inspector/api/shelves`、`POST /shelf-inspector/api/shelves`（id 缺省=新建；校验名称、1–8 层/排、网格尺寸与 SKU 合法性；返回更新后的货架列表）。旧的 `/status`、`/check`、`/image` 与 `shelf_check` 仍保留给对话工具/整架分格检查。
- 离线自测：`scripts/test_plugin_api.mjs`（整架分格 API）与 `scripts/test_feature_api.mjs`（特征列表/录入/图片/验证及清理）；页面访问记录在 `logs/ui_access.jsonl`。

## 工具

| 工具 | 作用 |
|---|---|
| `shelf_status` | 只读查看：4 个注册 SKU 及颜色特征、隔间堆头分类器指标、分格 planogram（货架 C：4 层 × 3 隔间）、最近一次运行。 |
| `shelf_check` | 分格堆叠识别：自动找层带 + 竖直分隔板 → 把每层分成隔间 → 汇总每个隔间内所有商品像素的颜色构成 → 堆头分类器识别主导 SKU → 对照分格 planogram 判定「正确 / 错放 / 未检出」。返回中文摘要、标注图、`result.json`、`annotated.jpg` 路径，写 `logs/plugin_runs.jsonl`。 |
| `shelf_retrain` | 仅在用户明确要求时：重跑 `scripts/preprocess.py` + `scripts/train_pile_model.py`，覆盖特征画像、`models/pile_clf.npz` 与指标（约 55–70 秒）。 |

### `shelf_check` 参数

- `image_path`（必填）：本地照片路径，绝对或相对项目根目录；jpg/jpeg/png/webp/bmp。
- `planogram`（可选）：分格堆叠 planogram JSON，默认 `config/planogram_bins.json`。格式：`rows[].compartments[]` 每项 `{id, sku}`；每层隔间数一致（`grid.compartments_per_row`）；`rows` 层数必须等于图片自动检测到的层带数。
- `min_confidence`（可选，默认 0.55，范围 0.05–0.99）：隔间主导 SKU 置信度阈值。低于阈值，或 `other`（空隔间/混放/非目标）概率高于目标类时，记作「未检出（待复核）」。已识别但置信度 <0.85 的隔间会进入「置信度提醒」。

判定口径（隔间级）：隔间内主导 SKU = 该隔间期望 SKU → **正确**；不一致 → **错放**；空隔间 / 低置信 / 混放 → **未检出**（缺货或待复核）。

输出位置：`outputs/plugin_runs/<图片名>_<YYYYMMDD-HHMMSS>/annotated.jpg` 与 `result.json`；日志 `logs/plugin_runs.jsonl`。每次运行新建目录，不覆盖旧结果。

## 使用示例

- “看下货架识别插件现在有哪些 SKU、模型什么状态” → `shelf_status`
- “用分格 planogram 检查 `data/synthetic/bins_anomaly.jpg`” → `shelf_check(image_path="data/synthetic/bins_anomaly.jpg", planogram="config/planogram_bins.json")`
- “参考图我换了，重新训练一下” → `shelf_retrain`
- 页面里：选「分格堆叠 · 异常场景（货架 C）」→ 点「开始识别」→ 看到 8 正确 / 2 错放 / 2 未检出。

## 依赖与配置

- 插件包位于项目根目录下一级（当前即 `模型/dsh-shelf-inspector/`），默认项目根 = 插件目录父目录；移动插件目录可设 `SHELF_PROJECT_ROOT`，Python 默认 `python`，可用 `SHELF_PYTHON` 覆盖。
- Python 依赖：`numpy`、`opencv-python`（cv2）、`Pillow`。无需 torch / sklearn / 联网。
- 项目根关键文件：`scripts/shelf_bin_check.py`、`scripts/shelf_feature_ops.py`、`scripts/train_pile_model.py`、`scripts/preprocess.py`、`config/skus.json`、`config/planogram_bins.json`、`models/pile_clf.npz`、`models/pile_train_metrics.json`、`data/feature_entries/entries.json`（首次打开页面若缺失会自动 seed）、`data/shelf_maintenance.json`（首次打开货架维护会自动 seed 默认货架）。
- 当前 4 个 SKU + other：`lays_original`（乐事原味 70g）、`lays_cucumber`（乐事黄瓜味 70g）、`oreo_original`（奥利奥原味 97g）、`xiangbala_egg`（乡巴佬卤蛋·金顶黑袋单枚真空装）。
- 类别按 `config/skus.json` 动态生成（other 固定最后一类）。新增 SKU：加参考图到 `data/raw/...`，在 `config/skus.json` 加条目，运行 `python scripts\preprocess.py`、`python scripts\train_pile_model.py`（或 `shelf_retrain`），再在分格 planogram 中安排隔间。
- 每个隔间的期望 SKU 在 `config/planogram_bins.json`：L1 原味/黄瓜/卤蛋；L2 卤蛋/奥利奥/原味；L3 黄瓜/原味/奥利奥；L4 奥利奥/卤蛋/黄瓜。每个隔间是同一 SKU 的多件堆叠（堆头/散放），图为示意不表示精确件数。

## 已知边界（v0.3）

- 只适合**正面、整齐、均匀分格**且每个隔间内为同一 SKU 的货架照片；倾斜、遮挡、鱼眼/桶形畸变、远距、明显模糊、单件排面陈列均不适用（这些场景此前压力验证失败，详见 [压力验证](../outputs/压力验证_畸变远距模糊.md)）。
- 分隔板检测依赖跨层一致的竖直长边；检测不足时退化为等宽网格并置 `reliability.layout_reliable=false`、置顶警告。
- 当前只验证了 4 层 × 3 个等宽隔间的受控合成场景（`bins_correct` 12/12 正确；`bins_anomaly` 8 正确/2 错放/2 未检出，4/4 异常命中）；**尚未验证真实门店分格货架照片**。混放、错位、空隔间、强反光、同色系包装等仍需真实难负样本校准。
- 隔间堆头分类器验证集 99.0% 来自参考抠图合成多件堆叠样本，不代表真实门店准确率。
- 没有图标/元数据的可视化走查：插件元数据与图标在插件管理里的渲染效果需以实际界面为准。
- 历史单件排面模型（`models/sku_clf.npz`、`scripts/shelf_plugin_check.py`、旧 planogram A/B）保留作历史记录，不再被插件页面/工具调用。

## 安装

本包为本地目录 bundle，`package.json` 声明 `dsh.bundle.patch`、`dsh.client` 与 `engines.dsh`。用插件管理（Plugins → Add plugin / `plugin_manager install_bundle`）安装本目录后在本机 profile 生效；更新本地文件后通过 `set_plugin`（enabled:true）触发重载。
