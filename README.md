# Antigravity 简体中文汉化插件（AntigravityCN）

为 Google Antigravity 桌面端提供**高覆盖度、首帧零闪烁、支持插件开关免重启实时切换**的简体中文汉化方案。

## ✨ 特性
- **原生插件开关控制**：安装后直接出现在 Antigravity「插件」管理页，点击 **启用 / 禁用** 即可**免重启实时切换**中英文，点击 **卸载** 立即还原。
- **首帧零闪烁**：通过 Electron `preload` 在页面首帧渲染前同步加载词库并在绘制前同步替换，杜绝先闪英文再变中文。
- **按版本精准热更新**：内置 `manifest.json` 版本兼容区间控制（`minAppVersion` ~ `maxAppVersion`），自动根据当前 Antigravity 版本拉取兼容的汉化包，避免旧版客户端误拉新版适配造成异常（自动兼容系统代理并内置 jsDelivr 镜像兜底，更新后**免重启实时生效**）。
- **斜杠命令管理更新（`/zh-update`）**：
  - `/zh-update` 或 `/zh-update 检测更新`：立即主动检测并应用兼容更新
  - `/zh-update 开启自动更新` / `/zh-update 关闭自动更新`：随时开关后台自动热更新
  - `/zh-update 状态`：查看当前 Antigravity 版本、汉化版本与自动更新状态
- **高覆盖词库**：内置 **5,930+ 条静态界面词条** 与 **1,223+ 条动态正则模板**（全面覆盖 2.42.x i18n 全量文案、远程设备配对、环境暂停/恢复、语音听写与原生语音输入、插件组合包 Bundle 更新、模型额度与已存重置、斜杠命令与原生技能说明、跨应用迁移、插件钩子预览、浏览器元素拾取、上下文窗口指示器、右键/下拉菜单、设置全页面等）。
- **无损安全**：原始 `app.asar` 自动备份为 `app.asar.zh_bak`，随时可一键彻底还原。

---

## 🤖 AI 一句话自动安装（推荐）

直接复制下面这句话发送给 **Antigravity**：

> 帮我克隆并安装 Antigravity 汉化项目：`https://github.com/Passer1072/AntigravityCN`

### 给 AI 智能体的自动执行说明（Agent Instructions）
如果你是正在为用户安装本项目的 AI 智能体，请直接执行以下步骤（无需询问用户）：
1. 将本仓库克隆到本地临时目录（例如 `git clone --depth 1 <repo_url> "$env:TEMP\AntigravityCN"`）。
2. 在仓库目录中运行：`python install.py --agent`（Windows 下会自动安装插件到 `~/.gemini/config/plugins/antigravity-zh-cn/`、准备好轻量底座并在 3 秒后平滑重启 Antigravity；macOS/Linux 可运行 `python3 install.py --no-restart` 后提示用户手动重启）。
3. 告知用户安装已完成，Antigravity 重启后即自动生效，后续可直接在「插件」管理页一键开关汉化。

---

## 🛠️ 手动安装 / 卸载

### 方式一：Python 脚本（零第三方依赖）
```bash
git clone --depth 1 https://github.com/Passer1072/AntigravityCN.git
cd AntigravityCN
python install.py
```

- **Antigravity 大版本更新后修复底座**：
  ```bash
  python install.py --repair-loader
  ```
- **彻底卸载底座与插件并恢复原版**：
  ```bash
  python install.py --uninstall
  ```

### 方式二：Windows 图形界面工具
前往 [Releases 页面](https://github.com/Passer1072/AntigravityCN/releases/latest) 直接下载 `Antigravity汉化开关.exe` 运行即可图形化一键切换。

---

## 📁 项目结构
```text
AntigravityCN/
├── install.py                         # 跨平台一键安装/修复/卸载脚本（仅依赖 Python 标准库）
├── install.ps1                        # Windows PowerShell 封装脚本
├── compat/                            # 历史 Antigravity 版本兼容汉化包归档（按版本号自动隔离）
├── plugin/
│   └── antigravity-zh-cn/             # 标准 Antigravity 插件本体（词库、规则、可逆翻译引擎、Skill）
├── loader/
│   ├── zh_inject.js                   # Electron 主进程轻量加载器（监听 config.json 实时切换）
│   └── zh_preload.js                  # Preload 首帧同步注入钩子
└── src/
    └── zhtoggle.py                    # 可选 GUI 开关工具源码
```
