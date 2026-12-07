"use strict";
// Antigravity 汉化 Preload 钩子：在页面脚本执行前同步挂载 MutationObserver，消除首次渲染英文闪烁
(function () {
  try {
    if (typeof location === "undefined" || !/^https:\/\/127\.0\.0\.1:\d+\//.test(location.href)) return;
    const { ipcRenderer } = require("electron");
    const bundle = ipcRenderer.sendSync("zh:get-bundle");
    if (!bundle) return;
    window.__ZH_DICT__ = bundle.dict || {};
    window.__ZH_RULES__ = bundle.rules || [];
    require("./zh_translator.js");
  } catch (e) { /* ignore */ }
})();
