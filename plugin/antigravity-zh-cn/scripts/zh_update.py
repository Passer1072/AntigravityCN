#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Antigravity 简体中文汉化 — 版本控制与手动/自动热更新管理工具。

用法:
  python zh_update.py --status                # 查看当前汉化版本、Antigravity 版本与自动更新状态
  python zh_update.py --auto-update on|off    # 开启或关闭启动/定时自动热更新
  python zh_update.py --check                 # 立即从 GitHub 检测并应用与当前 Antigravity 版本兼容的最新汉化包
"""
import argparse
import datetime
import json
import os
import platform
import struct
import time
import urllib.request

PLUGIN_ID = "antigravity-zh-cn"
DEFAULT_REPO = "Passer1072/AntigravityCN"
DEFAULT_BRANCH = "main"


def plugin_dir():
    return os.path.join(os.path.expanduser("~"), ".gemini", "config", "plugins", PLUGIN_ID)


def i18n_dir():
    return os.path.join(plugin_dir(), "i18n")


def settings_file():
    return os.path.join(plugin_dir(), "settings.json")


def version_file():
    return os.path.join(i18n_dir(), "version.json")


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {} if default is None else default


def write_atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def parse_ver(v):
    if not v or not isinstance(v, str):
        return (0, 0, 0)
    parts = v.strip().lstrip("vV").split("-")[0].split(".")
    out = []
    for i in range(3):
        try:
            out.append(int(parts[i]))
        except Exception:
            out.append(0)
    return tuple(out)


def _find_resources_dir():
    if platform.system() == "Windows":
        local = os.environ.get("LOCALAPPDATA", "")
        pf = os.environ.get("ProgramFiles", "")
        cands = [
            os.path.join(local, "Programs", "antigravity", "resources"),
            os.path.join(local, "Programs", "Antigravity", "resources"),
            os.path.join(pf, "Antigravity", "resources"),
        ]
    elif platform.system() == "Darwin":
        cands = ["/Applications/Antigravity.app/Contents/Resources"]
    else:
        cands = ["/opt/Antigravity/resources", "/usr/lib/antigravity/resources"]
    for c in cands:
        if os.path.isfile(os.path.join(c, "app.asar")) or os.path.isfile(os.path.join(c, "app.asar.zh_bak")):
            return c
    return None


def _read_asar_version(asar_path):
    try:
        with open(asar_path, "rb") as f:
            head = f.read(16)
            hsize = struct.unpack("<I", head[4:8])[0]
            slen = struct.unpack("<I", head[12:16])[0]
            header = json.loads(f.read(slen).decode("utf-8"))
            ent = header.get("files", {}).get("package.json")
            if not ent or "offset" not in ent:
                return None
            f.seek(8 + hsize + int(ent["offset"]))
            pkg = json.loads(f.read(ent["size"]).decode("utf-8"))
            return pkg.get("version")
    except Exception:
        return None


def detect_app_version(settings):
    # 若存在原生 app.asar（如 Antigravity 自动更新覆盖后），其版本永远最准确；否则读取已解包 app/package.json 或备份 asar。
    res = _find_resources_dir()
    if res:
        asar = os.path.join(res, "app.asar")
        if os.path.isfile(asar):
            v = _read_asar_version(asar)
            if v:
                return v
        pkg = read_json(os.path.join(res, "app", "package.json"))
        if pkg.get("version"):
            return pkg["version"]
        bak = os.path.join(res, "app.asar.zh_bak")
        if os.path.isfile(bak):
            v = _read_asar_version(bak)
            if v:
                return v
    return settings.get("appVersion") or "0.0.0"


def detect_loader_status():
    res = _find_resources_dir()
    if not res:
        return "未检测到 Antigravity 安装目录"
    asar = os.path.join(res, "app.asar")
    marker = os.path.join(res, "app", "zh_marker.json")
    if os.path.isfile(asar):
        return "需要重装底座（Antigravity 已更新或汉化开关关闭）"
    if os.path.isfile(marker):
        return "已激活"
    return "未激活"


def select_compatible(manifest, app_ver):
    rels = manifest.get("releases") or []
    av = parse_ver(app_ver)
    compat = []
    for r in rels:
        if not isinstance(r, dict) or not r.get("version"):
            continue
        min_v = r.get("minAppVersion")
        max_v = r.get("maxAppVersion")
        if min_v and av < parse_ver(min_v):
            continue
        if max_v and av > parse_ver(max_v):
            continue
        compat.append(r)
    if not compat:
        return None
    compat.sort(key=lambda x: parse_ver(x["version"]), reverse=True)
    return compat[0]


def fetch_from_mirrors(repo, branch, rel_path):
    clean = rel_path.lstrip("/")
    bust = f"?t={int(time.time() * 1000)}"
    urls = [
        f"https://raw.githubusercontent.com/{repo}/{branch}/{clean}{bust}",
        f"https://cdn.jsdelivr.net/gh/{repo}@{branch}/{clean}",
    ]
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AntigravityCN-Updater/1.1"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                if resp.status == 200:
                    data = resp.read().decode("utf-8")
                    if len(data) > 2:
                        return data
        except Exception:
            continue
    return None


def cmd_status():
    s = read_json(settings_file())
    v = read_json(version_file())
    app_ver = detect_app_version(s)
    auto = s.get("autoUpdate", True)
    print(f"Antigravity 版本 : {app_ver}")
    print(f"当前汉化包版本   : {v.get('version', '未知')}")
    print(f"兼容版本范围     : {v.get('minAppVersion', '*')} ~ {v.get('maxAppVersion', '*')}")
    print(f"底座状态         : {detect_loader_status()}")
    print(f"自动热更新       : {'已开启' if auto else '已关闭'}")
    print(f"更新源           : {v.get('repo', DEFAULT_REPO)} ({v.get('branch', DEFAULT_BRANCH)})")
    if s.get("lastCheckedAt"):
        print(f"上次检测时间     : {s['lastCheckedAt']} ({s.get('lastUpdateStatus', '')})")


def cmd_auto_update(val):
    s = read_json(settings_file())
    enabled = val.lower() in ("on", "true", "1", "yes", "enable")
    s["autoUpdate"] = enabled
    write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
    print(f"[OK] 自动热更新已{'开启' if enabled else '关闭'}。")


def cmd_check(force=False):
    s = read_json(settings_file())
    v = read_json(version_file())
    app_ver = detect_app_version(s)
    local_ver = v.get("version", "0.0.0")
    repo = v.get("repo", DEFAULT_REPO)
    branch = v.get("branch", DEFAULT_BRANCH)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    print(f"[..] 正在检测与 Antigravity v{app_ver} 兼容的汉化更新（来源: {repo}）...")
    manifest_text = fetch_from_mirrors(repo, branch, "plugin/antigravity-zh-cn/i18n/manifest.json")
    if not manifest_text:
        s.update({"appVersion": app_ver, "lastCheckedAt": now_iso, "lastUpdateStatus": "network-error"})
        write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
        print("[ERR] 无法连接 GitHub / jsDelivr，请检查网络或代理设置。")
        return

    manifest = json.loads(manifest_text)
    best = select_compatible(manifest, app_ver)
    if not best:
        s.update({"appVersion": app_ver, "lastCheckedAt": now_iso, "lastUpdateStatus": "no-compatible-release"})
        write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
        latest_all = sorted(manifest.get("releases") or [], key=lambda x: parse_ver(x.get("version", "")), reverse=True)
        hint = f"（仓库最新版本 {latest_all[0]['version']} 仅适配 {latest_all[0].get('minAppVersion')}~{latest_all[0].get('maxAppVersion')}）" if latest_all else ""
        print(f"[INFO] 暂无适配当前 Antigravity v{app_ver} 的远程版本，已自动跳过以防出错{hint}。")
        return

    remote_ver = best["version"]
    if not force and parse_ver(remote_ver) <= parse_ver(local_ver):
        s.update({"appVersion": app_ver, "lastCheckedAt": now_iso, "lastUpdateStatus": "up-to-date", "lastCompatibleVersion": remote_ver})
        write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
        print(f"[OK] 当前已是适配 Antigravity v{app_ver} 的最新汉化版本（v{local_ver}）。")
        return

    base_path = (best.get("basePath") or "plugin/antigravity-zh-cn/i18n").rstrip("/")
    print(f"[..] 发现兼容新版本 v{remote_ver}（当前 v{local_ver}），正在下载...")
    dict_text = fetch_from_mirrors(repo, branch, f"{base_path}/zh_dict.json")
    rules_text = fetch_from_mirrors(repo, branch, f"{base_path}/zh_rules.json")
    tr_text = fetch_from_mirrors(repo, branch, f"{base_path}/zh_translator.js")
    if not (dict_text and rules_text and tr_text):
        s.update({"appVersion": app_ver, "lastCheckedAt": now_iso, "lastUpdateStatus": "download-failed"})
        write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
        print("[ERR] 下载更新文件失败，未修改本地词库。")
        return

    parsed_dict = json.loads(dict_text)
    parsed_rules = json.loads(rules_text)
    if not isinstance(parsed_dict, dict) or not isinstance(parsed_rules, list):
        print("[ERR] 远程文件格式校验失败，已取消更新。")
        return

    write_atomic(os.path.join(i18n_dir(), "zh_dict.json"), dict_text)
    write_atomic(os.path.join(i18n_dir(), "zh_rules.json"), rules_text)
    write_atomic(os.path.join(i18n_dir(), "zh_translator.js"), tr_text)
    write_atomic(version_file(), json.dumps({
        "version": remote_ver,
        "repo": repo,
        "branch": branch,
        "minAppVersion": best.get("minAppVersion"),
        "maxAppVersion": best.get("maxAppVersion"),
        "updatedAt": best.get("updatedAt") or now_iso,
    }, ensure_ascii=False, indent=2))

    s.update({
        "appVersion": app_ver,
        "lastCheckedAt": now_iso,
        "lastUpdateStatus": f"updated:{remote_ver}",
        "lastCompatibleVersion": remote_ver,
    })
    write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
    print(f"[OK] 热更新成功：v{local_ver} -> v{remote_ver}（{len(parsed_dict)} 条词库，{len(parsed_rules)} 条规则），界面已免重启自动刷新！")
    if best.get("notes"):
        print(f"     更新说明: {best['notes']}")
    if "需要重装底座" in detect_loader_status():
        print("[提示] 检测到 Antigravity 已更新，底座需要重建后汉化才能生效：")
        print("       可运行 `python ~/.gemini/config/plugins/antigravity-zh-cn/scripts/install.py --repair-loader --agent` 或打开 Antigravity汉化开关.exe 一键修复。")


def main():
    ap = argparse.ArgumentParser(description="Antigravity 汉化热更新管理工具")
    ap.add_argument("--status", action="store_true", help="查看当前状态")
    ap.add_argument("--check", action="store_true", help="主动检测并应用兼容更新")
    ap.add_argument("--force", action="store_true", help="强制重新拉取当前兼容版本")
    ap.add_argument("--auto-update", choices=["on", "off"], help="开启或关闭自动热更新")
    args = ap.parse_args()

    if args.auto_update:
        cmd_auto_update(args.auto_update)
    elif args.check:
        cmd_check(force=args.force)
    else:
        cmd_status()


if __name__ == "__main__":
    main()
