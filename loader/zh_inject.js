"use strict";
// Antigravity 简体中文汉化 — 轻量宿主加载器（主进程）
// 负责读取 ~/.gemini/config/plugins/antigravity-zh-cn 与 config.json 的启用状态，
// 1. 供 preload.js 在首帧渲染前同步拉取状态与词库（零闪烁）
// 2. 兜底通过 webContents.executeJavaScript 注入（防止 CSP 或特殊视图未走 preload）
// 3. 监听插件开关与词库文件变化，免重启实时广播到所有 Hub 窗口
// 4. 按 Antigravity 当前版本从 GitHub manifest.json 拉取兼容汉化包（支持 settings.json 开关自动更新）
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
const SETTINGS_FILE = path.join(PLUGIN_DIR, "settings.json");
const HUB_RE = /^https?:\/\/127\.0\.0\.1:\d+\//;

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

function writeAtomic(filePath, content) {
  const tmp = filePath + ".tmp";
  fs.writeFileSync(tmp, content, "utf8");
  fs.renameSync(tmp, filePath);
}

function readSettings() {
  const s = readJsonSafe(SETTINGS_FILE) || {};
  return {
    autoUpdate: s.autoUpdate !== false,
    ...s,
  };
}

function saveSettingsPatch(patch) {
  try {
    if (!fs.existsSync(PLUGIN_DIR)) return;
    const cur = readSettings();
    const next = { ...cur, ...patch };
    writeAtomic(SETTINGS_FILE, JSON.stringify(next, null, 2));
  } catch (e) { /* ignore */ }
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

// ---------- 监听开关与词库变化，免重启实时广播 ----------
let lastEnabled = isPluginEnabled();
let debounceTimer = null;
let i18nDebounceTimer = null;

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

// ---------- SemVer 版本匹配 & GitHub 静默热更新 ----------
const DEFAULT_REPO = "Passer1072/AntigravityCN";
const DEFAULT_BRANCH = "main";
const HOT_UPDATE_INTERVAL_MS = 6 * 60 * 60 * 1000;

function parseVer(v) {
  if (!v || typeof v !== "string") return [0, 0, 0];
  const m = v.trim().replace(/^v/i, "").split("-")[0].split(".");
  return [parseInt(m[0], 10) || 0, parseInt(m[1], 10) || 0, parseInt(m[2], 10) || 0];
}

function cmpVer(a, b) {
  const pa = parseVer(a), pb = parseVer(b);
  for (let i = 0; i < 3; i++) {
    if (pa[i] !== pb[i]) return pa[i] > pb[i] ? 1 : -1;
  }
  return 0;
}

function selectCompatibleRelease(manifest, appVer) {
  if (!manifest || !Array.isArray(manifest.releases)) return null;
  const compatible = manifest.releases.filter((r) => {
    if (!r || !r.version) return false;
    if (r.minAppVersion && cmpVer(appVer, r.minAppVersion) < 0) return false;
    if (r.maxAppVersion && cmpVer(appVer, r.maxAppVersion) > 0) return false;
    return true;
  });
  if (compatible.length === 0) return null;
  compatible.sort((a, b) => cmpVer(b.version, a.version));
  return compatible[0];
}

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
  const clean = relPath.replace(/^\/+/, "");
  const bust = "?t=" + Date.now();
  const urls = [
    `https://raw.githubusercontent.com/${repo}/${branch}/${clean}${bust}`,
    `https://cdn.jsdelivr.net/gh/${repo}@${branch}/${clean}`
  ];
  for (const url of urls) {
    const text = await fetchTextWithTimeout(url, 10000);
    if (text && text.length > 2) return text;
  }
  return null;
}

