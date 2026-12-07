"use strict";
// Antigravity 简体中文汉化 — Preload 钩子（首帧零闪烁 + 免重启实时切换）
(function () {
  try {
    if (typeof location === "undefined" || !/^https:\/\/127\.0\.0\.1:\d+\//.test(location.href)) return;
    const { ipcRenderer } = require("electron");

    function applyBundle(bundle) {
      try {
        if (bundle && bundle.enabled && bundle.translatorPath) {
          if (!window.__ZH_CTRL__) {
            delete require.cache[require.resolve(bundle.translatorPath)];
            require(bundle.translatorPath);
          }
          if (window.__ZH_CTRL__) {
            window.__ZH_CTRL__.enable(bundle.dict || {}, bundle.rules || []);
          }
        } else if (window.__ZH_CTRL__) {
          window.__ZH_CTRL__.disable();
        }
      } catch (e) { /* ignore */ }
    }

    // 首帧渲染前同步拉取并启动翻译
    applyBundle(ipcRenderer.sendSync("zh:get-bundle"));

    // 监听主进程广播的插件开关状态（在插件页点启用/禁用时免重启实时生效）
    ipcRenderer.on("zh:state-changed", (_event, bundle) => applyBundle(bundle));
  } catch (e) { /* ignore */ }
})();
