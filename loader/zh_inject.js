"use strict";
// Antigravity 简体中文汉化 — 轻量宿主加载器（主进程）
// 负责读取 ~/.gemini/config/plugins/antigravity-zh-cn 与 config.json 的启用状态，
// 1. 供 preload.js 在首帧渲染前同步拉取状态与词库（零闪烁）
// 2. 兜底通过 webContents.executeJavaScript 注入（防止 CSP 或特殊视图未走 preload）
// 3. 监听插件开关变化，免重启实时广播到所有 Hub 窗口。
const { app, ipcMain, net, webContents } = require("electron");
const fs = require("fs");
const os = require("os");
const path = require("path");

const PLUGIN_ID = "antigravity-zh-cn";
const CONFIG_DIR = path.join(os.homedir(), ".gemini", "config");
const CONFIG_FILE = path.join(CONFIG_DIR, "config.json");
const PLUGINS_DIR = path.join(CONFIG_DIR, "plugins");
const PLUGIN_DIR = path.join(PLUGINS_DIR, PLUGIN_ID);
const I18N_DIR = path.join(PLUGIN_DIR, "i18n");
const HUB_RE = /^https:\/\/127\.0\.0\.1:\d+\//;

function readJsonSafe(file) {
  try {
    return JSON.parse(fs.readFileSync(file, "utf8"));
  } catch (e) {
    return null;
  }
}

function readTextSafe(file) {
  try {
    return fs.readFileSync(file, "utf8");
  } catch (e) {
    return "";
  }
}

function isPluginEnabled() {
  const manifestPath = path.join(PLUGIN_DIR, "plugin.json");
  const dictPath = path.join(I18N_DIR, "zh_dict.json");
  const translatorPath = path.join(I18N_DIR, "zh_translator.js");
  if (!fs.existsSync(manifestPath) || !fs.existsSync(dictPath) || !fs.existsSync(translatorPath)) {
    return false;
  }
  const cfg = readJsonSafe(CONFIG_FILE);
  const entry = cfg && cfg.plugins && cfg.plugins[PLUGIN_ID];
  if (entry && typeof entry.enabled === "boolean") {
    return entry.enabled;
  }
  const manifest = readJsonSafe(manifestPath);
  if (manifest && manifest.disabled === true) {
    return false;
  }
  return true;
}

function loadBundle() {
  if (!isPluginEnabled()) {
    return { enabled: false };
  }
  const dict = readJsonSafe(path.join(I18N_DIR, "zh_dict.json")) || {};
  const rules = readJsonSafe(path.join(I18N_DIR, "zh_rules.json")) || [];
  const translatorCode = readTextSafe(path.join(I18N_DIR, "zh_translator.js"));
  if (!translatorCode) {
    return { enabled: false };
  }
  return { enabled: true, dict, rules, translatorCode };
}

// 供内联在 preload.js 中的 zh_preload.js 在首帧渲染前同步拉取状态与词库（零闪烁）
ipcMain.on("zh:get-bundle", (event) => {
  try {
    const url = event.sender && typeof event.sender.getURL === "function" ? event.sender.getURL() : "";
    if (!url || HUB_RE.test(url)) {
      event.returnValue = loadBundle();
      return;
    }
  } catch (e) { /* ignore */ }
  event.returnValue = { enabled: false };
});

// 主世界兜底注入 / 状态切换（仅在 preload 隔离世界未接管时生效，避免重复翻译）
function applyFallback(wc, bundle) {
  try {
    if (!wc || wc.isDestroyed() || !HUB_RE.test(wc.getURL())) return;
    if (bundle && bundle.enabled && bundle.translatorCode) {
      const code =
        "(function(){try{" +
        "if(document.documentElement&&document.documentElement.getAttribute('data-zh-preload')==='1')return;" +
        "if(!window.__ZH_CTRL__){" + bundle.translatorCode + "\n}" +
        "if(window.__ZH_CTRL__)window.__ZH_CTRL__.enable(" +
        JSON.stringify(bundle.dict || {}) + "," +
        JSON.stringify(bundle.rules || []) + ");" +
        "}catch(e){}})();";
      wc.executeJavaScript(code).catch(() => {});
    } else {
      const code =
        "(function(){try{" +
        "if(document.documentElement&&document.documentElement.getAttribute('data-zh-preload')==='1')return;" +
        "if(window.__ZH_CTRL__)window.__ZH_CTRL__.disable();" +
        "}catch(e){}})();";
      wc.executeJavaScript(code).catch(() => {});
    }
  } catch (e) { /* ignore */ }
}

app.on("web-contents-created", (_event, wc) => {
  const onReady = () => {
    const bundle = loadBundle();
    if (bundle.enabled) {
      applyFallback(wc, bundle);
    }
  };
  wc.on("dom-ready", onReady);
  wc.on("did-finish-load", onReady);
  wc.on("did-navigate", onReady);
});

// 监听 config.json 与 plugins 目录变化，实时广播插件开关状态
let lastEnabled = isPluginEnabled();
let debounceTimer = null;

