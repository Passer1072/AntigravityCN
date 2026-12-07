"use strict";
// Antigravity 汉化注入模块 (由 Antigravity汉化开关.exe 安装 / 卸载)
const { app, ipcMain } = require("electron");
const fs = require("fs");
const path = require("path");
let dictObj = {}, rulesArr = [], dictJson = "{}", rulesJson = "[]", script = "";
try {
  dictObj = JSON.parse(fs.readFileSync(path.join(__dirname, "zh_dict.json"), "utf8"));
  dictJson = JSON.stringify(dictObj);
  try {
    rulesArr = JSON.parse(fs.readFileSync(path.join(__dirname, "zh_rules.json"), "utf8"));
    rulesJson = JSON.stringify(rulesArr);
  } catch (e) { /* optional */ }
  script = fs.readFileSync(path.join(__dirname, "zh_translator.js"), "utf8");
  console.log("[ZhInject] Loaded dictionary:", Object.keys(dictObj).length, "entries,", rulesArr.length, "rules");
} catch (e) {
  console.error("[ZhInject] Failed to load dictionary:", e);
}
const HUB = /^https:\/\/127\.0\.0\.1:\d+\//;

// 供 preload.js 在页面首帧渲染前同步拉取词库，彻底避免首次加载闪英文
ipcMain.on("zh:get-bundle", (event) => {
  try {
    const url = event.sender && typeof event.sender.getURL === "function" ? event.sender.getURL() : "";
    if (!url || HUB.test(url)) {
      event.returnValue = { dict: dictObj, rules: rulesArr, script };
      return;
    }
  } catch (e) { /* ignore */ }
  event.returnValue = null;
});

// 兜底注入（针对未走 preload.js 的本地 Hub 视图）
function inject(wc) {
  try {
    if (wc.isDestroyed() || !HUB.test(wc.getURL())) return;
    wc.executeJavaScript("window.__ZH_DICT__=" + dictJson + ";window.__ZH_RULES__=" + rulesJson + ";" + script).catch(() => {});
  } catch (e) { /* ignore */ }
}
app.on("web-contents-created", (_e, wc) => {
  wc.on("dom-ready", () => inject(wc));
  wc.on("did-finish-load", () => inject(wc));
  wc.on("did-navigate", () => inject(wc));
});