let updating = false;
async function checkHotUpdate(manual) {
  if (updating || !isPluginEnabled()) return;
  const settings = readSettings();
  if (!manual && !settings.autoUpdate) {
    console.log("[ZhLoader] Auto-update is disabled in settings.json; skipping.");
    return;
  }
  updating = true;
  const appVer = (typeof app.getVersion === "function" ? app.getVersion() : "") || "0.0.0";
  const nowIso = new Date().toISOString();
  try {
    const verFile = path.join(I18N_DIR, "version.json");
    const localMeta = readJsonSafe(verFile) || {};
    const repo = localMeta.repo || DEFAULT_REPO;
    const branch = localMeta.branch || DEFAULT_BRANCH;
    const localVer = localMeta.version || "0.0.0";

    const manifestText = await fetchFromMirrors(repo, branch, "plugin/antigravity-zh-cn/i18n/manifest.json");
    if (!manifestText) {
      saveSettingsPatch({ appVersion: appVer, lastCheckedAt: nowIso, lastUpdateStatus: "network-error" });
      return;
    }
    const manifest = JSON.parse(manifestText);
    const best = selectCompatibleRelease(manifest, appVer);
    if (!best) {
      console.log(`[ZhLoader] No compatible release for Antigravity v${appVer}; skipping.`);
      saveSettingsPatch({ appVersion: appVer, lastCheckedAt: nowIso, lastUpdateStatus: "no-compatible-release" });
      return;
    }
    if (cmpVer(best.version, localVer) <= 0) {
      saveSettingsPatch({
        appVersion: appVer,
        lastCheckedAt: nowIso,
        lastUpdateStatus: "up-to-date",
        lastCompatibleVersion: best.version
      });
      return;
    }

    const basePath = (best.basePath || "plugin/antigravity-zh-cn/i18n").replace(/\/+$/, "");
    console.log(`[ZhLoader] Compatible hot-update for Antigravity v${appVer}: ${localVer} -> ${best.version}`);
    const [dictText, rulesText, trText] = await Promise.all([
      fetchFromMirrors(repo, branch, `${basePath}/zh_dict.json`),
      fetchFromMirrors(repo, branch, `${basePath}/zh_rules.json`),
      fetchFromMirrors(repo, branch, `${basePath}/zh_translator.js`)
    ]);
    if (!dictText || !rulesText || !trText) {
      saveSettingsPatch({ appVersion: appVer, lastCheckedAt: nowIso, lastUpdateStatus: "download-failed" });
      return;
    }
    const parsedDict = JSON.parse(dictText);
    const parsedRules = JSON.parse(rulesText);
    if (!parsedDict || typeof parsedDict !== "object" || !Array.isArray(parsedRules)) return;

    writeAtomic(path.join(I18N_DIR, "zh_dict.json"), dictText);
    writeAtomic(path.join(I18N_DIR, "zh_rules.json"), rulesText);
    writeAtomic(path.join(I18N_DIR, "zh_translator.js"), trText);
    writeAtomic(verFile, JSON.stringify({
      version: best.version,
      repo,
      branch,
      minAppVersion: best.minAppVersion || null,
      maxAppVersion: best.maxAppVersion || null,
      updatedAt: best.updatedAt || nowIso
    }, null, 2));

    saveSettingsPatch({
      appVersion: appVer,
      lastCheckedAt: nowIso,
      lastUpdateStatus: `updated:${best.version}`,
      lastCompatibleVersion: best.version
    });
    console.log(`[ZhLoader] Hot-update applied: v${best.version} (${Object.keys(parsedDict).length} entries)`);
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

function scheduleI18nReload() {
  if (i18nDebounceTimer) clearTimeout(i18nDebounceTimer);
  i18nDebounceTimer = setTimeout(() => {
    if (isPluginEnabled()) broadcastState(true);
  }, 250);
}

function watchDir(dir, handler) {
  try {
    if (fs.existsSync(dir)) {
      fs.watch(dir, { persistent: false }, (_ev, fn) => {
        if (fn && String(fn).endsWith(".tmp")) return;
        handler();
      });
    }
  } catch (e) { /* ignore */ }
}

app.whenReady().then(() => {
  watchDir(CONFIG_DIR, scheduleCheck);
  watchDir(PLUGINS_DIR, scheduleCheck);
  watchDir(I18N_DIR, scheduleI18nReload);
  const appVer = (typeof app.getVersion === "function" ? app.getVersion() : "") || "unknown";
  saveSettingsPatch({ appVersion: appVer });
  console.log(`[ZhLoader] Ready. Antigravity v${appVer}, plugin enabled: ${lastEnabled}`);
  setTimeout(() => { checkHotUpdate(false); }, 5000);
  setInterval(() => { checkHotUpdate(false); }, HOT_UPDATE_INTERVAL_MS);
});
