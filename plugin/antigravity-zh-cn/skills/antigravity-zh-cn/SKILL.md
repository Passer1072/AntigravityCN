---
name: antigravity-zh-cn
description: Manage, repair, or customize the Antigravity Simplified Chinese localization plugin and its Electron host loader. Use when the user asks to repair the Chinese localization after an Antigravity update, add/modify UI translations in the Chinese dictionary, or uninstall the localization loader.
---

# Antigravity 简体中文汉化助手

This plugin stores its localization dictionary and translator under `~/.gemini/config/plugins/antigravity-zh-cn/i18n/`:
- `zh_dict.json`: Static English-to-Chinese UI dictionary.
- `zh_rules.json`: Dynamic regex rules `[anchor, regexSource, replacement]`.
- `zh_translator.js`: Reversible DOM translator with live toggle support.

## Common Tasks

1. **Add or edit a translation**:
   - Edit `~/.gemini/config/plugins/antigravity-zh-cn/i18n/zh_dict.json` (UTF-8, `ensure_ascii=False`).
   - Tell the user to toggle the plugin off and back on in the Plugins page to hot-reload the updated dictionary without restarting Antigravity.

2. **Repair host loader after Antigravity auto-update**:
   - Locate `install.py` (in the cloned repo or `~/.gemini/config/plugins/antigravity-zh-cn/scripts/install.py` if present) and run `python install.py --repair-loader` (or ask the user to restart Antigravity after patching `resources/app`).

3. **Uninstall host loader completely**:
   - Run `python install.py --uninstall` to restore `resources/app.asar` from `app.asar.zh_bak` and remove `resources/app`.
