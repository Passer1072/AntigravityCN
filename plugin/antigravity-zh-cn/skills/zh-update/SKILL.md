---
name: zh-update
description: 管理 Antigravity 汉化热更新：开关自动更新、立即检测兼容版本更新或查看当前状态。
---

# Antigravity 汉化热更新管理（/zh-update）

Use the bundled zero-dependency Python CLI at `~/.gemini/config/plugins/antigravity-zh-cn/scripts/zh_update.py` to handle the user's request immediately without asking unnecessary questions:

- **主动检测更新**（如用户直接输入 `/zh-update`、`/zh-update 检测更新`、`/zh-update 更新`）：
  ```powershell
  python "$env:USERPROFILE\.gemini\config\plugins\antigravity-zh-cn\scripts\zh_update.py" --check
  ```
  (On macOS/Linux: `python3 ~/.gemini/config/plugins/antigravity-zh-cn/scripts/zh_update.py --check`)

- **开启自动更新**（如 `/zh-update 开启自动更新`、`/zh-update auto on`）：
  ```powershell
  python "$env:USERPROFILE\.gemini\config\plugins\antigravity-zh-cn\scripts\zh_update.py" --auto-update on
  ```

- **关闭自动更新**（如 `/zh-update 关闭自动更新`、`/zh-update auto off`）：
  ```powershell
  python "$env:USERPROFILE\.gemini\config\plugins\antigravity-zh-cn\scripts\zh_update.py" --auto-update off
  ```

- **查看当前状态**（如 `/zh-update 状态`、`/zh-update status`）：
  ```powershell
  python "$env:USERPROFILE\.gemini\config\plugins\antigravity-zh-cn\scripts\zh_update.py" --status
  ```

Report the command output concisely to the user in Chinese. If an update was applied, mention that the UI hot-reloads automatically without needing to restart Antigravity.
