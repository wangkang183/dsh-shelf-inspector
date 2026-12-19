/* Shelf Inspector — Ant Design–style two-tab workspace (client page + sidebar icon).
 * Self-contained React without JSX/build step; uses only require('react').
 * Tabs: 特征录入 (product image + compartment image -> feature info list)
 *       真实验证 (upload image -> SKU confidence + probability distribution)
 */
window.__ModuleLoader__.load({
  id: '@local/shelf-inspector',
  factory(require) {
    'use strict';
    const React = require('react');
    const h = React.createElement;
    const { useState, useEffect, useCallback, useRef } = React;

    const PANEL_ID = 'shelf-inspector';
    const API_BASE = '/shelf-inspector/api';
    const SKU_OPTIONS = [
      { id: 'lays_original', name: '乐事原味' },
      { id: 'lays_cucumber', name: '乐事黄瓜味' },
      { id: 'oreo_original', name: '奥利奥原味' },
      { id: 'xiangbala_egg', name: '乡巴佬卤蛋' },
    ];

    const CSS = `
.si-antd, .si-antd * { box-sizing: border-box; }
.si-antd { height: 100%; min-height: 100%; overflow-y: auto; background: #f5f5f5; color: rgba(0,0,0,.88);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  font-size: 14px; line-height: 1.5714285714; -webkit-font-smoothing: antialiased; }
.si-antd .ad-shell { max-width: 1360px; margin: 0 auto; padding: 20px 24px 48px; }
.si-antd .ad-top { background: #fff; border: 1px solid #f0f0f0; border-radius: 8px; padding: 16px 24px; display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin-bottom: 16px; }
.si-antd .ad-brand { display: flex; align-items: center; gap: 12px; min-width: 0; }
.si-antd .ad-logo { width: 40px; height: 40px; border-radius: 8px; background: #1677ff; color: #fff; display: grid; place-items: center; flex: none; }
.si-antd .ad-title { font-size: 18px; font-weight: 600; line-height: 1.35; color: rgba(0,0,0,.88); }
.si-antd .ad-subtitle { font-size: 12px; color: #8c8c8c; margin-top: 1px; }
.si-antd .ad-top-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.si-antd .ad-tabs-card { background: #fff; border: 1px solid #f0f0f0; border-radius: 8px; overflow: hidden; }
.si-antd .ad-tabs-nav { display: flex; align-items: center; gap: 36px; padding: 0 24px; border-bottom: 1px solid #f0f0f0; overflow-x: auto; }
.si-antd .ad-tab { position: relative; border: 0; background: transparent; color: rgba(0,0,0,.65); font: inherit; font-size: 14px; font-weight: 500; padding: 14px 0; cursor: pointer; display: inline-flex; align-items: center; gap: 7px; white-space: nowrap; transition: color .2s; }
.si-antd .ad-tab:hover { color: #4096ff; }
.si-antd .ad-tab.is-active { color: #1677ff; }
.si-antd .ad-tab.is-active::after { content: ''; position: absolute; left: 0; right: 0; bottom: -1px; height: 2px; background: #1677ff; border-radius: 2px; }
.si-antd .ad-tab svg { flex: none; }
.si-antd .ad-tabs-body { padding: 18px 20px 22px; }
@media (max-width: 720px) { .si-antd .ad-tabs-body { padding: 16px 14px 20px; } .si-antd .ad-tabs-nav { padding: 0 14px; gap: 24px; } .si-antd .ad-shell { padding: 12px 10px 32px; } .si-antd .ad-top { padding: 14px; } }
.si-antd .ad-stack { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
.si-antd .ad-card { background: #fff; border: 1px solid #f0f0f0; border-radius: 8px; padding: 18px 20px; min-width: 0; }
@media (max-width: 720px) { .si-antd .ad-card { padding: 16px 14px; } }
.si-antd .ad-card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 16px; }
.si-antd .ad-card-title { font-size: 16px; font-weight: 600; color: rgba(0,0,0,.88); line-height: 1.4; }
.si-antd .ad-card-desc { font-size: 13px; color: #8c8c8c; margin-top: 3px; }
.si-antd .ad-tag { display: inline-flex; align-items: center; gap: 4px; height: 22px; padding: 0 7px; font-size: 12px; line-height: 20px; border-radius: 4px; border: 1px solid #d9d9d9; background: #fafafa; color: rgba(0,0,0,.65); white-space: nowrap; }
.si-antd .ad-tag.is-blue { background: #e6f4ff; border-color: #91caff; color: #0958d9; }
.si-antd .ad-tag.is-green { background: #f6ffed; border-color: #b7eb8f; color: #389e0d; }
.si-antd .ad-tag.is-orange { background: #fff7e6; border-color: #ffd591; color: #d46b08; }
.si-antd .ad-tag.is-red { background: #fff2f0; border-color: #ffccc7; color: #cf1322; }
.si-antd .ad-tag.is-purple { background: #f9f0ff; border-color: #d3adf7; color: #531dab; }
.si-antd .ad-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex: none; }
.si-antd .ad-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; height: 32px; padding: 0 15px; border-radius: 6px; border: 1px solid #d9d9d9; background: #fff; color: rgba(0,0,0,.88); font: inherit; font-size: 14px; cursor: pointer; white-space: nowrap; transition: all .2s; box-shadow: 0 2px 0 rgba(0,0,0,.02); }
.si-antd .ad-btn:hover:not(:disabled) { color: #4096ff; border-color: #4096ff; }
.si-antd .ad-btn:active:not(:disabled) { color: #0958d9; border-color: #0958d9; }
.si-antd .ad-btn:disabled { cursor: not-allowed; color: rgba(0,0,0,.25); background: rgba(0,0,0,.04); border-color: #d9d9d9; box-shadow: none; }
.si-antd .ad-btn.is-primary { background: #1677ff; border-color: #1677ff; color: #fff; box-shadow: 0 2px 0 rgba(5,145,255,.1); }
.si-antd .ad-btn.is-primary:hover:not(:disabled) { background: #4096ff; border-color: #4096ff; color: #fff; }
.si-antd .ad-btn.is-primary:active:not(:disabled) { background: #0958d9; border-color: #0958d9; }
.si-antd .ad-btn.is-primary:disabled { color: #fff; background: #d9d9d9; border-color: #d9d9d9; }
.si-antd .ad-btn.is-text { border-color: transparent; background: transparent; box-shadow: none; color: #1677ff; padding: 0 7px; height: 28px; }
.si-antd .ad-btn.is-text:hover:not(:disabled) { background: rgba(0,0,0,.04); border-color: transparent; color: #4096ff; }
.si-antd .ad-btn.is-lg { height: 36px; padding: 0 20px; font-size: 15px; }
.si-antd .ad-alert { display: flex; align-items: flex-start; gap: 10px; border: 1px solid #91caff; background: #e6f4ff; border-radius: 8px; padding: 10px 14px; margin-bottom: 16px; }
.si-antd .ad-alert.is-success { border-color: #b7eb8f; background: #f6ffed; }
.si-antd .ad-alert.is-warning { border-color: #ffe58f; background: #fffbe6; }
.si-antd .ad-alert.is-error { border-color: #ffccc7; background: #fff2f0; }
.si-antd .ad-alert-icon { flex: none; margin-top: 2px; display: inline-flex; }
.si-antd .ad-alert.is-info .ad-alert-icon { color: #1677ff; }
.si-antd .ad-alert.is-success .ad-alert-icon { color: #52c41a; }
.si-antd .ad-alert.is-warning .ad-alert-icon { color: #faad14; }
.si-antd .ad-alert.is-error .ad-alert-icon { color: #ff4d4f; }
.si-antd .ad-alert-title { font-size: 14px; color: rgba(0,0,0,.88); font-weight: 500; }
.si-antd .ad-alert-desc { font-size: 13px; color: rgba(0,0,0,.65); margin-top: 1px; }
.si-antd .ad-field-label { font-size: 14px; color: rgba(0,0,0,.88); margin-bottom: 7px; }
.si-antd .ad-required { color: #ff4d4f; margin-left: 2px; }
.si-antd .ad-input, .si-antd .ad-select { width: 100%; height: 36px; border: 1px solid #d9d9d9; border-radius: 6px; padding: 4px 11px; font: inherit; font-size: 14px; color: rgba(0,0,0,.88); background: #fff; outline: none; transition: border-color .2s, box-shadow .2s; }
.si-antd .ad-input:hover, .si-antd .ad-select:hover { border-color: #4096ff; }
.si-antd .ad-input:focus, .si-antd .ad-select:focus { border-color: #1677ff; box-shadow: 0 0 0 2px rgba(5,145,255,.1); }
.si-antd .ad-input::placeholder { color: #bfbfbf; }
.si-antd .ad-select { cursor: pointer; appearance: auto; }
.si-antd .ad-form-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; }
.si-antd .ad-upload-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-top: 16px; }
@media (max-width: 760px) { .si-antd .ad-upload-grid { grid-template-columns: 1fr; } }
.si-antd .ad-upload-box-label { font-size: 14px; margin-bottom: 7px; color: rgba(0,0,0,.88); }
.si-antd .ad-upload { position: relative; border: 1px dashed #d9d9d9; border-radius: 8px; background: #fafafa; min-height: 164px; padding: 14px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; cursor: pointer; transition: border-color .2s, background .2s; outline: none; }
.si-antd .ad-upload:hover, .si-antd .ad-upload:focus-visible, .si-antd .ad-upload.is-drag { border-color: #1677ff; background: #f0f7ff; }
.si-antd .ad-upload.has-file { border-style: solid; border-color: #d9d9d9; background: #fff; padding: 10px; }
.si-antd .ad-upload.has-file:hover { border-color: #4096ff; background: #fff; }
.si-antd .ad-upload-icon { color: #1677ff; display: inline-flex; }
.si-antd .ad-upload-text { font-size: 14px; color: rgba(0,0,0,.88); }
.si-antd .ad-upload-text b { color: #1677ff; font-weight: 500; }
.si-antd .ad-upload-hint { font-size: 12px; color: #8c8c8c; text-align: center; }
.si-antd .ad-upload-preview { display: flex; flex-direction: column; align-items: center; gap: 6px; width: 100%; }
.si-antd .ad-upload-preview img { max-width: 100%; max-height: 112px; border-radius: 6px; border: 1px solid #f0f0f0; object-fit: contain; background: #fafafa; }
.si-antd .ad-upload-filename { font-size: 12px; color: #8c8c8c; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.si-antd .ad-upload-remove { position: absolute; top: 6px; right: 6px; width: 22px; height: 22px; border-radius: 50%; border: 0; background: rgba(0,0,0,.45); color: #fff; font-size: 15px; line-height: 20px; cursor: pointer; display: grid; place-items: center; padding: 0; }
.si-antd .ad-upload-remove:hover { background: #ff4d4f; }
.si-antd .ad-form-actions { display: flex; align-items: center; gap: 10px; margin-top: 18px; flex-wrap: wrap; }
.si-antd .ad-progress { width: 100%; height: 6px; border-radius: 100px; background: #f5f5f5; overflow: hidden; }
.si-antd .ad-progress > i { display: block; height: 100%; border-radius: 100px; background: #1677ff; transition: width .35s ease; }
.si-antd .ad-progress.is-lg { height: 10px; }
.si-antd .ad-progress.is-green > i { background: #52c41a; }
.si-antd .ad-progress.is-orange > i { background: #faad14; }
.si-antd .ad-progress.is-red > i { background: #ff4d4f; }
.si-antd .ad-progress.is-gray > i { background: #bfbfbf; }
.si-antd .ad-progress-row { display: flex; align-items: center; gap: 10px; }
.si-antd .ad-progress-row .ad-progress { flex: 1; }
.si-antd .ad-loading { display: flex; align-items: center; justify-content: center; gap: 10px; color: #8c8c8c; padding: 40px 10px; }
.si-antd .ad-spin { width: 18px; height: 18px; border-radius: 50%; border: 2px solid #e6f4ff; border-top-color: #1677ff; animation: ad-spin .8s linear infinite; }
@keyframes ad-spin { to { transform: rotate(360deg); } }
.si-antd .ad-table-wrap { width: 100%; overflow-x: auto; border: 1px solid #f0f0f0; border-radius: 8px; }
.si-antd table.ad-table { width: 100%; min-width: 846px; border-collapse: separate; border-spacing: 0; font-size: 13px; }
.si-antd .ad-table th { background: #fafafa; color: rgba(0,0,0,.88); font-weight: 500; text-align: left; padding: 10px 8px; border-bottom: 1px solid #f0f0f0; white-space: nowrap; font-size: 12.5px; }
.si-antd .ad-table td { padding: 10px 8px; border-bottom: 1px solid #f0f0f0; vertical-align: middle; }
.si-antd .ad-table tbody tr:last-child td { border-bottom: 0; }
.si-antd .ad-table tbody tr:hover td { background: #fafafa; }
.si-antd .ad-table tbody tr.is-new td { background: #e6f4ff; }
.si-antd .ad-thumb { width: 62px; height: 48px; border-radius: 5px; border: 1px solid #f0f0f0; background: #fafafa; object-fit: contain; display: block; }
.si-antd .ad-sku-name { font-size: 13px; font-weight: 500; color: rgba(0,0,0,.88); display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.si-antd .ad-sku-name .ad-tag { height: 18px; line-height: 16px; padding: 0 4px; font-size: 11px; }
.si-antd .ad-sku-meta { font-size: 11.5px; color: #8c8c8c; margin-top: 2px; line-height: 1.45; }
.si-antd .ad-colors { display: flex; flex-wrap: wrap; gap: 3px; max-width: 182px; }
.si-antd .ad-color-tag { display: inline-flex; align-items: center; gap: 3px; height: 19px; line-height: 17px; padding: 0 4px; font-size: 11px; color: rgba(0,0,0,.72); border: 1px solid #f0f0f0; border-radius: 4px; background: #fafafa; white-space: nowrap; }
.si-antd .ad-color-tag i { width: 7px; height: 7px; border-radius: 2px; display: inline-block; flex: none; }
.si-antd .ad-color-tag b { font-weight: 500; color: rgba(0,0,0,.88); }
.si-antd .ad-empty { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; padding: 42px 12px; color: #8c8c8c; text-align: center; }
.si-antd .ad-empty-title { font-size: 14px; color: rgba(0,0,0,.45); }
.si-antd .ad-empty-desc { font-size: 13px; color: #bfbfbf; max-width: 360px; }
.si-antd .ad-upload-panel { display: flex; flex-direction: column; gap: 14px; }
.si-antd .ad-upload-panel .ad-upload { min-height: 190px; }
.si-antd .ad-upload-panel .ad-upload-preview img { max-height: 150px; }
.si-antd .ad-validate-grid { display: grid; grid-template-columns: 380px minmax(0, 1fr); gap: 16px; align-items: start; }
@media (max-width: 1020px) { .si-antd .ad-validate-grid { grid-template-columns: 1fr; } }
.si-antd .ad-result-top { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin-bottom: 12px; }
.si-antd .ad-result-kicker { font-size: 12px; color: #8c8c8c; margin-bottom: 2px; }
.si-antd .ad-result-pred { font-size: 26px; font-weight: 600; line-height: 1.3; color: rgba(0,0,0,.88); display: flex; align-items: center; gap: 9px; }
.si-antd .ad-result-pred i { width: 13px; height: 13px; border-radius: 50%; display: inline-block; flex: none; box-shadow: 0 0 0 3px rgba(22,119,255,.08); }
.si-antd .ad-result-conf { font-size: 34px; font-weight: 600; line-height: 1.1; font-variant-numeric: tabular-nums; }
.si-antd .ad-result-conf small { font-size: 16px; font-weight: 500; margin-left: 2px; }
.si-antd .ad-result-conf.is-green { color: #389e0d; }
.si-antd .ad-result-conf.is-orange { color: #d46b08; }
.si-antd .ad-result-meta { display: flex; flex-wrap: wrap; gap: 6px 8px; margin-top: 13px; align-items: center; }
.si-antd .ad-verdict-box { margin-top: 16px; border-radius: 8px; padding: 11px 14px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; border: 1px solid #d9d9d9; background: #fafafa; }
.si-antd .ad-verdict-box.is-ok { border-color: #b7eb8f; background: #f6ffed; }
.si-antd .ad-verdict-box.is-bad { border-color: #ffccc7; background: #fff2f0; }
.si-antd .ad-verdict-box.is-warn { border-color: #ffe58f; background: #fffbe6; }
.si-antd .ad-verdict-main { font-size: 14px; font-weight: 500; display: flex; align-items: center; gap: 6px; }
.si-antd .ad-verdict-sub { font-size: 12px; color: #8c8c8c; }
.si-antd .ad-prob-list { display: flex; flex-direction: column; gap: 11px; margin-top: 4px; }
.si-antd .ad-prob-row { display: flex; align-items: center; gap: 10px; font-size: 13px; }
.si-antd .ad-prob-name { width: 160px; flex: none; display: flex; align-items: center; gap: 6px; color: rgba(0,0,0,.88); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.si-antd .ad-prob-name i { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex: none; }
.si-antd .ad-prob-row .ad-progress { flex: 1; }
.si-antd .ad-prob-pct { width: 64px; flex: none; text-align: right; font-variant-numeric: tabular-nums; color: rgba(0,0,0,.88); }
.si-antd .ad-prob-row.is-top .ad-prob-name { font-weight: 600; }
.si-antd .ad-section-label { font-size: 13px; font-weight: 500; color: rgba(0,0,0,.88); margin: 18px 0 10px; display: flex; align-items: center; gap: 6px; }
.si-antd .ad-section-label::before { content: ''; width: 3px; height: 13px; border-radius: 2px; background: #1677ff; display: inline-block; }
.si-antd .ad-match-list { display: flex; flex-direction: column; gap: 8px; }
.si-antd .ad-match-row { display: flex; align-items: center; gap: 10px; font-size: 13px; color: rgba(0,0,0,.65); }
.si-antd .ad-match-row .ad-match-name { width: 140px; flex: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: rgba(0,0,0,.88); }
.si-antd .ad-match-row .ad-progress { flex: 1; }
.si-antd .ad-match-row .ad-match-pct { width: 52px; text-align: right; flex: none; font-variant-numeric: tabular-nums; }
.si-antd .ad-form-tip { font-size: 12px; color: #8c8c8c; line-height: 1.6; }
.si-antd .ad-pending-card { display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; min-height: 360px; gap: 8px; padding: 32px 24px; }
.si-antd .ad-pending-icon { width: 76px; height: 76px; border-radius: 50%; background: #f0f5ff; color: #1677ff; display: grid; place-items: center; margin-bottom: 6px; }
.si-antd .ad-pending-title { font-size: 16px; font-weight: 500; color: rgba(0,0,0,.88); }
.si-antd .ad-pending-desc { font-size: 13px; color: #8c8c8c; max-width: 360px; line-height: 1.65; }
.si-antd .ad-pending-steps { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; margin-top: 8px; }
.si-antd .ad-pending-step { font-size: 12px; color: #8c8c8c; border: 1px solid #f0f0f0; background: #fafafa; border-radius: 6px; padding: 4px 9px; }
`;

    async function api(path, options) {
      let res;
      try { res = await fetch(API_BASE + path, { cache: 'no-store', credentials: 'same-origin', ...options }); }
      catch (e) { throw new Error('无法连接本地货架识别服务：' + ((e && e.message) || e)); }
      const raw = await res.text();
      let data = null;
      try { data = raw ? JSON.parse(raw) : {}; } catch { data = null; }
      if (!res.ok || !data || data.ok === false) {
        throw new Error((data && data.error) || ('服务返回 HTTP ' + res.status));
      }
      return data;
    }

    function readFileDataURL(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ''));
        reader.onerror = () => reject(new Error('读取图片失败，请重新选择文件。'));
        reader.readAsDataURL(file);
      });
    }
    function validateImageFile(file) {
      if (!file) throw new Error('请选择图片文件。');
      const ok = /^image\/(png|jpeg|webp)$/i.test(file.type || '') || /\.(png|jpe?g|webp)$/i.test(file.name || '');
      if (!ok) throw new Error('图片格式不支持：请上传 JPG / PNG / WebP。');
      if (file.size > 8 * 1024 * 1024) throw new Error('单张图片不能超过 8 MB，请压缩后重试。');
      return file;
    }
    function fmtFileSize(n) { return n >= 1024 * 1024 ? (n / 1024 / 1024).toFixed(2) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB'; }
    function pct(v) { const n = Number(v); return Number.isFinite(n) ? (Math.round(n * 10) / 10) : 0; }

    function ShelfIcon(props) {
      const s = (props && props.size) || 20;
      return h('svg', { width: s, height: s, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true },
        h('rect', { x: 3.5, y: 4.5, width: 17, height: 15.5, rx: 2.6 }),
        h('path', { d: 'M3.5 9.5h17M3.5 14.8h17' }),
        h('rect', { x: 5.8, y: 6.3, width: 2.9, height: 2.4, rx: .5 }),
        h('rect', { x: 9.6, y: 6.3, width: 2.9, height: 2.4, rx: .5 }),
        h('rect', { x: 13.4, y: 6.3, width: 2.9, height: 2.4, rx: .5 }),
        h('path', { d: 'M6.4 10.9l1.5 1.7 2.4-2.9' }),
        h('path', { d: 'M13.4 11.8h4.1M13.4 13.5h3.1' }),
        h('path', { d: 'M6.3 16h5.8M6.3 18.4h4.2' }));
    }
    function IconUpload(props) {
      const s = (props && props.size) || 28;
      return h('svg', { width: s, height: s, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true },
        h('path', { d: 'M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5' }),
        h('path', { d: 'M4 15v3.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V15' }));
    }
    function IconInfo(props) {
      const s = (props && props.size) || 16;
      return h('svg', { width: s, height: s, viewBox: '0 0 24 24', fill: 'currentColor', 'aria-hidden': true },
        h('circle', { cx: 12, cy: 12, r: 9, fill: 'currentColor', opacity: .16 }),
        h('circle', { cx: 12, cy: 12, r: 8.2, fill: 'none', stroke: 'currentColor', strokeWidth: 1.5 }),
        h('path', { d: 'M12 10.6v5.2M12 7.6v.2', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', fill: 'none' }));
    }
    function IconCheckCircle(props) {
      const s = (props && props.size) || 16;
      return h('svg', { width: s, height: s, viewBox: '0 0 24 24', fill: 'currentColor', 'aria-hidden': true },
        h('circle', { cx: 12, cy: 12, r: 9 }),
        h('path', { d: 'M7.6 12.2l3 3 5.8-6', fill: 'none', stroke: '#fff', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round' }));
    }
    function IconCloseCircle(props) {
      const s = (props && props.size) || 16;
      return h('svg', { width: s, height: s, viewBox: '0 0 24 24', fill: 'currentColor', 'aria-hidden': true },
        h('circle', { cx: 12, cy: 12, r: 9 }),
        h('path', { d: 'M8.5 8.5l7 7M15.5 8.5l-7 7', fill: 'none', stroke: '#fff', strokeWidth: 2, strokeLinecap: 'round' }));
    }
    function IconWarning(props) {
      const s = (props && props.size) || 16;
      return h('svg', { width: s, height: s, viewBox: '0 0 24 24', fill: 'currentColor', 'aria-hidden': true },
        h('path', { d: 'M12 3.2l9.4 16.2H2.6L12 3.2z', opacity: .92 }),
        h('path', { d: 'M12 9v5M12 16.4v.2', stroke: '#fff', strokeWidth: 1.9, strokeLinecap: 'round', fill: 'none' }));
    }
    function IconPictures(props) {
      const s = (props && props.size) || 16;
      return h('svg', { width: s, height: s, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, 'aria-hidden': true },
        h('rect', { x: 3, y: 5, width: 18, height: 14, rx: 2 }),
        h('circle', { cx: 8.2, cy: 9.6, r: 1.4 }),
        h('path', { d: 'M4 17l5-5 4 4 2.5-2.5L20 17' }));
    }
    function IconShield(props) {
      const s = (props && props.size) || 16;
      return h('svg', { width: s, height: s, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true },
        h('path', { d: 'M12 3l7 3v5.2c0 4.4-2.9 7.8-7 9.8-4.1-2-7-5.4-7-9.8V6l7-3z' }),
        h('path', { d: 'M8.6 12.2l2.3 2.3 4.6-4.8' }));
    }
    function IconEmptyBox(props) {
      const s = (props && props.size) || 64;
      return h('svg', { width: s, height: s, viewBox: '0 0 64 64', fill: 'none', 'aria-hidden': true },
        h('path', { d: 'M10 24l22-11 22 11v23L32 56 10 47V24z', fill: '#fafafa', stroke: '#d9d9d9', strokeWidth: 2, strokeLinejoin: 'round' }),
        h('path', { d: 'M10 24l22 11 22-11M32 35v21', stroke: '#d9d9d9', strokeWidth: 2, strokeLinejoin: 'round' }),
        h('path', { d: 'M22 18l22 11', stroke: '#e8e8e8', strokeWidth: 2 }));
    }

    function Alert(props) {
      const type = props.type || 'info';
      return h('div', { className: 'ad-alert is-' + type, role: type === 'error' || type === 'warning' ? 'alert' : undefined },
        h('span', { className: 'ad-alert-icon' }, type === 'success' ? h(IconCheckCircle) : type === 'error' ? h(IconCloseCircle) : type === 'warning' ? h(IconWarning) : h(IconInfo)),
        h('div', null, props.message ? h('div', { className: 'ad-alert-title' }, props.message) : null, props.description || props.children ? h('div', { className: 'ad-alert-desc' }, props.description || props.children) : null));
    }

    function UploadBox(props) {
      const [drag, setDrag] = useState(false);
      const inputRef = useRef(null);
      const preview = props.previewUrl;
      const file = props.file;
      const open = () => { if (inputRef.current) inputRef.current.click(); };
      const pick = (f) => { if (f) props.onPick(f); };
      return h('div', { className: 'ad-upload-box' },
        h('div', { className: 'ad-upload-box-label' }, props.label, h('span', { className: 'ad-required' }, '*')),
        h('div', {
          className: 'ad-upload' + (preview ? ' has-file' : '') + (drag ? ' is-drag' : ''),
          role: 'button', tabIndex: 0, onClick: open, 'aria-label': '上传' + props.label,
          onKeyDown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } },
          onDragOver: (e) => { e.preventDefault(); setDrag(true); },
          onDragLeave: () => setDrag(false),
          onDrop: (e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]; pick(f); },
        },
          h('input', { ref: inputRef, type: 'file', accept: 'image/png,image/jpeg,image/webp', style: { display: 'none' }, tabIndex: -1,
            onChange: (e) => { const f = e.target.files && e.target.files[0]; if (f) pick(f); e.target.value = ''; } }),
          preview ? h('div', { className: 'ad-upload-preview' },
            h('img', { src: preview, alt: props.label }),
            h('div', { className: 'ad-upload-filename' }, file ? (file.name + ' · ' + fmtFileSize(file.size)) : ''))
            : h(React.Fragment, null,
              h('span', { className: 'ad-upload-icon' }, h(IconUpload, { size: props.small ? 24 : 28 })),
              h('div', { className: 'ad-upload-text' }, h('b', null, '点击上传'), ' 或将图片拖到此处'),
              h('div', { className: 'ad-upload-hint' }, props.hint || '支持 JPG / PNG / WebP，单张 ≤ 8 MB')),
          preview ? h('button', { type: 'button', className: 'ad-upload-remove', title: '移除图片', 'aria-label': '移除' + props.label,
            onClick: (e) => { e.stopPropagation(); props.onClear(); } }, '×') : null));
    }

    function ColorTags(props) {
      const colors = props.colors || [];
      if (!colors.length) return h('span', { className: 'ad-form-tip' }, '—');
      return h('div', { className: 'ad-colors' }, colors.slice(0, props.max || 3).map((c, i) => h('span', { className: 'ad-color-tag', key: c.name + i, title: c.name + ' ' + c.pct + '%' },
        h('i', { style: { background: c.hex } }), c.name, h('b', null, pct(c.pct) + '%'))));
    }

    function Empty(props) {
      return h('div', { className: 'ad-empty' },
        h(IconEmptyBox, { size: props.size || 64 }),
        h('div', { className: 'ad-empty-title' }, props.title || '暂无数据'),
        props.description ? h('div', { className: 'ad-empty-desc' }, props.description) : null);
    }

    function FeatureTable(props) {
      const entries = props.entries || [];
      return h('div', { className: 'ad-table-wrap' },
        h('table', { className: 'ad-table' },
          h('thead', null, h('tr', null,
            h('th', null, '商品名称'),
            h('th', null, '商品特征图'),
            h('th', null, '格口特征图'),
            h('th', null, '商品特征信息'),
            h('th', null, '格口特征信息'),
            h('th', null, '商品 / 格口一致度'),
            h('th', null, '录入时间'))),
          h('tbody', null, entries.map((e) => h('tr', { key: e.id, className: e.id === props.highlightId ? 'is-new' : '' },
            h('td', null,
              h('div', { className: 'ad-sku-name' }, e.name, e.source === 'builtin' ? h('span', { className: 'ad-tag is-blue' }, '内置') : h('span', { className: 'ad-tag is-green' }, '手动录入')),
              h('div', { className: 'ad-sku-meta' }, h('span', { style: { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace' } }, e.id))),
            h('td', null, h('img', { className: 'ad-thumb', src: e.product_url, alt: e.name + ' 商品特征图', loading: 'lazy' })),
            h('td', null, h('img', { className: 'ad-thumb', src: e.slot_url, alt: e.name + ' 格口特征图', loading: 'lazy' })),
            h('td', null,
              h('div', { style: { marginBottom: '5px' } }, h('span', { className: 'ad-tag is-orange' }, '主导色：' + (e.product.dominant || '—'))),
              h(ColorTags, { colors: e.product.top_colors, max: 3 }),
              h('div', { className: 'ad-sku-meta' }, '119 维颜色构成 · ' + e.product.width + '×' + e.product.height)),
            h('td', null,
              h('div', { style: { marginBottom: '5px' } }, h('span', { className: 'ad-tag' }, '主导色：' + (e.slot.dominant || '—'))),
              h(ColorTags, { colors: e.slot.top_colors, max: 3 })),
            h('td', null,
              h('div', { className: 'ad-progress-row' },
                h('div', { className: 'ad-progress ' + (e.consistency >= 80 ? 'is-green' : 'is-orange') }, h('i', { style: { width: Math.max(2, Math.min(100, Number(e.consistency) || 0)) + '%' } })),
                h('span', { style: { width: '44px', textAlign: 'right', fontVariantNumeric: 'tabular-nums' } }, pct(e.consistency) + '%'))),
            h('td', { style: { whiteSpace: 'nowrap', color: '#8c8c8c', fontSize: '12px' } }, e.created_at || '—'))))));
    }

    function RegisterTab(props) {
      const [entries, setEntries] = useState([]);
      const [loading, setLoading] = useState(true);
      const [loadError, setLoadError] = useState('');
      const [name, setName] = useState('');
      const [product, setProduct] = useState({ file: null, previewUrl: '' });
      const [slot, setSlot] = useState({ file: null, previewUrl: '' });
      const [submitting, setSubmitting] = useState(false);
      const [formError, setFormError] = useState('');
      const [success, setSuccess] = useState('');
      const [highlightId, setHighlightId] = useState('');
      const productRef = useRef(product); const slotRef = useRef(slot);
      productRef.current = product; slotRef.current = slot;

      const load = useCallback(async () => {
        setLoading(true);
        try {
          const d = await api('/features');
          setEntries(d.entries || []); setLoadError('');
        } catch (e) { setLoadError(String((e && e.message) || e)); }
        finally { setLoading(false); }
      }, []);
      useEffect(() => { load(); }, [load]);
      useEffect(() => () => {
        if (productRef.current.previewUrl) URL.revokeObjectURL(productRef.current.previewUrl);
        if (slotRef.current.previewUrl) URL.revokeObjectURL(slotRef.current.previewUrl);
      }, []);

      const pickImage = (kind, f) => {
        try {
          validateImageFile(f);
          const url = URL.createObjectURL(f);
          if (kind === 'product') { if (product.previewUrl) URL.revokeObjectURL(product.previewUrl); setProduct({ file: f, previewUrl: url }); }
          else { if (slot.previewUrl) URL.revokeObjectURL(slot.previewUrl); setSlot({ file: f, previewUrl: url }); }
          setFormError(''); setSuccess('');
        } catch (e) { setFormError(String((e && e.message) || e)); }
      };
      const clearImage = (kind) => {
        if (kind === 'product') { if (product.previewUrl) URL.revokeObjectURL(product.previewUrl); setProduct({ file: null, previewUrl: '' }); }
        else { if (slot.previewUrl) URL.revokeObjectURL(slot.previewUrl); setSlot({ file: null, previewUrl: '' }); }
      };
      const resetForm = () => {
        clearImage('product'); clearImage('slot'); setName(''); setFormError(''); setSuccess('');
      };
      const submit = async () => {
        if (submitting) return;
        setFormError(''); setSuccess('');
        const nm = name.trim();
        if (!nm) { setFormError('请填写商品名称。'); return; }
        if (!product.file) { setFormError('请上传单个商品特征图。'); return; }
        if (!slot.file) { setFormError('请上传单个格口特征图。'); return; }
        setSubmitting(true);
        try {
          const productImage = await readFileDataURL(product.file);
          const slotImage = await readFileDataURL(slot.file);
          const d = await api('/features', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ name: nm, product_image: productImage, slot_image: slotImage }) });
          setEntries(d.entries || []); setHighlightId(d.entry && d.entry.id || '');
          setSuccess('已产出「' + nm + '」的商品特征信息，并写入下方列表。');
          clearImage('product'); clearImage('slot'); setName('');
        } catch (e) { setFormError(String((e && e.message) || e)); }
        finally { setSubmitting(false); }
      };

      return h('div', { className: 'ad-stack' },
        h(Alert, { type: 'info', message: '录入规则',
          description: '上传一张单个商品特征图和一张单个格口（堆头）特征图，系统会提取主色构成与 119 维颜色特征，生成一条商品特征信息并保存在下方列表。识别单位是隔间里的一整堆同款商品。' }),
        h('div', { className: 'ad-card' },
          h('div', { className: 'ad-card-head' },
            h('div', null, h('div', { className: 'ad-card-title' }, '新建商品特征'), h('div', { className: 'ad-card-desc' }, '录入单个商品的外观特征 + 它在格口里堆放时的整体特征'))),
          h('div', { className: 'ad-form-grid' },
            h('div', null,
              h('div', { className: 'ad-field-label' }, '商品名称', h('span', { className: 'ad-required' }, '*')),
              h('input', { className: 'ad-input', value: name, onChange: (e) => { setName(e.target.value); setFormError(''); }, placeholder: '例如：乡巴佬卤蛋 金顶黑袋装', maxLength: 40, spellCheck: false, autoComplete: 'off' }))),
          h('div', { className: 'ad-upload-grid' },
            h(UploadBox, { label: '单个商品特征图', hint: '单件包装正面 / 参考图 · JPG / PNG / WebP ≤ 8 MB', file: product.file, previewUrl: product.previewUrl, onPick: (f) => pickImage('product', f), onClear: () => clearImage('product') }),
            h(UploadBox, { label: '单个格口特征图', hint: '一个隔间（整堆商品）的照片或裁剪图', file: slot.file, previewUrl: slot.previewUrl, onPick: (f) => pickImage('slot', f), onClear: () => clearImage('slot') })),
          formError ? h('div', { style: { marginTop: '14px' } }, h(Alert, { type: 'error', message: '无法生成商品特征', description: formError })) : null,
          success ? h('div', { style: { marginTop: '14px' } }, h(Alert, { type: 'success', message: success })) : null,
          h('div', { className: 'ad-form-actions' },
            h('button', { type: 'button', className: 'ad-btn is-primary', disabled: submitting || !name.trim() || !product.file || !slot.file, onClick: submit }, submitting ? '正在提取特征…' : '生成商品特征'),
            h('button', { type: 'button', className: 'ad-btn', disabled: submitting, onClick: resetForm }, '清空'),
            submitting ? h('span', { className: 'ad-spin', 'aria-hidden': true }) : null,
            h('span', { className: 'ad-form-tip' }, '生成后会立即保存并出现在列表中 · 全部本地处理'))),
        h('div', { className: 'ad-card' },
          h('div', { className: 'ad-card-head' },
            h('div', null, h('div', { className: 'ad-card-title' }, '商品特征信息列表'), h('div', { className: 'ad-card-desc' }, '共 ' + entries.length + ' 条 · 内置 4 个 SKU + 手动录入')),
            h('button', { type: 'button', className: 'ad-btn is-text', onClick: load, disabled: loading }, '刷新列表')),
          loadError ? h(Alert, { type: 'error', message: '列表加载失败', description: loadError }) : null,
          loading ? h('div', { className: 'ad-loading' }, h('span', { className: 'ad-spin' }), '正在加载特征列表…')
            : entries.length ? h(FeatureTable, { entries, highlightId })
              : h(Empty, { title: '还没有商品特征信息', description: '填写商品名称并上传两张特征图，生成的商品特征信息会出现在这里。' })));
    }

    function ValidateTab(props) {
      const [file, setFile] = useState({ file: null, previewUrl: '' });
      const [expected, setExpected] = useState('');
      const [busy, setBusy] = useState(false);
      const [error, setError] = useState('');
      const [result, setResult] = useState(null);
      const fileRef = useRef(file); fileRef.current = file;
      useEffect(() => () => { if (fileRef.current.previewUrl) URL.revokeObjectURL(fileRef.current.previewUrl); }, []);

      const pick = (f) => {
        try {
          validateImageFile(f);
          if (file.previewUrl) URL.revokeObjectURL(file.previewUrl);
          setFile({ file: f, previewUrl: URL.createObjectURL(f) }); setError(''); setResult(null);
        } catch (e) { setError(String((e && e.message) || e)); }
      };
      const clear = () => { if (file.previewUrl) URL.revokeObjectURL(file.previewUrl); setFile({ file: null, previewUrl: '' }); setError(''); setResult(null); };
      const run = async () => {
        if (busy) return;
        setError('');
        if (!file.file) { setError('请先上传一张验证图片。'); return; }
        setBusy(true);
        try {
          const image = await readFileDataURL(file.file);
          const d = await api('/validate', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ image, image_name: file.file.name }) });
          setResult(d);
        } catch (e) { setError(String((e && e.message) || e)); setResult(null); }
        finally { setBusy(false); }
      };

      let body = null;
      if (result) {
        const top = result.probabilities && result.probabilities[0] || { name: result.predicted_name, sku: result.predicted, pct: result.confidence, hex: '#8c8c8c' };
        const conf = pct(result.confidence);
        const expOpt = SKU_OPTIONS.find((x) => x.id === expected);
        const expProb = expOpt ? (result.probabilities || []).find((p) => p.sku === expOpt.id) : null;
        const expConf = expProb ? pct(expProb.pct) : 0;
        const verdict = expOpt ? (result.predicted === expOpt.id ? 'ok' : 'bad') : (result.needs_review ? 'warn' : 'ok');
        const verdictColor = conf >= 85 && !result.is_other ? 'is-green' : result.is_other ? 'is-gray' : 'is-orange';
        body = h('div', { className: 'ad-card' },
          h('div', { className: 'ad-card-head' }, h('div', null, h('div', { className: 'ad-card-title' }, '验证结果'), h('div', { className: 'ad-card-desc' }, '本地隔间堆头分类器输出 · 单张图片耗时 ' + (result.latency_ms || 0) + ' ms'))),
          h('div', { className: 'ad-result-top' },
            h('div', null,
              h('div', { className: 'ad-result-kicker' }, '最高置信度预测'),
              h('div', { className: 'ad-result-pred' }, h('i', { style: { background: top.hex || '#1677ff' } }), result.predicted_name || top.name),
              h('div', { className: 'ad-result-meta' },
                result.is_other ? h('span', { className: 'ad-tag is-orange' }, '未识别为非目标 / 混放 / 空隔间')
                  : result.needs_review ? h('span', { className: 'ad-tag is-orange' }, '建议复核') : h('span', { className: 'ad-tag is-green' }, '置信度 ≥ 85%'),
                h('span', { className: 'ad-tag' }, '图片 ' + (result.image ? result.image.width + '×' + result.image.height : '—')),
                h('span', { className: 'ad-tag' }, '主导色 ' + (result.feature && result.feature.dominant || '—')))),
            h('div', null,
              h('div', { className: 'ad-result-kicker', style: { textAlign: 'right' } }, '置信度'),
              h('div', { className: 'ad-result-conf ' + verdictColor }, conf.toFixed(1), h('small', null, '%')))),
          h('div', { className: 'ad-progress is-lg ' + (conf >= 85 && !result.is_other ? 'is-green' : result.is_other ? 'is-gray' : 'is-orange') }, h('i', { style: { width: Math.max(1, Math.min(100, conf)) + '%' } })),
          expOpt ? h('div', { className: 'ad-verdict-box is-' + verdict },
            h('span', { style: { color: verdict === 'ok' ? '#389e0d' : '#cf1322', display: 'inline-flex' } }, verdict === 'ok' ? h(IconCheckCircle, { size: 18 }) : h(IconCloseCircle, { size: 18 })),
            h('div', { style: { flex: 1, minWidth: '200px' } },
              h('div', { className: 'ad-verdict-main' }, verdict === 'ok' ? '与期望一致' : '与期望不一致', h('span', { className: 'ad-tag' }, '期望：' + expOpt.name)),
              h('div', { className: 'ad-verdict-sub' }, '期望 SKU 的置信度：' + expConf.toFixed(1) + '% · 预测 SKU 的置信度：' + conf.toFixed(1) + '%'))) :
            h('div', { className: 'ad-verdict-box' },
              h('span', { style: { color: '#1677ff', display: 'inline-flex' } }, h(IconInfo, { size: 18 })),
              h('div', { className: 'ad-verdict-main' }, result.needs_review ? '最高置信度低于 0.85，建议人工复核' : '未指定期望商品，仅展示模型置信度')),
          result.needs_review && !expOpt ? h('div', { style: { marginTop: '12px' } }, h(Alert, { type: 'warning', message: '建议人工复核', description: result.is_other ? '模型认为这张图更接近“其他 / 未识别”（空隔间、混放或非目标包装）。' : '最高置信度低于 85%，请结合原图复核。' })) : null,
          h('div', { className: 'ad-section-label' }, '各类别置信度（Top 5 类别全部列出）'),
          h('div', { className: 'ad-prob-list' }, (result.probabilities || []).map((p) => h('div', { className: 'ad-prob-row' + (p.sku === top.sku ? ' is-top' : ''), key: p.sku },
            h('div', { className: 'ad-prob-name', title: p.name }, h('i', { style: { background: p.hex || '#bfbfbf' } }), p.name),
            h('div', { className: 'ad-progress ' + (p.sku === top.sku ? (conf >= 85 && !result.is_other ? 'is-green' : 'is-orange') : 'is-gray') }, h('i', { style: { width: Math.max(1, Math.min(100, pct(p.pct))) + '%' } })),
            h('div', { className: 'ad-prob-pct' }, pct(p.pct).toFixed(2) + '%')))),
          (result.matches && result.matches.length) ? h('div', null,
            h('div', { className: 'ad-section-label' }, '特征库相似度（参考）'),
            h('div', { className: 'ad-match-list' }, result.matches.map((m) => h('div', { className: 'ad-match-row', key: m.entry_id },
              h('div', { className: 'ad-match-name', title: m.name }, m.name),
              h('div', { className: 'ad-progress' }, h('i', { style: { width: Math.max(1, Math.min(100, pct(m.similarity))) + '%' } })),
              h('div', { className: 'ad-match-pct' }, pct(m.similarity).toFixed(1) + '%'))))) : null,
          h('div', { className: 'ad-form-tip', style: { marginTop: '14px' } }, '说明：置信度来自隔间堆头分类器对整张上传图片的颜色特征推断；上传单个格口/堆头图片时更可靠。若为整架货架，请使用对话工具 shelf_check 按隔间逐格判断。'));
      } else {
        body = h('div', { className: 'ad-card ad-pending-card' },
          h('div', { className: 'ad-pending-icon' }, h(IconShield, { size: 34 })),
          h('div', { className: 'ad-pending-title' }, '上传一张验证图片，查看置信度'),
          h('div', { className: 'ad-pending-desc' }, '在左侧上传单个格口（堆头）的实拍图或裁剪图，点击「开始验证」。系统会给出预测商品、置信度以及各 SKU 的概率分布。'),
          h('div', { className: 'ad-pending-steps' },
            h('span', { className: 'ad-pending-step' }, '① 上传图片'),
            h('span', { className: 'ad-pending-step' }, '② 选择期望商品（可选）'),
            h('span', { className: 'ad-pending-step' }, '③ 查看置信度')));
      }

      return h('div', { className: 'ad-stack' },
        h(Alert, { type: 'info', message: '真实验证说明',
          description: '上传一张真实验证图片（建议为单个格口 / 堆头区域），系统使用隔间堆头分类器给出各 SKU 的置信度；可选择一个期望商品查看是否一致。图片只在本机处理，不上传。' }),
        h('div', { className: 'ad-validate-grid' },
          h('div', { className: 'ad-card' },
            h('div', { className: 'ad-card-title', style: { marginBottom: '14px' } }, '验证图片'),
            h('div', { className: 'ad-upload-panel' },
              h(UploadBox, { label: '真实验证图片', hint: '单个格口 / 堆头区域实拍图，或裁剪图 · JPG / PNG / WebP ≤ 8 MB', file: file.file, previewUrl: file.previewUrl, onPick: pick, onClear: clear }),
              h('div', null,
                h('div', { className: 'ad-field-label' }, '期望商品（可选）'),
                h('select', { className: 'ad-select', value: expected, onChange: (e) => setExpected(e.target.value), 'aria-label': '选择期望商品' },
                  h('option', { value: '' }, '不指定，只看置信度'),
                  SKU_OPTIONS.map((s) => h('option', { key: s.id, value: s.id }, s.name)))),
              error ? h(Alert, { type: 'error', message: '无法完成验证', description: error }) : null,
              h('div', { className: 'ad-form-actions', style: { marginTop: '2px' } },
                h('button', { type: 'button', className: 'ad-btn is-primary is-lg', style: { width: '100%' }, disabled: busy || !file.file, onClick: run }, busy ? '正在验证…' : '开始验证'),
                busy ? h('span', { className: 'ad-spin', 'aria-hidden': true }) : null),
              h('div', { className: 'ad-form-tip' }, '模型输出包含：预测商品、最高置信度、全部 5 个类别的概率与特征库相似度参考。'))),
          body));
    }

    function ShelfPage() {
      const [tab, setTab] = useState('register');
      return h('div', { className: 'si-antd' },
        h('style', null, CSS),
        h('div', { className: 'ad-shell' },
          h('div', { className: 'ad-top' },
            h('div', { className: 'ad-brand' },
              h('div', { className: 'ad-logo' }, h(ShelfIcon, { size: 24 })),
              h('div', null,
                h('div', { className: 'ad-title' }, '货架陈列识别'),
                h('div', { className: 'ad-subtitle' }, 'Shelf Inspector · 分格堆叠识别 · 本地 CPU 运行'))),
            h('div', { className: 'ad-top-right' },
              h('span', { className: 'ad-tag is-green' }, h('span', { className: 'ad-dot', style: { background: '#52c41a' } }), '本地推理 · 图片不上传'),
              h('span', { className: 'ad-tag' }, '119 维颜色特征'),
              h('span', { className: 'ad-tag is-blue' }, 'v0.4'))),
          h('div', { className: 'ad-tabs-card' },
            h('div', { className: 'ad-tabs-nav', role: 'tablist', 'aria-label': '货架陈列识别功能' },
              h('button', { type: 'button', role: 'tab', 'aria-selected': tab === 'register', className: 'ad-tab' + (tab === 'register' ? ' is-active' : ''), onClick: () => setTab('register') },
                h(IconPictures, { size: 16 }), '特征录入'),
              h('button', { type: 'button', role: 'tab', 'aria-selected': tab === 'validate', className: 'ad-tab' + (tab === 'validate' ? ' is-active' : ''), onClick: () => setTab('validate') },
                h(IconShield, { size: 16 }), '真实验证')),
            h('div', { className: 'ad-tabs-body' }, tab === 'register' ? h(RegisterTab) : h(ValidateTab)))));
    }

    function attempt(label, fn) {
      try { fn(); } catch (err) {
        try { console.warn('[shelf-inspector] ' + label + ' failed', err); } catch { /* no console */ }
      }
    }

    function apply(ctx) {
      attempt('main-panel', () => ctx.slots.inject('main', () => ctx.slots.register({ name: 'main', key: PANEL_ID }, ShelfPage)));
      attempt('sidebar-entry', () => ctx.effect(() => ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({
        name: 'sidebar.panellist', id: PANEL_ID, order: 4, label: () => '货架陈列识别',
      }, function SidebarIcon(p) { return h(ShelfIcon, { size: (p && p.size) || 20 }); }))));
      attempt('first-open', () => {
        const AUTO_KEY = 'shelf-inspector:auto-opened-v4';
        let already = false;
        try { already = window.localStorage.getItem(AUTO_KEY) === '1'; } catch { /* disabled storage */ }
        if (already) return;
        const layout = typeof ctx.get === 'function' ? ctx.get('layout') : undefined;
        if (layout && typeof layout.selectPanel === 'function') {
          layout.selectPanel(PANEL_ID);
          try { window.localStorage.setItem(AUTO_KEY, '1'); } catch { /* selection already happened */ }
        }
      });
    }

    return { inject: ['slots'], apply };
  },
});
