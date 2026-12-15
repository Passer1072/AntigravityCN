// Antigravity 简体中文汉化 — Preload 钩子（内联至 preload.js，兼容 Electron sandbox: true）
(function () {
  try {
    if (typeof location === "undefined" || !/^https?:\/\/127\.0\.0\.1:\d+\//.test(location.href)) return;
    const { ipcRenderer } = require("electron");

    // 检测当前沙盒隔离世界是否允许动态执行翻译引擎；若被 CSP 拦截则自动交由主进程 executeJavaScript 兜底
    let canEval = false;
    try {
      canEval = (new Function("return 1"))() === 1;
    } catch (e) {
      canEval = false;
    }
    if (!canEval) return;

    function markPreloadActive() {
      if (document.documentElement) {
        document.documentElement.setAttribute("data-zh-preload", "1");
      }
    }
    markPreloadActive();
    if (!document.documentElement) {
      document.addEventListener("DOMContentLoaded", markPreloadActive, { once: true });
    }

    function applyBundle(bundle) {
      try {
        if (bundle && bundle.enabled && bundle.translatorCode) {
          if (!window.__ZH_CTRL__) {
            (new Function(bundle.translatorCode))();
          }
          if (window.__ZH_CTRL__) {
            markPreloadActive();
            window.__ZH_CTRL__.enable(bundle.dict || {}, bundle.rules || []);
          }
        } else if (window.__ZH_CTRL__) {
          window.__ZH_CTRL__.disable();
        }
      } catch (e) { /* ignore */ }
    }

    // 首帧渲染前同步拉取并启动翻译（零闪烁）
    applyBundle(ipcRenderer.sendSync("zh:get-bundle"));

    // 监听主进程广播的插件开关状态（在插件页点启用/禁用时免重启实时生效）
    ipcRenderer.on("zh:state-changed", (_event, bundle) => applyBundle(bundle));
  } catch (e) { /* ignore */ }
})();
