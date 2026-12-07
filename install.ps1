# Antigravity 简体中文汉化 — Windows 一键安装脚本
param(
    [switch]$Agent,
    [switch]$Uninstall,
    [switch]$NoRestart
)
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pyArgs = @((Join-Path $dir "install.py"))
if ($Agent) { $pyArgs += "--agent" }
if ($Uninstall) { $pyArgs += "--uninstall" }
if ($NoRestart) { $pyArgs += "--no-restart" }
python @pyArgs
