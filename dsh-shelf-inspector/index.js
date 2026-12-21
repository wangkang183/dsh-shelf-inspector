/**
 * Shelf compliance inspector — Host-only DSH plugin (v0.1).
 *
 * Registers three agent tools:
 *   shelf_status   local project/model/planogram state
 *   shelf_check    analyse one shelf photo -> annotated image + per-slot decisions
 *   shelf_retrain  re-run preprocessing + colour classifier training
 *
 * The plugin itself is pure Node (no dependencies). Heavy lifting stays in the
 * Python PoC scripts under the project root (parent directory of this package,
 * or SHELF_PROJECT_ROOT). Images are processed locally on CPU and never leave
 * the machine.
 */
import { spawn } from 'node:child_process';
import { appendFileSync, existsSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const PKG_DIR = path.dirname(fileURLToPath(import.meta.url));
const SKU_LABEL = {
  lays_original: '乐事原味',
  lays_cucumber: '乐事黄瓜味',
  oreo_original: '奥利奥原味',
  xiangbala_egg: '乡巴佬卤蛋',
  other: '非目标',
};
const FAMILY_NAMES = ['红色', '橙色', '黄色', '黄绿', '绿色', '青色', '蓝色', '紫色', '粉色', '白色/浅灰', '黑色/深色'];

export const inject = ['tools'];

function projectRoot() {
  const env = process.env.SHELF_PROJECT_ROOT;
  return env ? path.resolve(env) : path.resolve(PKG_DIR, '..');
}

function resolveProject() {
  const root = projectRoot();
  const missing = ['scripts/shelf_bin_check.py', 'scripts/train_pile_model.py', 'models/pile_clf.npz', 'config/planogram_bins.json', 'config/skus.json']
    .filter((rel) => !existsSync(path.join(root, rel)));
  if (missing.length) {
    throw new Error(`货架识别项目不完整，缺少：${missing.join('、')}。插件目录应位于项目根目录下一级；或用环境变量 SHELF_PROJECT_ROOT 指向项目根目录。当前推断根目录：${root}`);
  }
  return root;
}

function pythonCmd() {
  return process.env.SHELF_PYTHON || 'python';
}

function readJson(file) {
  return JSON.parse(readFileSync(file, 'utf8'));
}

function label(sku) {
  return SKU_LABEL[sku] || sku || '未知';
}

function formatJudgments(obj) {
  const entries = Object.entries(obj || {});
  return entries.length ? entries.map(([k, v]) => `${k} ${v}`).join('、') : '无';
}

function fmtLocal(d) {
  const date = d instanceof Date ? d : new Date(d);
  if (Number.isNaN(date.getTime())) return '?';
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:${pad2(date.getMinutes())}:${pad2(date.getSeconds())}`;
}

function pad2(n) { return String(n).padStart(2, '0'); }
function localStamp(d = new Date()) {
  return `${d.getFullYear()}${pad2(d.getMonth() + 1)}${pad2(d.getDate())}-${pad2(d.getHours())}${pad2(d.getMinutes())}${pad2(d.getSeconds())}`;
}

/** Run one of the PoC's Python entry points; returns stdout/stderr, rejects on failure/timeout/abort. */
function runPython(cwd, scriptRel, args, signal, timeoutMs) {
  const script = path.join(cwd, scriptRel);
  if (!existsSync(script)) return Promise.reject(new Error(`找不到脚本：${script}`));
  return new Promise((resolve, reject) => {
    let child;
    try {
      child = spawn(pythonCmd(), [script, ...args], {
        cwd,
        env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
        stdio: ['ignore', 'pipe', 'pipe'],
        windowsHide: true,
      });
    } catch (err) {
      reject(new Error(`无法启动 Python（${pythonCmd()}）：${err.message}。可用环境变量 SHELF_PYTHON 指定 Python 解释器。`));
      return;
    }
    let out = ''; let err = ''; let settled = false; let timedOut = false;
    const CAP = 512 * 1024;
    const collect = (chunk) => chunk.toString('utf8');
    child.stdout.on('data', (c) => { if (out.length < CAP) out += collect(c); });
    child.stderr.on('data', (c) => { if (err.length < CAP) err += collect(c); });
    const kill = () => { try { child.kill(); } catch { /* already gone */ } };
    const timer = setTimeout(() => { timedOut = true; kill(); }, timeoutMs);
    const onAbort = () => kill();
    if (signal && typeof signal.addEventListener === 'function') {
      signal.addEventListener('abort', onAbort, { once: true });
    }
    const cleanup = () => {
      clearTimeout(timer);
      if (signal && typeof signal.removeEventListener === 'function') signal.removeEventListener('abort', onAbort);
    };
    child.on('error', (e) => {
      if (settled) return; settled = true; cleanup();
      reject(new Error(`无法启动 Python（${pythonCmd()}）：${e.message}。请确认已安装 Python 以及 numpy、opencv-python、Pillow，或用环境变量 SHELF_PYTHON 指定解释器。`));
    });
    child.on('close', (code) => {
      if (settled) return; settled = true; cleanup();
      if (signal && signal.aborted) { reject(new Error('操作已取消')); return; }
      if (timedOut) { reject(new Error(`Python 执行超时（${Math.round(timeoutMs / 1000)} 秒）：${scriptRel}`)); return; }
      if (code !== 0) {
        const tail = (err || out || '').trim().split(/\r?\n/).slice(-8).join('\n');
        reject(new Error(`Python 执行失败（exit ${code}）：${tail || '无错误输出'}`));
        return;
      }
      resolve({ stdout: out, stderr: err });
    });
  });
}

/* ------------------------------------------------------------------ status */

export function buildStatus() {
  const root = resolveProject();
  const cfg = readJson(path.join(root, 'config/skus.json'));
  const lines = [];
  lines.push('货架陈列识别 · shelf-inspector 状态');
  lines.push(`项目根目录：${root}`);
  lines.push(`Python 解释器：${pythonCmd()}（在 shelf_check / shelf_retrain 时调用；可用环境变量 SHELF_PYTHON 覆盖）`);
  lines.push('');
  lines.push(`SKU（${cfg.skus.length} 个）：`);
  for (const s of cfg.skus) {
    const rawOk = existsSync(path.join(root, s.ref_raw));
    const cut = path.join(root, 'data/refs', s.id, 'profile.json');
    let colors = '尚无特征画像';
    if (existsSync(cut)) {
      const prof = readJson(cut);
      const top = prof.family_pct.map((p, i) => ({ name: FAMILY_NAMES[i], p })).sort((a, b) => b.p - a.p).slice(0, 3);
      colors = top.map((t) => `${t.name} ${t.p.toFixed(1)}%`).join('、');
    }
    lines.push(`- ${s.id}｜${s.name}（${s.spec}）｜参考图${rawOk ? '存在' : '缺失'}${existsSync(cut) ? '，' + colors : ''}`);
  }
  lines.push('');
  const metricsPath = path.join(root, 'models/pile_train_metrics.json');
  const modelPath = path.join(root, 'models/pile_clf.npz');
  if (existsSync(modelPath) && existsSync(metricsPath)) {
    const m = readJson(metricsPath);
    const mt = statSync(modelPath).mtime;
    lines.push(`隔间堆头分类器：${modelPath}`);
    const skuCount = Array.isArray(m.classes) ? m.classes.filter((c) => c !== 'other').length : cfg.skus.length;
    lines.push(`- ${m.classes.length} 类（${skuCount} 个 SKU + other）验证准确率 ${(m.val_accuracy * 100).toFixed(1)}%（多件堆叠合成验证集：训练 ${m.train_size} / 验证 ${m.val_size}；只说明合成域可分，不代表真实货架准确率）`);
    lines.push(`- 样本来源：每个 SKU 的抠图合成多件堆叠/叠放变体；other 含空隔间、混放、换色难负样本；模型 119→48→${m.classes.length} MLP（纯 numpy CPU）`);
    lines.push(`- 权重更新时间：${fmtLocal(mt)}（本地时间）`);
  } else {
    lines.push('隔间堆头分类器：缺失（可调用 shelf_retrain 生成）');
  }
  lines.push('');
  const planPath = path.join(root, 'config/planogram_bins.json');
  if (existsSync(planPath)) {
    const p = readJson(planPath);
    const rows = p.rows || [];
    const total = rows.reduce((acc, r) => acc + ((r.compartments || []).length), 0);
    const n = (rows[0] && rows[0].compartments && rows[0].compartments.length) || 0;
    lines.push(`planogram：${planPath}`);
    lines.push(`- 货架 ${p.shelf_id || '?'}｜${rows.length} 层 × ${n} 隔间 = ${total} 个隔间（每个隔间 = 一个 SKU 堆头，内放多件，不切分单件）`);
    for (const r of rows) {
      const comps = r.compartments || [];
      lines.push(`  ${r.row} ${r.label || ''}：${comps.map((c) => `${c.id} ${label(c.sku)}`).join(' ｜ ')}`);
    }
    lines.push('- 判定口径：隔间内主导 SKU = 期望 → 正确；不一致 → 错放；空隔间/低置信/混放 → 未检出（缺货或待复核）');
    lines.push('- 每层隔间数必须与 planogram 一致；自动检测层数也必须等于 planogram 层数。');
  } else {
    lines.push('分格 planogram（config/planogram_bins.json）缺失');
  }
  lines.push('');
  const runLog = path.join(root, 'logs/plugin_runs.jsonl');
  if (existsSync(runLog)) {
    const all = readFileSync(runLog, 'utf8').trim().split(/\r?\n/).filter(Boolean);
    if (all.length) {
      try {
        const last = JSON.parse(all[all.length - 1]);
        lines.push(`最近一次插件运行：${last.ts || '?'}｜${path.basename(last.image || '')}｜${last.detected_slots} 个隔间｜判定：${formatJudgments(last.judgments)}`);
      } catch { /* ignore malformed tail */ }
      lines.push(`运行日志：${runLog}（共 ${all.length} 条）`);
    }
  } else {
    lines.push('运行日志：尚无（首次 shelf_check 后生成 logs/plugin_runs.jsonl）');
  }
  lines.push('');
  lines.push(`识别方式：v2 分格堆叠识别（隔间 = 一组同款多件堆头，自动找层带 + 竖直分隔板 → 逐隔间汇总颜色特征分类）；当前注册 ${cfg.skus.length} 个 SKU；只适合正面、整齐、均匀分格且每隔间同款的货架，倾斜/遮挡/远距/模糊/单件排面不适用；未做每店白平衡校准。`);
  return lines.join('\n');
}

/* ------------------------------------------------------------------- check */

function normalizeArgs(args) {
  const a = (args && typeof args === 'object') ? args : {};
  const img = typeof a.image_path === 'string' ? a.image_path.trim().replace(/^["']|["']$/g, '') : '';
  if (!img) throw new Error('请提供 image_path：本地货架照片路径（绝对路径，或相对项目根目录）。');
  return {
    imagePath: img,
    planogram: typeof a.planogram === 'string' && a.planogram.trim() ? a.planogram.trim() : null,
    minConfidence: a.min_confidence === undefined || a.min_confidence === null ? null : Number(a.min_confidence),
  };
}

export function formatCheckResult(result) {
  const s = result.summary; const lay = result.layout; const j = s.judgments || {};
  const reliable = !result.reliability || result.reliability.layout_reliable !== false;
  const lines = [];
  if (reliable) {
    lines.push(`货架识别完成（按隔间/堆头识别）：${result.image.path}（${result.image.width}×${result.image.height}）`);
  } else {
    lines.push(`货架识别结果（布局不可靠，仅供排查，不要用于合规判定）：${result.image.path}（${result.image.width}×${result.image.height}）`);
    const why = (result.reliability && Array.isArray(result.reliability.reasons) && result.reliability.reasons.length) ? result.reliability.reasons.join('；') : '层线/隔间定位失败';
    lines.push(`- ⚠ 布局检测不可靠：${why}。这些分层/隔间/判定结果不可信，请换正面、无明显畸变且在镜头内完整的货架照片，或人工复核。`);
  }
  lines.push(`- 自动布局：检测到 ${lay.bands.length} 个层带，每层 ${lay.columns || '?'} 个隔间，共 ${s.detected_slots} 个隔间（堆位）；平均置信度 ${s.mean_confidence}（阈值 ${s.min_confidence}）`);
  if (Array.isArray(s.layers)) {
    for (const l of s.layers) {
      const preds = Object.entries(l.predictions || {}).map(([k, n]) => `${label(k)}×${n}`).join('、');
      lines.push(`  · 第 ${l.band} 层：检出 ${l.detected} 个隔间${preds ? '（' + preds + '）' : ''}`);
    }
  }
  const low = Array.isArray(s.low_confidence_slots) ? s.low_confidence_slots : [];
  const reviewThreshold = s.review_threshold ?? 0.85;
  if (low.length) {
    const preview = low.slice(0, 6).map((a) => `${a.slot} ${label(a.predicted)} ${Number(a.score).toFixed(2)}（${a.judgment}）`).join('；');
    lines.push(`- 置信度提醒：${low.length}/${s.detected_slots} 个已识别隔间置信度低于 ${reviewThreshold}（仍高于判定阈值 ${s.min_confidence}），建议人工复核。最低：${preview}${low.length > 6 ? ' 等' : ''}`);
  }
  if (s.position_evaluated) {
    const mode = `分格 planogram「${result.evaluation.planogram}」`;
    lines.push(`- 隔间判定（${mode}）：正确 ${j['正确'] || 0}，错放 ${j['错放'] || 0}，未检出 ${j['未检出'] || 0}`);
    if (s.incorrect_slots && s.incorrect_slots.length) {
      lines.push('- 需处理隔间：');
      for (const a of s.incorrect_slots) {
        const got = a.predicted ? `${label(a.predicted)}（${a.score}）` : '未检出（空隔间/低置信）';
        lines.push(`  · ${a.slot}：期望 ${label(a.expected)}，实际 ${got} → ${a.judgment}`);
      }
    } else if (s.detected_slots > 0) {
      lines.push('- 未发现错放或缺货。');
    }
  } else {
    lines.push('- 未判定位置正确性。');
  }
  const shownWarnings = (result.warnings || []).filter((w) => !(!reliable && String(w).includes('层线检测只得到 1 个层带')));
  if (shownWarnings.length) lines.push('- 提示：' + shownWarnings.join(' '));
  lines.push(`- 标注图：${result.artifacts.annotated_image}`);
  lines.push(`- 逐隔间结果：${result.artifacts.result_json}`);
  lines.push('- 运行日志：logs/plugin_runs.jsonl');
  return lines.join('\n');
}

async function executeCheck(args, exec, ctx) {
  const a = normalizeArgs(args);
  const root = resolveProject();
  const imageAbs = path.isAbsolute(a.imagePath) ? a.imagePath : path.resolve(root, a.imagePath);
  if (!existsSync(imageAbs) || !statSync(imageAbs).isFile()) {
    throw new Error(`找不到图片：${imageAbs}。请把照片放到工作区后传路径（绝对路径，或相对 ${root} 的路径）。`);
  }
  const pyArgs = ['--image', imageAbs];
  if (a.planogram) {
    const planAbs = path.isAbsolute(a.planogram) ? a.planogram : path.resolve(root, a.planogram);
    if (!existsSync(planAbs)) throw new Error(`找不到 planogram 文件：${planAbs}`);
    pyArgs.push('--planogram', planAbs);
  }
  if (a.minConfidence !== null) {
    if (!Number.isFinite(a.minConfidence) || a.minConfidence < 0.05 || a.minConfidence > 0.99) {
      throw new Error('min_confidence 必须在 0.05–0.99 之间。');
    }
    pyArgs.push('--min-conf', String(a.minConfidence));
  }
  const safeStem = (path.basename(imageAbs, path.extname(imageAbs)).replace(/[^0-9A-Za-z_\u4e00-\u9fa5-]+/g, '_').slice(0, 40)) || 'shelf';
  const runsDir = path.join(root, 'outputs', 'plugin_runs');
  await mkdir(runsDir, { recursive: true });
  let outDir = path.join(runsDir, `${safeStem}_${localStamp()}`);
  for (let i = 2; existsSync(outDir) && i < 50; i += 1) outDir = path.join(runsDir, `${safeStem}_${localStamp()}_${i}`);
  await mkdir(outDir, { recursive: true });
  pyArgs.push('--out-dir', outDir);

  await runPython(root, 'scripts/shelf_bin_check.py', pyArgs, exec && exec.signal, 120000);
  const resultPath = path.join(outDir, 'result.json');
  if (!existsSync(resultPath)) throw new Error(`分析脚本没有生成结果文件：${resultPath}`);
  const result = readJson(resultPath);
  const summaryText = formatCheckResult(result);

  // Try to inline the annotated JPEG in the tool result via the attachment service.
  let attachment = null; let imageError = null;
  try {
    const atts = typeof ctx.get === 'function' ? ctx.get('attachments') : undefined;
    if (atts && typeof atts.saveImage === 'function') {
      const buf = await readFile(result.artifacts.annotated_image);
      attachment = await atts.saveImage({ data: new Uint8Array(buf), mediaType: 'image/jpeg', name: 'shelf_annotated.jpg' });
    } else {
      imageError = 'attachments service unavailable';
    }
  } catch (err) {
    imageError = String((err && err.message) || err);
  }
  const value = {
    summary_text: summaryText,
    annotated_image: result.artifacts.annotated_image,
    result_json: result.artifacts.result_json,
  };
  if (attachment) value.image_attachment = attachment;
  else value.image_error = imageError || '附件服务不可用，标注图仅保存为文件。';
  return value;
}

function checkOutput() {
  return {
    schema: {
      type: 'object',
      properties: {
        summary_text: { type: 'string' },
        image_attachment: { type: 'object' },
        image_error: { type: 'string' },
        annotated_image: { type: 'string' },
        result_json: { type: 'string' },
      },
      required: ['summary_text'],
      additionalProperties: true,
    },
    render(_args, value) {
      const blocks = [{ type: 'text', text: value.summary_text }];
      if (value.image_attachment && value.image_attachment.attachmentId) {
        blocks.push({ type: 'image', attachment: value.image_attachment });
      }
      return blocks;
    },
  };
}

/* ----------------------------------------------------------------- retrain */

async function executeRetrain(_args, exec) {
  const root = resolveProject();
  const t0 = Date.now();
  await runPython(root, 'scripts/preprocess.py', [], exec && exec.signal, 120000);
  await runPython(root, 'scripts/train_pile_model.py', [], exec && exec.signal, 300000);
  const metricsPath = path.join(root, 'models/pile_train_metrics.json');
  if (!existsSync(metricsPath)) throw new Error(`训练结束但没有找到指标文件：${metricsPath}`);
  const m = readJson(metricsPath);
  const lines = [];
  lines.push('货架隔间堆头分类器（多件堆叠）已重新训练完成。');
  lines.push(`- 参考图预处理：${m.classes ? m.classes.filter((c) => c !== 'other').length : 4} 个 SKU → 抠图 + 颜色特征画像（outputs/features_skus.png）`);
  lines.push(`- 训练 / 验证样本：${m.train_size} / ${m.val_size}（每个 SKU 多件堆叠合成的增广样本；other 含空隔间/混放/换色难负样本）`);
  lines.push(`- ${m.classes.length} 类验证准确率：${(m.val_accuracy * 100).toFixed(1)}%（epochs ${m.epochs}；classes: ${m.classes.join(', ')}）`);
  if (Array.isArray(m.confusion_matrix)) {
    lines.push('- 混淆矩阵（行=真值，列=预测；列序同上）：');
    for (let i = 0; i < m.confusion_matrix.length; i += 1) lines.push(`  ${m.classes[i]}：${JSON.stringify(m.confusion_matrix[i])}`);
  }
  lines.push(`- 模型权重：${path.join(root, 'models/pile_clf.npz')}`);
  lines.push(`- 耗时：${((Date.now() - t0) / 1000).toFixed(1)} 秒`);
  lines.push('口径提醒：验证集是参考抠图合成的多件堆叠变体，只说明合成堆叠域可分，不代表真实门店准确率；真实照片请用 shelf_check 检查。');
  return lines.join('\n');
}

/* -------------------------------------------------------- web API for the UI */

const API_BASE = '/shelf-inspector/api';
const FAMILY_LABEL = ['红色', '橙色', '黄色', '黄绿', '绿色', '青色', '蓝色', '紫色', '粉色', '白色/浅灰', '黑色/深色'];
const SAMPLE_DEFS = [
  { id: 'bins_anomaly', label: '分格堆叠 · 异常场景（货架 C）', hint: '2 个整堆错放 + 2 个空隔间 · 4 层 × 3 隔间', path: 'data/synthetic/bins_anomaly.jpg', planogram: 'config/planogram_bins.json' },
  { id: 'bins_correct', label: '分格堆叠 · 标准场景（货架 C）', hint: '12 个隔间全部正确 · 每格一堆同款多件', path: 'data/synthetic/bins_correct.jpg', planogram: 'config/planogram_bins.json' },
];

function topColorList(root, skuId) {
  try {
    const p = readJson(path.join(root, 'data', 'refs', skuId, 'profile.json'));
    return (p.family_pct || []).map((pct, i) => ({ name: FAMILY_LABEL[i] || `色系${i}`, pct }))
      .filter((x) => x.pct >= 0.5).sort((a, b) => b.pct - a.pct).slice(0, 4);
  } catch { return []; }
}

export function buildApiStatus() {
  const root = resolveProject();
  const cfg = readJson(path.join(root, 'config', 'skus.json'));
  let metrics = null;
  try { metrics = readJson(path.join(root, 'models', 'pile_train_metrics.json')); } catch { /* model may be untrained */ }
  const skus = cfg.skus.map((s) => ({
    id: s.id, name: s.name, short: s.short, spec: s.spec || '', category: s.category || '',
    colorHint: s.color_hint || '', topColors: topColorList(root, s.id), refOk: existsSync(path.join(root, s.ref_raw)),
  }));
  const planograms = ['config/planogram_bins.json']
    .filter((p) => existsSync(path.join(root, p))).map((p) => {
      const j = readJson(path.join(root, p));
      const rows = (j.rows || []).map((r) => {
        const comps = r.compartments || [];
        const summary = comps.map((c) => `${String(c.id || '').split('-').pop()} ${label(c.sku)}`).join(' ｜ ');
        return { row: r.row, label: r.label || '', slots: comps.length, summary };
      });
      return { path: p, shelfId: j.shelf_id || '', name: j.name || p, rows, slots: rows.reduce((a, r) => a + r.slots, 0), grid: j.grid || null };
    });
  const samples = SAMPLE_DEFS.filter((s) => existsSync(path.join(root, s.path))).map((s) => ({ ...s }));
  const recent = [];
  const runLog = path.join(root, 'logs', 'plugin_runs.jsonl');
  if (existsSync(runLog)) {
    const lines = readFileSync(runLog, 'utf8').trim().split(/\r?\n/).filter(Boolean).slice(-8).reverse();
    for (const l of lines) { try { const j = JSON.parse(l); recent.push({ ts: j.ts, image: path.basename(j.image || ''), detected_slots: j.detected_slots, judgments: j.judgments || {}, layout_reliable: j.layout_reliable !== false }); } catch { /* skip malformed */ } }
  }
  return {
    projectRoot: root, python: pythonCmd(), skus,
    model: metrics ? { present: existsSync(path.join(root, 'models', 'pile_clf.npz')), kind: 'pile', classes: metrics.classes || [], valAccuracy: metrics.val_accuracy, trainSize: metrics.train_size, valSize: metrics.val_size, updatedAt: existsSync(path.join(root, 'models', 'pile_clf.npz')) ? fmtLocal(statSync(path.join(root, 'models', 'pile_clf.npz')).mtime) : null } : null,
    planograms, samples, recent,
  };
}

function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    let size = 0; const chunks = [];
    req.on('data', (chunk) => { size += chunk.length; if (size > limit) { reject(new Error('请求体过大')); try { req.destroy(); } catch { /* ignore */ } return; } chunks.push(chunk); });
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
    req.on('error', reject);
  });
}

function sendJson(res, status, value) {
  try {
    res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' });
    res.end(JSON.stringify(value));
  } catch { try { res.destroy(); } catch { /* ignore */ } }
}

function refuseUnadmitted(ctx, req, res) {
  const connection = typeof ctx.get === 'function' ? ctx.get('connection') : undefined;
  const gate = connection && connection.requestRejection;
  if (typeof gate !== 'function') return false;
  let status;
  try { status = gate.call(connection, req); } catch { status = 403; }
  if (status === undefined) return false;
  sendJson(res, status, { ok: false, error: status === 401 ? '需要先登录 DSH 才能调用本地货架识别服务。' : '这个请求的来源未通过校验，已拒绝。', code: status === 401 ? 'login-required' : 'untrusted-origin' });
  return true;
}

const FEATURE_DIR_REL = 'data/feature_entries';
const FEATURE_STORE_REL = 'data/feature_entries/entries.json';
const FEATURE_USAGE_NOTE = '单张图片不超过 8 MB；支持 JPG / PNG / WebP。全部本地处理，不上传。';

function decodeImageDataUrl(value, label) {
  const m = /^data:(image\/(?:png|jpeg|jpg|webp));base64,([\s\S]+)$/i.exec(String(value || '').trim());
  if (!m) throw new Error(`${label}格式不支持：请上传 JPG / PNG / WebP 图片。`);
  let mime = m[1].toLowerCase(); if (mime === 'image/jpg') mime = 'image/jpeg';
  const buf = Buffer.from(m[2].replace(/\s+/g, ''), 'base64');
  if (!buf.length) throw new Error(`${label}内容为空，请重新选择图片。`);
  if (buf.length > 8 * 1024 * 1024) throw new Error(`${label}超过 8 MB，请压缩后重试。`);
  const ext = mime === 'image/png' ? 'png' : mime === 'image/webp' ? 'webp' : 'jpg';
  return { buf, ext, mime };
}

function readFeatureStore(root) {
  try { return readJson(path.join(root, FEATURE_STORE_REL)); } catch { return { version: 1, updated_at: null, entries: [] }; }
}
async function ensureFeatureStore(root) {
  const storePath = path.join(root, FEATURE_STORE_REL);
  if (existsSync(storePath)) return readFeatureStore(root);
  await runPython(root, 'scripts/shelf_feature_ops.py', ['seed', '--store', storePath, '--dir', path.join(root, FEATURE_DIR_REL)], undefined, 120000);
  return readFeatureStore(root);
}
function publicFeatureEntry(e) {
  const slim = (info) => ({
    dominant: info.dominant, top_colors: info.top_colors, families: info.families,
    width: info.width, height: info.height, feature_dim: info.feature_dim,
    mean_rgb: info.mean_rgb, brightness: info.brightness, saturation: info.saturation,
  });
  return {
    id: e.id, name: e.name, sku: e.sku || null, source: e.source || 'user', created_at: e.created_at,
    consistency: e.consistency,
    product: slim(e.product), slot: slim(e.slot),
    product_url: `${API_BASE}/feature-image?id=${encodeURIComponent(e.id)}&kind=product`,
    slot_url: `${API_BASE}/feature-image?id=${encodeURIComponent(e.id)}&kind=slot`,
  };
}
function familyOverlapPct(a, b) {
  const fa = {}; for (const c of a.families || []) fa[c.name] = c.pct;
  const fb = {}; for (const c of b.families || []) fb[c.name] = c.pct;
  let s = 0; for (const k of Object.keys(fa)) s += Math.min(fa[k] || 0, fb[k] || 0);
  return Math.round(Math.min(100, Math.max(0, s)) * 10) / 10;
}
function featurePythonError(err) {
  const msg = String((err && err.message) || err);
  const m = /\{[\s\S]*\}\s*$/.exec(msg);
  if (m) { try { const j = JSON.parse(m[0]); if (j && j.error) return j.error; } catch { /* fall through */ } }
  return msg;
}

const SHELF_STORE_REL = 'data/shelf_maintenance.json';
const SHELF_SKUS = ['lays_original', 'lays_cucumber', 'oreo_original', 'xiangbala_egg'];
const SHELF_DEFAULT_QTY = { lays_original: 12, lays_cucumber: 12, oreo_original: 8, xiangbala_egg: 20 };
const SHELF_DEFAULT_4X4 = [
  ['lays_original', 'lays_cucumber', 'oreo_original', 'xiangbala_egg'],
  ['xiangbala_egg', 'lays_original', 'lays_cucumber', 'oreo_original'],
  ['lays_cucumber', 'oreo_original', 'xiangbala_egg', 'lays_original'],
  ['oreo_original', 'xiangbala_egg', 'lays_original', 'lays_cucumber'],
];
function makeDemoRows(layers = 4, columns = 4) {
  const names = ['第 1 排货架 · 薯片与卤蛋', '第 2 排货架 · 卤蛋与饼干', '第 3 排货架 · 饼干与薯片', '第 4 排货架 · 综合休食'];
  const rows = [];
  for (let r = 0; r < 4; r += 1) {
    const grid = [];
    for (let li = 0; li < layers; li += 1) {
      const row = [];
      for (let ci = 0; ci < columns; ci += 1) {
        const sku = SHELF_DEFAULT_4X4[li % 4][(ci + r) % 4];
        row.push({ sku, qty: SHELF_DEFAULT_QTY[sku] + (r % 2 === 0 ? 0 : 4) });
      }
      grid.push(row);
    }
    rows.push({ id: 'row_' + (r + 1), name: names[r], layers, columns, grid });
  }
  return rows;
}
function buildDefaultShelfStore(root) {
  const now = fmtLocal(new Date());
  return { version: 2, id: 'store_main', name: '量贩零食店（示例门店）', updated_at: now, rows: makeDemoRows() };
}
function readShelfStore(root) {
  try { return readJson(path.join(root, SHELF_STORE_REL)); } catch { return null; }
}
function ensureShelfStore(root) {
  const p = path.join(root, SHELF_STORE_REL);
  const cur = readShelfStore(root);
  if (cur && cur.version >= 2 && Array.isArray(cur.rows) && cur.rows.length) return cur;
  const store = buildDefaultShelfStore(root);
  try { writeFileSync(p, JSON.stringify(store, null, 1), 'utf8'); } catch { /* read-only fallback */ }
  return store;
}
function publicShelfStore(store) {
  return { version: 2, id: store.id || 'store_main', name: store.name, updated_at: store.updated_at || null,
    rows: (store.rows || []).map((r) => ({ id: r.id, name: r.name, layers: r.layers, columns: r.columns, grid: r.grid })) };
}
function normalizeShelfCell(v, where) {
  if (v === null || v === undefined || v === '' || v === 'empty') return null;
  let sku = null, qty = null;
  if (typeof v === 'string') { sku = v; qty = SHELF_DEFAULT_QTY[v] || 1; }
  else if (typeof v === 'object') {
    if (v.sku === null || v.sku === undefined || v.sku === '' || v.sku === 'empty') return null;
    sku = v.sku; qty = Number(v.qty);
  } else throw new Error(`${where} 的格口内容格式不正确。`);
  if (!SHELF_SKUS.includes(sku)) throw new Error(`${where} 的 SKU「${sku}」未注册，只能选择 ${SHELF_SKUS.join(' / ')} 或空格口。`);
  if (!Number.isInteger(qty) || qty < 1 || qty > 999) throw new Error(`${where} 的数量必须是 1–999 的整数（一个格口里堆放多少件该商品）。`);
  return { sku, qty };
}
function validateShelfBody(body) {
  if (!body || typeof body !== 'object') throw new Error('请求体格式不正确');
  const name = String(body.name || '').trim();
  if (!name) throw new Error('请填写门店名称。');
  if (name.length > 40) throw new Error('门店名称请控制在 40 个字符以内。');
  if (!Array.isArray(body.rows) || body.rows.length < 1 || body.rows.length > 8) throw new Error('门店至少要有 1 排货架，最多 8 排。');
  const rows = [];
  for (let ri = 0; ri < body.rows.length; ri += 1) {
    const r = body.rows[ri];
    if (!r || typeof r !== 'object') throw new Error(`第 ${ri + 1} 排货架格式不正确。`);
    const rname = String(r.name || '').trim(); if (!rname) throw new Error(`请填写第 ${ri + 1} 排货架的名称。`); if (rname.length > 40) throw new Error(`第 ${ri + 1} 排货架名称请控制在 40 个字符以内。`);
    const layers = Number(r.layers), columns = Number(r.columns);
    if (!Number.isInteger(layers) || layers < 1 || layers > 8) throw new Error(`${rname} 的层数必须是 1–8 的整数。`);
    if (!Number.isInteger(columns) || columns < 1 || columns > 8) throw new Error(`${rname} 的每层格口数必须是 1–8 的整数。`);
    if (!Array.isArray(r.grid) || r.grid.length !== layers) throw new Error(`${rname} 的二维网格行数必须等于层数（当前要求 ${layers} 行）。`);
    const grid = [];
    for (let li = 0; li < layers; li += 1) {
      const row = r.grid[li];
      if (!Array.isArray(row) || row.length !== columns) throw new Error(`${rname} 第 L${li + 1} 层的格口数必须等于每层格口数（当前要求 ${columns} 列）。`);
      const norm = [];
      for (let ci = 0; ci < columns; ci += 1) norm.push(normalizeShelfCell(row[ci], `${rname} L${li + 1}-C${ci + 1}`));
      grid.push(norm);
    }
    rows.push({ id: (typeof r.id === 'string' && /^[A-Za-z0-9_-]+$/.test(r.id)) ? r.id : ('row_' + Date.now().toString(36) + '_' + (ri + 1)), name: rname, layers, columns, grid });
  }
  return { name, rows };
}

function registerApi(ctx) {
  const server = typeof ctx.get === 'function' ? ctx.get('webServer') : undefined;
  if (!server || typeof server.register !== 'function') return;
  const add = (sub, handler) => {
    try {
      ctx.effect(() => server.register({
        kind: 'exact', path: API_BASE + sub,
        handler: (req, res) => Promise.resolve(handler(req, res)).catch((err) => sendJson(res, 500, { ok: false, error: String((err && err.message) || err) })),
      }));
    } catch (err) { try { console.warn('[shelf-inspector] route registration failed', sub, err); } catch { /* no console */ } }
  };
  add('/status', async (req, res) => {
    if (refuseUnadmitted(ctx, req, res)) return;
    if (req.method !== 'GET') return sendJson(res, 405, { ok: false, error: '仅支持 GET' });
    try { appendFileSync(path.join(projectRoot(), 'logs', 'ui_access.jsonl'), JSON.stringify({ ts: new Date().toISOString(), event: 'status' }) + '\n'); } catch { /* diagnostics only */ }
    sendJson(res, 200, { ok: true, ...buildApiStatus() });
  });
  add('/check', async (req, res) => {
    if (refuseUnadmitted(ctx, req, res)) return;
    if (req.method !== 'POST') return sendJson(res, 405, { ok: false, error: '仅支持 POST' });
    let body;
    try { body = JSON.parse((await readBody(req, 65536)) || '{}'); } catch { return sendJson(res, 400, { ok: false, error: '请求体不是合法的 JSON' }); }
    if (!body || typeof body !== 'object') return sendJson(res, 400, { ok: false, error: '请求体格式不正确' });
    try {
      const args = { image_path: body.image_path };
      if (typeof body.planogram === 'string' && body.planogram.trim()) args.planogram = body.planogram.trim();
      if (typeof body.min_confidence === 'number' && Number.isFinite(body.min_confidence)) args.min_confidence = body.min_confidence;
      const value = await executeCheck(args, { signal: AbortSignal.timeout(140000) }, ctx);
      const result = readJson(value.result_json);
      const runId = path.basename(path.dirname(value.result_json));
      try { appendFileSync(path.join(projectRoot(), 'logs', 'ui_access.jsonl'), JSON.stringify({ ts: new Date().toISOString(), event: 'check', run_id: runId, image: result.image && result.image.path, judgments: result.summary && result.summary.judgments }) + '\n'); } catch { /* diagnostics only */ }
      sendJson(res, 200, { ok: true, run_id: runId, summary_text: value.summary_text, image_url: `${API_BASE}/image?run=${encodeURIComponent(runId)}`, result });
    } catch (err) { sendJson(res, 400, { ok: false, error: String((err && err.message) || err) }); }
  });
  add('/features', async (req, res) => {
    if (refuseUnadmitted(ctx, req, res)) return;
    const root = projectRoot();
    try {
      if (req.method === 'GET') {
        const store = await ensureFeatureStore(root);
        return sendJson(res, 200, { ok: true, entries: (store.entries || []).map(publicFeatureEntry), usage: FEATURE_USAGE_NOTE });
      }
      if (req.method !== 'POST') return sendJson(res, 405, { ok: false, error: '仅支持 GET / POST' });
      let body;
      try { body = JSON.parse((await readBody(req, 32 * 1024 * 1024)) || '{}'); } catch { return sendJson(res, 400, { ok: false, error: '请求体不是合法的 JSON 或图片过大' }); }
      if (!body || typeof body !== 'object') return sendJson(res, 400, { ok: false, error: '请求体格式不正确' });
      const name = String(body.name || '').trim();
      if (!name) return sendJson(res, 400, { ok: false, error: '请填写商品名称。' });
      if (name.length > 40) return sendJson(res, 400, { ok: false, error: '商品名称请控制在 40 个字符以内。' });
      const product = decodeImageDataUrl(body.product_image, '单个商品特征图');
      const slot = decodeImageDataUrl(body.slot_image, '单个格口特征图');
      await ensureFeatureStore(root);
      const dir = path.join(root, FEATURE_DIR_REL);
      await mkdir(dir, { recursive: true });
      const id = 'user_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 6);
      const pFile = `${id}_product.${product.ext}`; const sFile = `${id}_slot.${slot.ext}`;
      const pAbs = path.join(dir, pFile); const sAbs = path.join(dir, sFile);
      await writeFile(pAbs, product.buf); await writeFile(sAbs, slot.buf);
      const pOut = await runPython(root, 'scripts/shelf_feature_ops.py', ['info', '--image', pAbs], undefined, 60000);
      const sOut = await runPython(root, 'scripts/shelf_feature_ops.py', ['info', '--image', sAbs], undefined, 60000);
      const pInfo = JSON.parse(pOut.stdout.trim()); const sInfo = JSON.parse(sOut.stdout.trim());
      if (!pInfo.ok) throw new Error(featurePythonError(new Error(pOut.stdout)));
      if (!sInfo.ok) throw new Error(featurePythonError(new Error(sOut.stdout)));
      const entry = {
        id, name, sku: null, source: 'user', created_at: fmtLocal(new Date()),
        product_file: pFile, slot_file: sFile, product: pInfo, slot: sInfo,
        consistency: familyOverlapPct(pInfo, sInfo),
      };
      const store = readFeatureStore(root);
      store.entries = [entry, ...(store.entries || [])];
      store.version = 1; store.updated_at = fmtLocal(new Date());
      await writeFile(path.join(root, FEATURE_STORE_REL), JSON.stringify(store, null, 1), 'utf8');
      sendJson(res, 200, { ok: true, entry: publicFeatureEntry(entry), entries: store.entries.map(publicFeatureEntry), usage: FEATURE_USAGE_NOTE });
    } catch (err) { sendJson(res, 400, { ok: false, error: featurePythonError(err) }); }
  });

  add('/feature-image', async (req, res) => {
    if (refuseUnadmitted(ctx, req, res)) return;
    if (req.method !== 'GET') { res.writeHead(405, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end('method not allowed'); return; }
    try {
      const url = new URL(req.url || '/', 'http://localhost');
      const id = url.searchParams.get('id') || ''; const kind = url.searchParams.get('kind') || '';
      if (!/^[A-Za-z0-9_-]+$/.test(id) || (kind !== 'product' && kind !== 'slot')) { res.writeHead(400, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end('bad id or kind'); return; }
      const root = projectRoot(); const store = readFeatureStore(root);
      const entry = (store.entries || []).find((e) => e.id === id);
      if (!entry) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end('entry not found'); return; }
      const file = kind === 'product' ? entry.product_file : entry.slot_file;
      if (!file || !/^[A-Za-z0-9_.-]+$/.test(file)) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end('image not found'); return; }
      const fp = path.join(root, FEATURE_DIR_REL, file);
      if (!existsSync(fp)) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end('image missing on disk'); return; }
      const buf = await readFile(fp); const ext = path.extname(fp).toLowerCase();
      const mime = ext === '.png' ? 'image/png' : ext === '.webp' ? 'image/webp' : 'image/jpeg';
      res.writeHead(200, { 'Content-Type': mime, 'Content-Length': buf.length, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' }); res.end(buf);
    } catch (err) { res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end(String((err && err.message) || err)); }
  });

  add('/validate', async (req, res) => {
    if (refuseUnadmitted(ctx, req, res)) return;
    if (req.method !== 'POST') return sendJson(res, 405, { ok: false, error: '仅支持 POST' });
    try {
      let body;
      try { body = JSON.parse((await readBody(req, 16 * 1024 * 1024)) || '{}'); } catch { return sendJson(res, 400, { ok: false, error: '请求体不是合法的 JSON 或图片过大' }); }
      const img = decodeImageDataUrl(body && body.image, '验证图片');
      const root = projectRoot(); await ensureFeatureStore(root);
      const dir = path.join(root, 'outputs', 'feature_validations'); await mkdir(dir, { recursive: true });
      const fname = `val_${localStamp()}_${Math.random().toString(36).slice(2, 6)}.${img.ext}`; const fp = path.join(dir, fname);
      await writeFile(fp, img.buf);
      const out = await runPython(root, 'scripts/shelf_feature_ops.py', ['validate', '--image', fp, '--store', path.join(root, FEATURE_STORE_REL)], { signal: AbortSignal.timeout(60000) }, 70000);
      let result; try { result = JSON.parse(out.stdout.trim()); } catch { throw new Error('验证脚本返回了无法解析的结果：' + out.stdout.slice(0, 160)); }
      if (!result || result.ok === false) throw new Error((result && result.error) || '验证失败');
      result.image_name = String((body && body.image_name) || '').slice(0, 120) || fname;
      result.saved_as = fp;
      try { appendFileSync(path.join(root, 'logs', 'ui_access.jsonl'), JSON.stringify({ ts: new Date().toISOString(), event: 'validate', predicted: result.predicted, confidence: result.confidence }) + '\n'); } catch { /* diagnostics only */ }
      sendJson(res, 200, { ok: true, ...result });
    } catch (err) { sendJson(res, 400, { ok: false, error: featurePythonError(err) }); }
  });

  add('/store', async (req, res) => {
    if (refuseUnadmitted(ctx, req, res)) return;
    const root = projectRoot();
    try {
      if (req.method === 'GET') {
        const store = ensureShelfStore(root);
        return sendJson(res, 200, { ok: true, store: publicShelfStore(store) });
      }
      if (req.method !== 'POST') return sendJson(res, 405, { ok: false, error: '仅支持 GET / POST' });
      let body;
      try { body = JSON.parse((await readBody(req, 1024 * 1024)) || '{}'); } catch { return sendJson(res, 400, { ok: false, error: '请求体不是合法的 JSON' }); }
      const v = validateShelfBody(body);
      const cur = ensureShelfStore(root); const now = fmtLocal(new Date());
      const seen = new Set();
      const rows = v.rows.map((r, i) => { let id = r.id; if (seen.has(id)) id = 'row_' + Date.now().toString(36) + '_' + i + '_' + Math.random().toString(36).slice(2, 4); seen.add(id); return Object.assign({}, r, { id }); });
      const store = { version: 2, id: cur.id || 'store_main', name: v.name, updated_at: now, rows };
      await mkdir(path.join(root, 'data'), { recursive: true });
      writeFileSync(path.join(root, SHELF_STORE_REL), JSON.stringify(store, null, 1), 'utf8');
      try { appendFileSync(path.join(root, 'logs', 'ui_access.jsonl'), JSON.stringify({ ts: new Date().toISOString(), event: 'store_save', rows: rows.length, cells: rows.reduce((a, r) => a + r.layers * r.columns, 0) }) + '\n'); } catch { /* diagnostics only */ }
      sendJson(res, 200, { ok: true, store: publicShelfStore(store) });
    } catch (err) { sendJson(res, 400, { ok: false, error: String((err && err.message) || err) }); }
  });

  add('/image', async (req, res) => {
    if (refuseUnadmitted(ctx, req, res)) return;
    if (req.method !== 'GET') return sendJson(res, 405, { ok: false, error: '仅支持 GET' });
    try {
      const url = new URL(req.url || '/', 'http://localhost');
      const run = url.searchParams.get('run') || '';
      if (!/^[A-Za-z0-9_-]+$/.test(run)) { res.writeHead(400, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end('bad run id'); return; }
      const file = path.join(projectRoot(), 'outputs', 'plugin_runs', run, 'annotated.jpg');
      if (!existsSync(file)) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end('not found'); return; }
      const buf = await readFile(file);
      res.writeHead(200, { 'Content-Type': 'image/jpeg', 'Content-Length': buf.length, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' });
      res.end(buf);
    } catch (err) { res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' }); res.end(String((err && err.message) || err)); }
  });
}

/* ------------------------------------------------------------------ plugin */

export function apply(ctx) {
  registerApi(ctx);
  const register = (definition) => {
    ctx.effect(() => ctx.tools.register(definition));
  };

  register({
    name: 'shelf_status',
    description: '查看本地货架陈列识别项目（DSH 插件 shelf-inspector）的状态：已注册的精准 SKU 及参考图颜色构成、隔间堆头分类器验证指标与更新时间、分格 planogram（每层隔间及期望 SKU）、最近一次 shelf_check 运行。调用 shelf_check / shelf_retrain 前可先用它确认数据和模型可用。只读，不改文件。',
    parameters: { type: 'object', properties: {}, additionalProperties: false },
    output: {
      schema: { type: 'string' },
      render(_args, value) { return [{ type: 'text', text: value }]; },
    },
    isConcurrencySafe() { return true; },
    async execute(_args, exec) {
      exec.signal.throwIfAborted();
      return buildStatus();
    },
  });

  register({
    name: 'shelf_check',
    description: '按「隔间/堆」识别一张零食货架照片并判定陈列位置（适用于一个分隔里堆着多件同款商品的散堆/堆头货架，不切分单件包装）：自动检测货架层带与竖直分隔板，把每层分成若干隔间；把每个隔间内全部商品像素汇总成颜色构成特征，识别该隔间的主导 SKU（当前：乐事原味、乐事黄瓜味、奥利奥原味、乡巴佬卤蛋金顶黑袋款），再对照分格 planogram 输出 正确 / 错放 / 未检出（空隔间、低置信或混放）。返回中文摘要、标注图（附件服务可用时内联展示）、逐隔间结果文件与运行日志（logs/plugin_runs.jsonl）。全本地 CPU，不上传图片；只适合正面、整齐、均匀分格的货架。',
    parameters: {
      type: 'object',
      properties: {
        image_path: { type: 'string', description: '本地货架照片路径：绝对路径，或相对项目根目录的路径。支持 jpg / jpeg / png / webp / bmp。' },
        planogram: { type: 'string', description: '可选：分格堆叠 planogram JSON 路径（相对项目根目录或绝对），默认 config/planogram_bins.json。格式：rows[].compartments[] 每项 {id, sku}，每层隔间数一致（grid.compartments_per_row）；rows 层数必须等于图片自动检测到的层带数。' },
        min_confidence: { type: 'number', description: '可选：隔间主导 SKU 置信度阈值，默认 0.55，范围 0.05–0.99。低于阈值，或 other（空隔间/混放/非目标）概率高于目标类，或低于阈值时记作未检出（待复核）；已识别但低于 0.85 的隔间会在摘要列为建议复核。' },
      },
      required: ['image_path'],
      additionalProperties: false,
    },
    output: checkOutput(),
    timeoutMs: 150000,
    isConcurrencySafe() { return true; },
    async execute(args, exec) { return executeCheck(args, exec, ctx); },
  });

  register({
    name: 'shelf_retrain',
    description: '仅当用户明确要求重新训练时调用：重新预处理 config/skus.json 中的全部参考图（抠图 + 颜色画像），并训练「隔间堆头分类器」——用每个 SKU 的多件堆叠/叠放合成样本 + other（空隔间/混放/换色）训练 119→48→N 类 MLP（numpy CPU），覆盖 data/refs、models/pile_clf.npz 与 models/pile_train_metrics.json。适合替换/更新参考图或新增 SKU 之后。当前 4 个 SKU + other 类，训练约 55–70 秒。会改写模型、特征画像和训练指标文件。',
    parameters: { type: 'object', properties: {}, additionalProperties: false },
    output: {
      schema: { type: 'string' },
      render(_args, value) { return [{ type: 'text', text: value }]; },
    },
    timeoutMs: 420000,
    isConcurrencySafe() { return false; },
    async execute(args, exec) { return executeRetrain(args, exec); },
  });
}
