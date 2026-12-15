#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Antigravity 简体中文汉化 — 插件 + 轻量底座一键安装/修复/卸载脚本。

仅依赖 Python 3 标准库，支持 Windows / macOS / Linux。

用法:
  python install.py                  # 安装/更新插件与轻量底座（若运行中将自动重启）
  python install.py --agent          # 供 AI 智能体调用：准备好文件后延迟 3 秒平滑重启
  python install.py --no-restart     # 仅安装文件，不重启（需手动重启生效）
  python install.py --repair-loader  # 仅修复 Electron 底座（Antigravity 大版本更新后）
  python install.py --uninstall      # 彻底卸载底座与插件并恢复原版
  python install.py --app-dir <DIR>  # 手动指定 Antigravity 安装目录（含 resources/）
"""
import argparse
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import time

PLUGIN_ID = "antigravity-zh-cn"
LOADER_VER = "2.2.0"


def repo_root():
    return os.path.dirname(os.path.abspath(__file__))


def home_config_dir():
    return os.path.join(os.path.expanduser("~"), ".gemini", "config")


def target_plugin_dir():
    return os.path.join(home_config_dir(), "plugins", PLUGIN_ID)


def find_resources_dir(explicit_app_dir=None):
    sysname = platform.system()
    cands = []
    if explicit_app_dir:
        cands.extend([
            os.path.join(explicit_app_dir, "resources"),
            os.path.join(explicit_app_dir, "Contents", "Resources"),
            explicit_app_dir,
        ])
    if sysname == "Windows":
        local = os.environ.get("LOCALAPPDATA", "")
        pf = os.environ.get("ProgramFiles", "")
        cands.extend([
            os.path.join(local, "Programs", "antigravity", "resources"),
            os.path.join(local, "Programs", "Antigravity", "resources"),
            os.path.join(pf, "Antigravity", "resources"),
        ])
    elif sysname == "Darwin":
        cands.extend([
            "/Applications/Antigravity.app/Contents/Resources",
            os.path.expanduser("~/Applications/Antigravity.app/Contents/Resources"),
        ])
    else:
        cands.extend([
            "/opt/Antigravity/resources",
            "/usr/lib/antigravity/resources",
            os.path.expanduser("~/.local/share/antigravity/resources"),
        ])

    for c in cands:
        if os.path.isfile(os.path.join(c, "app.asar")) or os.path.isfile(os.path.join(c, "app.asar.zh_bak")):
            return c
    raise RuntimeError(
        "未找到 Antigravity 安装目录（resources/app.asar）。请使用 --app-dir 手动指定安装路径。"
    )


def find_exe_path(resources_dir):
    sysname = platform.system()
    if sysname == "Windows":
        exe = os.path.join(os.path.dirname(resources_dir), "Antigravity.exe")
        return exe if os.path.isfile(exe) else None
    if sysname == "Darwin":
        app = os.path.dirname(os.path.dirname(resources_dir))
        return app if app.endswith(".app") else None
    exe = os.path.join(os.path.dirname(resources_dir), "antigravity")
    return exe if os.path.isfile(exe) else None


def extract_asar(asar_path, unpacked_dir, out_dir):
    with open(asar_path, "rb") as f:
        head = f.read(16)
        hsize = struct.unpack("<I", head[4:8])[0]
        slen = struct.unpack("<I", head[12:16])[0]
        header = json.loads(f.read(slen).decode("utf-8"))
        base = 8 + hsize

        def walk(node, rel):
            for name, ent in node.get("files", {}).items():
                p = os.path.join(rel, name)
                dst = os.path.join(out_dir, p)
                if "files" in ent:
                    os.makedirs(dst, exist_ok=True)
                    walk(ent, p)
                elif "link" in ent:
                    continue
                elif ent.get("unpacked"):
                    src = os.path.join(unpacked_dir, p)
                    if os.path.isfile(src):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.copyfile(src, dst)
                else:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    f.seek(base + int(ent["offset"]))
                    remaining = ent["size"]
                    with open(dst, "wb") as o:
                        while remaining > 0:
                            chunk = f.read(min(1 << 20, remaining))
                            if not chunk:
                                break
                            o.write(chunk)
                            remaining -= len(chunk)

        os.makedirs(out_dir, exist_ok=True)
        walk(header, "")


def rmtree_retry(path, retries=8):
    for _ in range(retries):
        if not os.path.exists(path):
            return True
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path):
            return True
        time.sleep(0.4)
    return not os.path.exists(path)


def rename_retry(src, dst, retries=8):
    last_err = None
    for _ in range(retries):
        try:
            if os.path.exists(dst):
                if os.path.isdir(dst):
                    shutil.rmtree(dst, ignore_errors=True)
                else:
                    os.remove(dst)
            os.rename(src, dst)
            return
        except OSError as e:
            last_err = e
            time.sleep(0.4)
    raise RuntimeError(f"无法移动 {src} -> {dst}: {last_err}")


def install_plugin():
    root = repo_root()
    src_plugin = os.path.join(root, "plugin", PLUGIN_ID)
    if not os.path.isdir(src_plugin):
        raise RuntimeError(f"未找到插件源目录: {src_plugin}")
    dst_plugin = target_plugin_dir()
    os.makedirs(os.path.dirname(dst_plugin), exist_ok=True)
    # 保留用户已有的 settings.json（如自动更新开关偏好）
    saved_settings = None
    settings_dst = os.path.join(dst_plugin, "settings.json")
    if os.path.isfile(settings_dst):
        try:
            saved_settings = open(settings_dst, encoding="utf-8").read()
        except Exception:
            saved_settings = None
    if os.path.isdir(dst_plugin):
        shutil.rmtree(dst_plugin, ignore_errors=True)
    shutil.copytree(src_plugin, dst_plugin)
    if saved_settings is not None:
        with open(settings_dst, "w", encoding="utf-8", newline="") as f:
            f.write(saved_settings)

    # 附带安装脚本与底座源码，便于后续通过插件 Skill 一键修复底座
    scripts_dir = os.path.join(dst_plugin, "scripts")
    os.makedirs(os.path.join(scripts_dir, "loader"), exist_ok=True)
    shutil.copyfile(os.path.abspath(__file__), os.path.join(scripts_dir, "install.py"))
    for fn in ("zh_inject.js", "zh_preload.js"):
        src_l = os.path.join(root, "loader", fn)
        if os.path.isfile(src_l):
            shutil.copyfile(src_l, os.path.join(scripts_dir, "loader", fn))

    print(f"[OK] 插件已安装至: {dst_plugin}")


def loader_source_dir():
    root = repo_root()
    for d in (os.path.join(root, "loader"), os.path.join(target_plugin_dir(), "scripts", "loader")):
        if os.path.isfile(os.path.join(d, "zh_inject.js")) and os.path.isfile(os.path.join(d, "zh_preload.js")):
            return d
    raise RuntimeError("未找到底座文件 loader/zh_inject.js 和 loader/zh_preload.js")


def patch_hook(file_path, hook_code):
    src = open(file_path, encoding="utf-8").read()
    if hook_code in src:
        return
    if src.startswith('"use strict";'):
        src = '"use strict";' + hook_code + src[len('"use strict";'):]
    else:
        src = hook_code + "\n" + src
    with open(file_path, "w", encoding="utf-8", newline="") as f:
        f.write(src)


def prepare_loader_staging(resources_dir):
    asar = os.path.join(resources_dir, "app.asar")
    asar_bak = os.path.join(resources_dir, "app.asar.zh_bak")
    unpacked = os.path.join(resources_dir, "app.asar.unpacked")
    tmp_app = os.path.join(resources_dir, "app.zh_tmp")

    src_asar = asar if os.path.isfile(asar) else asar_bak
    if not os.path.isfile(src_asar):
        raise RuntimeError(f"未找到 app.asar: {resources_dir}")

    rmtree_retry(tmp_app)
    print(f"[..] 正在解包 {os.path.basename(src_asar)} ...")
    extract_asar(src_asar, unpacked, tmp_app)

    dist_dir = os.path.join(tmp_app, "dist")
    ldir = loader_source_dir()
    shutil.copyfile(os.path.join(ldir, "zh_inject.js"), os.path.join(dist_dir, "zh_inject.js"))

    patch_hook(os.path.join(dist_dir, "main.js"), 'try{require("./zh_inject.js")}catch(e){}')
    preload_js = os.path.join(dist_dir, "preload.js")
    if os.path.isfile(preload_js):
        # Electron 20+ 默认启用 sandbox: true，preload 中禁止相对路径 require("./zh_preload.js")，
        # 必须将 zh_preload.js 直接内联到 preload.js 头部。
        preload_hook = (
            "/*__ZH_PRELOAD_START__*/\n"
            + open(os.path.join(ldir, "zh_preload.js"), encoding="utf-8").read().strip()
            + "\n/*__ZH_PRELOAD_END__*/\n"
        )
        patch_hook(preload_js, preload_hook)

    st = os.stat(src_asar)
    marker = {
        "mode": "plugin-loader",
        "loader_ver": LOADER_VER,
        "plugin_id": PLUGIN_ID,
        "sig": {"size": st.st_size, "mtime": int(st.st_mtime)},
    }
    with open(os.path.join(tmp_app, "zh_marker.json"), "w", encoding="utf-8") as f:
        json.dump(marker, f, ensure_ascii=False, indent=2)
    return tmp_app


def activate_loader(resources_dir, tmp_app):
    asar = os.path.join(resources_dir, "app.asar")
    asar_bak = os.path.join(resources_dir, "app.asar.zh_bak")
    app_dir = os.path.join(resources_dir, "app")
    if not rmtree_retry(app_dir):
        raise RuntimeError(f"无法清理旧目录 {app_dir}，请先关闭 Antigravity")
    rename_retry(tmp_app, app_dir)
    if os.path.isfile(asar):
        rename_retry(asar, asar_bak)
    print(f"[OK] 轻量底座已激活: {app_dir}")


def kill_antigravity():
    if platform.system() == "Windows":
        subprocess.run(["taskkill", "/F", "/T", "/IM", "Antigravity.exe"],
                       capture_output=True, creationflags=0x08000000)
    elif platform.system() == "Darwin":
        subprocess.run(["pkill", "-x", "Antigravity"], capture_output=True)
    else:
        subprocess.run(["pkill", "-f", "antigravity"], capture_output=True)
    time.sleep(1.5)


def start_antigravity(exe_path):
    if not exe_path:
        return
    if platform.system() == "Windows":
        subprocess.Popen([exe_path], cwd=os.path.dirname(exe_path), creationflags=0x00000008)
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", exe_path])
    else:
        subprocess.Popen([exe_path], start_new_session=True)


def spawn_delayed_swap_windows(resources_dir, exe_path, delay_sec=3):
    """供 AI 智能体在 Antigravity 内部调用：延迟几秒等回复发出后再无缝切换底座并重启。"""
    import tempfile
    ps_file = os.path.join(tempfile.gettempdir(), f"antigravity_zh_swap_{os.getpid()}.ps1")
    lines = [
        "$ErrorActionPreference = 'SilentlyContinue'",
        f"Start-Sleep -Seconds {int(delay_sec)}",
        "Get-Process -Name 'Antigravity' | Stop-Process -Force",
        "for ($i = 0; $i -lt 30; $i++) {",
        "  if (-not (Get-Process -Name 'Antigravity')) { break }",
        "  Start-Sleep -Milliseconds 300",
        "}",
        "Start-Sleep -Milliseconds 600",
        f"$r = '{resources_dir}'",
        "for ($i = 0; $i -lt 20; $i++) {",
        "  try {",
        "    if (Test-Path (Join-Path $r 'app.zh_tmp')) {",
        "      $appDir = Join-Path $r 'app'",
        "      if (Test-Path $appDir) { Remove-Item $appDir -Recurse -Force -ErrorAction Stop }",
        "      Rename-Item (Join-Path $r 'app.zh_tmp') 'app' -Force -ErrorAction Stop",
        "    }",
        "    $asar = Join-Path $r 'app.asar'",
        "    if (Test-Path $asar) {",
        "      $bak = Join-Path $r 'app.asar.zh_bak'",
        "      if (Test-Path $bak) { Remove-Item $bak -Force -ErrorAction Stop }",
        "      Rename-Item $asar 'app.asar.zh_bak' -Force -ErrorAction Stop",
        "    }",
        "    break",
        "  } catch { Start-Sleep -Milliseconds 400 }",
        "}",
    ]
    if exe_path:
        lines.append(f"Start-Process '{exe_path}' -WorkingDirectory '{os.path.dirname(exe_path)}'")
    lines.append(f"Remove-Item '{ps_file}' -Force")

    with open(ps_file, "w", encoding="utf-8-sig") as f:
        f.write("\r\n".join(lines) + "\r\n")

    # 通过 WMI/CIM Win32_Process.Create 拉起，彻底脱离终端/Antigravity 的 Windows Job Object
    # 使用 -EncodedCommand (UTF-16LE Base64) 彻底避免命令行引号转义丢失
    import base64
    cmd_line = f'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{ps_file}"'
    cim_script = (
        f"$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create "
        f"-Arguments @{{ CommandLine = '{cmd_line}' }}; exit [int]$r.ReturnValue"
    )
    enc = base64.b64encode(cim_script.encode("utf-16le")).decode("ascii")
    res = subprocess.run(
        ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-EncodedCommand", enc],
        capture_output=True,
        text=True,
        creationflags=0x08000000,
    )
    if res.returncode != 0:
        print(f"[WARN] CIM 独立进程拉起返回 {res.returncode}: {res.stderr.strip()}")
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", ps_file],
            creationflags=0x00000008 | 0x00000200 | 0x08000000,
            close_fds=True,
        )


def uninstall_all(resources_dir, no_restart=False):
    exe_path = find_exe_path(resources_dir)
    if not no_restart:
        kill_antigravity()
    asar = os.path.join(resources_dir, "app.asar")
    asar_bak = os.path.join(resources_dir, "app.asar.zh_bak")
    app_dir = os.path.join(resources_dir, "app")
    tmp_app = os.path.join(resources_dir, "app.zh_tmp")
    if os.path.isfile(asar_bak):
        if not os.path.isfile(asar):
            rename_retry(asar_bak, asar)
        else:
            os.remove(asar_bak)
    rmtree_retry(tmp_app)
    rmtree_retry(app_dir)
    pdir = target_plugin_dir()
    if os.path.isdir(pdir):
        shutil.rmtree(pdir, ignore_errors=True)
    print("[OK] 已彻底卸载汉化底座与插件，恢复英文原版。")
    if not no_restart and exe_path:
        start_antigravity(exe_path)


def main():
    ap = argparse.ArgumentParser(description="Antigravity 简体中文汉化插件+底座安装器")
    ap.add_argument("--app-dir", help="手动指定 Antigravity 安装目录")
    ap.add_argument("--repair-loader", action="store_true", help="仅修复 Electron 底座")
    ap.add_argument("--uninstall", action="store_true", help="彻底卸载并恢复原版")
    ap.add_argument("--no-restart", action="store_true", help="不自动重启 Antigravity")
    ap.add_argument("--agent", action="store_true", help="AI 智能体模式：准备完毕后延迟 3 秒平滑重启")
    args = ap.parse_args()

    res_dir = find_resources_dir(args.app_dir)
    exe_path = find_exe_path(res_dir)
    print(f"[INFO] 检测到 Antigravity 资源目录: {res_dir}")

    if args.uninstall:
        uninstall_all(res_dir, no_restart=args.no_restart)
        return

    if not args.repair_loader:
        install_plugin()

    tmp_app = prepare_loader_staging(res_dir)

    if args.agent and platform.system() == "Windows":
        spawn_delayed_swap_windows(res_dir, exe_path, delay_sec=5)
        print("[OK] 插件与底座已准备就绪，Antigravity 将在 5 秒后自动重启生效！")
        return

    if not args.no_restart:
        kill_antigravity()
        activate_loader(res_dir, tmp_app)
        start_antigravity(exe_path)
        print("[OK] 安装完成，Antigravity 已重新启动！")
    else:
        try:
            activate_loader(res_dir, tmp_app)
            print("[OK] 安装完成，请重启 Antigravity 生效。")
        except RuntimeError as e:
            print(f"[WARN] 文件已暂存至 {tmp_app}，因 Antigravity 正在运行无法立即替换：{e}")
            print("       请完全退出 Antigravity 后重新运行 python install.py --repair-loader")


if __name__ == "__main__":
    main()