function broadcastState(force) {
  const nowEnabled = isPluginEnabled();
  if (!force && nowEnabled === lastEnabled) return;
  lastEnabled = nowEnabled;
  const bundle = loadBundle();
  try {
    const all = webContents.getAllWebContents();
    for (const wc of all) {
      if (!wc.isDestroyed() && HUB_RE.test(wc.getURL())) {
        wc.send("zh:state-changed", bundle);
        applyFallback(wc, bundle);
      }
    }
    console.log("[ZhLoader] Plugin state updated -> enabled:", nowEnabled, force ? "(hot-reload)" : "");
  } catch (e) { /* ignore */ }
}

// ---------- GitHub 词库与引擎静默热更新 ----------
const DEFAULT_REPO = "Passer1072/AntigravityCN";
const DEFAULT_BRANCH = "main";
const HOT_UPDATE_INTERVAL_MS = 6 * 60 * 60 * 1000; // 每 6 小时检查一次

async function fetchTextWithTimeout(url, timeoutMs) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs || 10000);
  try {
    const fn = (net && typeof net.fetch === "function") ? net.fetch.bind(net) : fetch;
    const res = await fn(url, { signal: ctrl.signal, cache: "no-store" });
    if (!res.ok) return null;
    return await res.text();
  } catch (e) {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

async function fetchFromMirrors(repo, branch, relPath) {
  const bust = "?t=" + Date.now();
  const urls = [
    `https://raw.githubusercontent.com/${repo}/${branch}/${relPath}${bust}`,
    `https://cdn.jsdelivr.net/gh/${repo}@${branch}/${relPath}`
  ];
  for (const url of urls) {
    const text = await fetchTextWithTimeout(url, 10000);
    if (text && text.length > 2) return text;
  }
  return null;
}

function writeAtomic(filePath, content) {
  const tmp = filePath + ".tmp";
  fs.writeFileSync(tmp, content, "utf8");
  fs.renameSync(tmp, filePath);
}

let updating = false;
async function checkHotUpdate() {
  if (updating || !isPluginEnabled()) return;
  updating = true;
  try {
    const verFile = path.join(I18N_DIR, "version.json");
    const localMeta = readJsonSafe(verFile) || {};
    const repo = localMeta.repo || DEFAULT_REPO;
    const branch = localMeta.branch || DEFAULT_BRANCH;
    const localVer = localMeta.version || "0.0.0";

    const remoteVerText = await fetchFromMirrors(repo, branch, "plugin/antigravity-zh-cn/i18n/version.json");
    if (!remoteVerText) return;
    let remoteMeta = null;
    try { remoteMeta = JSON.parse(remoteVerText); } catch (e) { return; }
    if (!remoteMeta || !remoteMeta.version || remoteMeta.version === localVer) return;

    console.log(`[ZhLoader] Hot-update available: ${localVer} -> ${remoteMeta.version}`);
    const [dictText, rulesText, trText] = await Promise.all([
      fetchFromMirrors(repo, branch, "plugin/antigravity-zh-cn/i18n/zh_dict.json"),
      fetchFromMirrors(repo, branch, "plugin/antigravity-zh-cn/i18n/zh_rules.json"),
      fetchFromMirrors(repo, branch, "plugin/antigravity-zh-cn/i18n/zh_translator.js")
    ]);
    if (!dictText || !rulesText || !trText) return;
    // 校验 JSON 完整性
    const parsedDict = JSON.parse(dictText);
    const parsedRules = JSON.parse(rulesText);
    if (!parsedDict || typeof parsedDict !== "object" || !Array.isArray(parsedRules)) return;

    writeAtomic(path.join(I18N_DIR, "zh_dict.json"), dictText);
    writeAtomic(path.join(I18N_DIR, "zh_rules.json"), rulesText);
    writeAtomic(path.join(I18N_DIR, "zh_translator.js"), trText);
    writeAtomic(verFile, remoteVerText);

    console.log(`[ZhLoader] Hot-update applied: v${remoteMeta.version} (${Object.keys(parsedDict).length} entries)`);
    broadcastState(true);
  } catch (e) {
    console.warn("[ZhLoader] Hot-update skipped:", e && e.message ? e.message : e);
  } finally {
    updating = false;
  }
}

function scheduleCheck() {
  if (debounceTimer) clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => broadcastState(false), 120);
}

function watchDir(dir) {
  try {
    if (fs.existsSync(dir)) {
      fs.watch(dir, { persistent: false }, () => scheduleCheck());
    }
  } catch (e) { /* ignore */ }
}

app.whenReady().then(() => {
  watchDir(CONFIG_DIR);
  watchDir(PLUGINS_DIR);
  console.log("[ZhLoader] Ready. Plugin enabled:", lastEnabled);
  setTimeout(() => { checkHotUpdate(); }, 5000);
  setInterval(() => { checkHotUpdate(); }, HOT_UPDATE_INTERVAL_MS);
});
