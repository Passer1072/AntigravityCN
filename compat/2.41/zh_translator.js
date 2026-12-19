(function () {
  if (window.__ZH_CTRL__) {
    if (window.__ZH_DICT__) {
      window.__ZH_CTRL__.enable(window.__ZH_DICT__, window.__ZH_RULES__ || []);
    }
    return;
  }

  var D = {};
  var RULES = [];
  var active = false;
  var origText = new WeakMap();
  var origAttrs = new WeakMap();
  var ATTRS = ['placeholder', 'title', 'aria-label', 'alt'];
  var SKIP = { SCRIPT: 1, STYLE: 1, CODE: 1, PRE: 1, TEXTAREA: 1, NOSCRIPT: 1, INPUT: 1 };
  var SKIP_CLS = /(?:^|\s)(?:material-symbols(?:-[\w-]+)?|material-icons(?:-[\w-]+)?|monaco-editor|cm-editor|ProseMirror|xterm)(?:\s|$)/;

  function trDur(s) {
    return s
      .replace(/\b(\d+)\s*days?\b/gi, '$1 天')
      .replace(/\b(\d+)\s*hours?\b/gi, '$1 小时')
      .replace(/\b(\d+)\s*minutes?\b/gi, '$1 分钟')
      .replace(/\b(\d+)\s*seconds?\b/gi, '$1 秒')
      .replace(/,\s*/g, ' ');
  }
  function trPeriod(s) {
    return s
      .replace(/^weekly$/i, '每周')
      .replace(/^(?:5-hour|five[- ]hour)$/i, '5 小时')
      .replace(/^daily$/i, '每日')
      .replace(/^hourly$/i, '每小时')
      .replace(/^monthly$/i, '每月');
  }
  var BUILTIN_RULES = [
    ['Restore ', /^Restore (\d+) cleared$/, '恢复 $1 项已清除'],
    [' changed', /^(\d+) files? changed$/, '$1 个文件已更改'],
    [' conversation', /^(\d+) conversations?$/, '$1 个对话'],
    ['s ago', /^(\d+)s ago$/, '$1 秒前'],
    ['m ago', /^(\d+)m ago$/, '$1 分钟前'],
    ['h ago', /^(\d+)h ago$/, '$1 小时前'],
    ['d ago', /^(\d+)d ago$/, '$1 天前'],
    ['Just now', /^Just now$/, '刚刚'],
    ['Sends immediately', /^(.+?)\s+Sends immediately$/, '$1 立即发送'],
    ['Queues after the turn', /^(.+?)\s+Queues after the turn$/, '$1 当前轮次结束后排队发送'],
    ['On empty prompt, sends next in queue', /^(.+?)\s+On empty prompt, sends next in queue$/, '$1 输入框为空时发送队列中的下一条'],
    ['fully refresh in ', /^You have used some of your (.+?) limit, it will fully refresh in (.+?)\.?$/, function (_, p, t) { return '您已使用部分' + trPeriod(p) + '额度，将在 ' + trDur(t) + ' 后完全刷新。'; }],
    ['not used any of your ', /^You have not used any of your (.+?) limit\.?$/, function (_, p) { return '您尚未使用任何' + trPeriod(p) + '额度。'; }],
    ['reached your ', /^You have reached your (.+?) limit(?:, it will (?:fully )?refresh in (.+?))?\.?$/, function (_, p, t) { return '您已达到' + trPeriod(p) + '额度上限' + (t ? '，将在 ' + trDur(t) + ' 后刷新。' : '。'); }],
    ['Refreshes in ', /^Refreshes in (.+?)\.?$/, function (_, t) { return '将在 ' + trDur(t) + ' 后刷新'; }],
    ['Resets in ', /^Resets in (.+?)\.?$/, function (_, t) { return '将在 ' + trDur(t) + ' 后重置'; }]
  ];

  function compileRules(raw) {
    var out = BUILTIN_RULES.slice();
    if (Array.isArray(raw)) {
      for (var r = 0; r < raw.length; r++) {
        try {
          out.push([raw[r][0], new RegExp(raw[r][1]), raw[r][2]]);
        } catch (e) {}
      }
    }
    return out;
  }

  function tr(s) {
    if (!s) return s;
    if (Object.prototype.hasOwnProperty.call(D, s)) return D[s];
    var m = s.match(/^(\s*)([\s\S]*?)(\s*)$/);
    var core = m[2];
    if (!core) return s;
    if (Object.prototype.hasOwnProperty.call(D, core)) return m[1] + D[core] + m[3];
    for (var i = 0; i < RULES.length; i++) {
      var rule = RULES[i];
      if (rule[0] && core.indexOf(rule[0]) === -1) continue;
      if (rule[1].test(core)) return m[1] + core.replace(rule[1], rule[2]) + m[3];
    }
    return s;
  }

  function skipEl(el) {
    for (var e = el; e && e.nodeType === 1; e = e.parentElement) {
      if (SKIP[e.tagName]) return true;
      if (e.isContentEditable && e.getAttribute('contenteditable') !== null) return true;
      var c = e.className;
      if (typeof c === 'string' && SKIP_CLS.test(c)) return true;
    }
    return false;
  }

  function doText(n) {
    var v = n.nodeValue;
    if (!v || !/[A-Za-z]/.test(v)) return;
    var p = n.parentElement;
    if (!p || skipEl(p)) return;
    var t = tr(v);
    if (t !== v) {
      origText.set(n, v);
      n.nodeValue = t;
    }
  }

  function doAttrs(el) {
    if (el.nodeType !== 1 || (SKIP[el.tagName] && el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA')) return;
    for (var i = 0; i < ATTRS.length; i++) {
      var a = ATTRS[i], v = el.getAttribute(a);
      if (v) {
        var t = tr(v);
        if (t !== v) {
          var saved = origAttrs.get(el);
          if (!saved) { saved = {}; origAttrs.set(el, saved); }
          saved[a] = v;
          el.setAttribute(a, t);
        }
      }
    }
  }

  function walkTranslate(root) {
    if (!root) return;
    if (root.nodeType === 3) return doText(root);
    if (root.nodeType !== 1 && root.nodeType !== 11) return;
    if (root.nodeType === 1) doAttrs(root);
    var w = document.createTreeWalker(root, 5, null);
    var n;
    while ((n = w.nextNode())) {
      if (n.nodeType === 3) doText(n); else doAttrs(n);
    }
  }

  function restoreNode(n) {
    if (n.nodeType === 3) {
      if (origText.has(n)) {
        n.nodeValue = origText.get(n);
        origText.delete(n);
      }
    } else if (n.nodeType === 1) {
      var saved = origAttrs.get(n);
      if (saved) {
        for (var a in saved) {
          if (Object.prototype.hasOwnProperty.call(saved, a)) {
            n.setAttribute(a, saved[a]);
          }
        }
        origAttrs.delete(n);
      }
    }
  }

  function walkRestore(root) {
    if (!root) return;
    restoreNode(root);
    if (root.nodeType !== 1 && root.nodeType !== 11) return;
    var w = document.createTreeWalker(root, 5, null);
    var n;
    while ((n = w.nextNode())) restoreNode(n);
  }

  var mo = new MutationObserver(function (muts) {
    if (!active) return;
    for (var i = 0; i < muts.length; i++) {
      var m = muts[i];
      if (m.type === 'childList') {
        for (var j = 0; j < m.addedNodes.length; j++) walkTranslate(m.addedNodes[j]);
      } else if (m.type === 'characterData') {
        doText(m.target);
      } else if (m.type === 'attributes') {
        doAttrs(m.target);
      }
    }
    mo.takeRecords();
  });

  function enable(dict, rawRules) {
    D = dict || {};
    RULES = compileRules(rawRules);
    active = true;
    var docEl = document.documentElement;
    if (docEl) docEl.setAttribute('data-zh-on', '1');
    mo.disconnect();
    mo.observe(docEl || document, {
      childList: true, subtree: true, characterData: true,
      attributes: true, attributeFilter: ATTRS
    });
    if (document.body) {
      walkTranslate(document.body);
      mo.takeRecords();
    } else {
      document.addEventListener('DOMContentLoaded', function () {
        if (!active) return;
        if (document.documentElement) document.documentElement.setAttribute('data-zh-on', '1');
        walkTranslate(document.body || document.documentElement);
        mo.takeRecords();
      }, { once: true });
    }
  }

  function disable() {
    active = false;
    mo.disconnect();
    mo.takeRecords();
    var docEl = document.documentElement;
    if (docEl) docEl.removeAttribute('data-zh-on');
    walkRestore(document.body || docEl);
  }

  window.__ZH_CTRL__ = {
    enable: enable,
    disable: disable,
    isEnabled: function () { return active; }
  };

  if (window.__ZH_DICT__) {
    enable(window.__ZH_DICT__, window.__ZH_RULES__ || []);
  }
})();
