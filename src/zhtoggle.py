# -*- coding: utf-8 -*-
"""Antigravity 简体中文汉化 — 图形化一键开关 & 版本控制热更新工具。

特性:
1. 一键安装/卸载「轻量底座 + 标准 Antigravity 插件」（原版 app.asar 备份为 app.asar.zh_bak，关闭即无损还原）。
2. 自动识别当前 Antigravity 版本，按 GitHub manifest.json 的 minAppVersion~maxAppVersion 匹配拉取兼容汉化包。
3. 图形化开关「自动热更新」（与 /zh-update 及底座共享 settings.json）与「立即检查更新」按钮。
"""
import datetime
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
from tkinter import filedialog, messagebox

DEFAULT_EXE = r"C:\Users\11630\AppData\Local\Programs\antigravity\Antigravity.exe"
EXE_NAME = "Antigravity.exe"
PLUGIN_ID = "antigravity-zh-cn"
LOADER_VER = "2.1.0"
DEFAULT_REPO = "Passer1072/AntigravityCN"
DEFAULT_BRANCH = "main"


def bundle_root():
    if hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def res(*parts):
    return os.path.join(bundle_root(), *parts)


def cfg_path():
    return os.path.join(os.environ.get("APPDATA", "."), "AntigravityZhToggle.json")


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
            req = urllib.request.Request(url, headers={"User-Agent": "AntigravityCN-GUI/1.1"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                if resp.status == 200:
                    data = resp.read().decode("utf-8")
                    if len(data) > 2:
                        return data
        except Exception:
            continue
    return None


def find_exe():
    try:
        p = json.load(open(cfg_path(), encoding="utf-8")).get("exe")
        if p and os.path.isfile(p):
            return p
    except Exception:
        pass
    cands = [
        DEFAULT_EXE,
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "antigravity", EXE_NAME),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Antigravity", EXE_NAME),
        os.path.join(os.environ.get("ProgramFiles", ""), "Antigravity", EXE_NAME),
    ]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def save_exe(p):
    try:
        json.dump({"exe": p}, open(cfg_path(), "w", encoding="utf-8"))
    except Exception:
        pass


# ---------- asar ----------
def read_asar_package_version(asar_path):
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


def extract_asar(asar, unpacked_dir, out):
    with open(asar, "rb") as f:
        head = f.read(16)
        hsize = struct.unpack("<I", head[4:8])[0]
        slen = struct.unpack("<I", head[12:16])[0]
        header = json.loads(f.read(slen).decode("utf-8"))
        base = 8 + hsize

        def walk(node, rel):
            for name, ent in node.get("files", {}).items():
                p = os.path.join(rel, name)
                dst = os.path.join(out, p)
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

        os.makedirs(out, exist_ok=True)
        walk(header, "")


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


# ---------- controller ----------
class Ctl:
    def __init__(self, exe):
        self.exe = exe
        self.root = os.path.dirname(exe)
        self.resources = os.path.join(self.root, "resources")
        self.asar = os.path.join(self.resources, "app.asar")
        self.asar_bak = os.path.join(self.resources, "app.asar.zh_bak")
        self.unpacked = os.path.join(self.resources, "app.asar.unpacked")
        self.app = os.path.join(self.resources, "app")
        self.tmp = os.path.join(self.resources, "app.zh_tmp")
        self.marker = os.path.join(self.app, "zh_marker.json")

    def _source_asar(self):
        if os.path.isfile(self.asar):
            return self.asar
        if os.path.isfile(self.asar_bak):
            return self.asar_bak
        raise RuntimeError("未找到 app.asar 或备份文件，请检查 Antigravity 安装目录")

    def app_version(self):
        # 若原生 app.asar 存在（尚未开启或刚被官方覆盖更新），优先读取它以避免旧 app/package.json 干扰
        if os.path.isfile(self.asar):
            v = read_asar_package_version(self.asar)
            if v:
                return v
        pkg = read_json(os.path.join(self.app, "package.json"))
        if pkg.get("version"):
            return pkg["version"]
        if os.path.isfile(self.asar_bak):
            v = read_asar_package_version(self.asar_bak)
            if v:
                return v
        return "0.0.0"

    def local_zh_meta(self):
        v = read_json(version_file())
        if v.get("version"):
            return v
        return read_json(res("plugin", PLUGIN_ID, "i18n", "version.json"))

    def get_auto_update(self):
        return read_json(settings_file()).get("autoUpdate", True)

    def set_auto_update(self, enabled):
        s = read_json(settings_file())
        s["autoUpdate"] = bool(enabled)
        s["appVersion"] = self.app_version()
        write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))

    def signature(self, path=None):
        st = os.stat(path or self._source_asar())
        return {"size": st.st_size, "mtime": int(st.st_mtime)}

    def enabled(self):
        return os.path.isfile(self.marker) and os.path.isfile(os.path.join(plugin_dir(), "plugin.json"))

    def stale(self):
        if os.path.isfile(self.asar):
            return True
        try:
            m = read_json(self.marker)
            if m.get("mode") != "plugin-loader" or m.get("loader_ver") != LOADER_VER:
                return True
            return m.get("sig") != self.signature(self.asar_bak)
        except Exception:
            return True

    def running(self):
        try:
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq " + EXE_NAME, "/NH"],
                capture_output=True, text=True, creationflags=0x08000000
            ).stdout
            return EXE_NAME.lower() in out.lower()
        except Exception:
            return False

    def kill(self):
        subprocess.run(
            ["taskkill", "/F", "/T", "/IM", EXE_NAME],
            capture_output=True, creationflags=0x08000000
        )

    def start(self):
        subprocess.Popen([self.exe], cwd=self.root, creationflags=0x00000008)

    def _rmtree(self, path):
        for _ in range(8):
            if not os.path.exists(path):
                return
            shutil.rmtree(path, ignore_errors=True)
            if not os.path.exists(path):
                return
            time.sleep(0.5)

    def _rename_retry(self, src, dst):
        last_err = None
        for _ in range(8):
            try:
                if os.path.exists(dst):
                    os.remove(dst)
                os.rename(src, dst)
                return
            except OSError as e:
                last_err = e
                time.sleep(0.5)
        raise RuntimeError(
            f"无法移动 {os.path.basename(src)}，请先完全关闭 Antigravity 或勾选「切换后自动重启」后重试。\n({last_err})"
        )

    def _install_plugin(self, auto_update_pref):
        src_p = res("plugin", PLUGIN_ID)
        dst_p = plugin_dir()
        os.makedirs(os.path.dirname(dst_p), exist_ok=True)
        existing_settings = read_json(settings_file())
        if os.path.isdir(dst_p):
            shutil.rmtree(dst_p, ignore_errors=True)
        shutil.copytree(src_p, dst_p)
        # 同步底座脚本备份到插件 scripts/loader/
        l_dst = os.path.join(dst_p, "scripts", "loader")
        os.makedirs(l_dst, exist_ok=True)
        for fn in ("zh_inject.js", "zh_preload.js"):
            src_l = res("loader", fn)
            if os.path.isfile(src_l):
                shutil.copyfile(src_l, os.path.join(l_dst, fn))
        existing_settings["autoUpdate"] = bool(auto_update_pref)
        existing_settings["appVersion"] = self.app_version()
        write_atomic(settings_file(), json.dumps(existing_settings, ensure_ascii=False, indent=2))

    def check_and_apply_update(self, force=False):
        """按当前 Antigravity 版本从 GitHub manifest.json 检测并拉取兼容汉化包。"""
        app_ver = self.app_version()
        meta = self.local_zh_meta()
        local_ver = meta.get("version", "0.0.0")
        repo = meta.get("repo", DEFAULT_REPO)
        branch = meta.get("branch", DEFAULT_BRANCH)
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        s = read_json(settings_file())

        manifest_text = fetch_from_mirrors(repo, branch, "plugin/antigravity-zh-cn/i18n/manifest.json")
        if not manifest_text:
            s.update({"appVersion": app_ver, "lastCheckedAt": now_iso, "lastUpdateStatus": "network-error"})
            write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
            return ("error", "无法连接 GitHub / jsDelivr，请检查网络或代理设置。")

        manifest = json.loads(manifest_text)
        best = select_compatible(manifest, app_ver)
        if not best:
            s.update({"appVersion": app_ver, "lastCheckedAt": now_iso, "lastUpdateStatus": "no-compatible-release"})
            write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
            rels = sorted(manifest.get("releases") or [], key=lambda x: parse_ver(x.get("version", "")), reverse=True)
            hint = f"\n仓库最新 v{rels[0]['version']} 仅适配 {rels[0].get('minAppVersion')} ~ {rels[0].get('maxAppVersion')}。" if rels else ""
            return ("incompatible", f"暂无适配当前 Antigravity v{app_ver} 的远程汉化包，已跳过以防出错。{hint}")

        remote_ver = best["version"]
        if not force and parse_ver(remote_ver) <= parse_ver(local_ver):
            s.update({
                "appVersion": app_ver,
                "lastCheckedAt": now_iso,
                "lastUpdateStatus": "up-to-date",
                "lastCompatibleVersion": remote_ver,
            })
            write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
            return ("up-to-date", f"当前已是适配 Antigravity v{app_ver} 的最新汉化包（v{local_ver}）。")

        base_path = (best.get("basePath") or "plugin/antigravity-zh-cn/i18n").rstrip("/")
        dict_text = fetch_from_mirrors(repo, branch, f"{base_path}/zh_dict.json")
        rules_text = fetch_from_mirrors(repo, branch, f"{base_path}/zh_rules.json")
        tr_text = fetch_from_mirrors(repo, branch, f"{base_path}/zh_translator.js")
        if not (dict_text and rules_text and tr_text):
            s.update({"appVersion": app_ver, "lastCheckedAt": now_iso, "lastUpdateStatus": "download-failed"})
            write_atomic(settings_file(), json.dumps(s, ensure_ascii=False, indent=2))
            return ("error", "下载远程汉化文件失败，未修改本地词库。")

        parsed_dict = json.loads(dict_text)
        parsed_rules = json.loads(rules_text)
        if not isinstance(parsed_dict, dict) or not isinstance(parsed_rules, list):
            return ("error", "远程文件校验失败，已取消更新。")

        os.makedirs(i18n_dir(), exist_ok=True)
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
        notes = f"\n更新说明：{best['notes']}" if best.get("notes") else ""
        return ("updated", f"已更新至兼容版本 v{remote_ver}（{len(parsed_dict)} 条词库，{len(parsed_rules)} 条规则）！\n若 Antigravity 正在运行，界面将免重启自动刷新。{notes}")

    def enable(self, auto_update_pref=True):
        self._install_plugin(auto_update_pref)
        src_asar = self._source_asar()
        sig = self.signature(src_asar)
        for d in (self.tmp, self.app):
            self._rmtree(d)
        if os.path.exists(self.app):
            raise RuntimeError("无法清理旧目录 " + self.app + "，请先完全关闭 Antigravity 后重试")
        extract_asar(src_asar, self.unpacked, self.tmp)
        dist = os.path.join(self.tmp, "dist")
        for fn in ("zh_inject.js", "zh_preload.js"):
            shutil.copyfile(res("loader", fn), os.path.join(dist, fn))
        patch_hook(os.path.join(dist, "main.js"), 'try{require("./zh_inject.js")}catch(e){}')
        preload_js = os.path.join(dist, "preload.js")
        if os.path.isfile(preload_js):
            patch_hook(preload_js, 'try{require("./zh_preload.js")}catch(e){}')
        json.dump(
            {"mode": "plugin-loader", "loader_ver": LOADER_VER, "plugin_id": PLUGIN_ID, "sig": sig},
            open(os.path.join(self.tmp, "zh_marker.json"), "w", encoding="utf-8"),
            ensure_ascii=False, indent=2,
        )
        os.rename(self.tmp, self.app)
        if os.path.isfile(self.asar):
            self._rename_retry(self.asar, self.asar_bak)
        if auto_update_pref:
            try:
                self.check_and_apply_update(force=False)
            except Exception:
                pass

    def disable(self):
        if os.path.isfile(self.asar_bak):
            if not os.path.isfile(self.asar):
                self._rename_retry(self.asar_bak, self.asar)
            else:
                try:
                    os.remove(self.asar_bak)
                except OSError:
                    pass
        self._rmtree(self.tmp)
        self._rmtree(self.app)
        if os.path.isdir(self.app):
            raise RuntimeError("无法删除 " + self.app + "，请先完全关闭 Antigravity 后重试")


# ---------- GUI ----------
class App:
    def __init__(self, ctl):
        self.c = ctl
        self.w = tk.Tk()
        self.w.title("Antigravity 简体中文汉化开关")
        self.w.geometry("470x330")
        self.w.resizable(False, False)

        self.lbl = tk.Label(self.w, font=("Microsoft YaHei UI", 14, "bold"))
        self.lbl.pack(pady=(16, 4))
        self.sub = tk.Label(self.w, font=("Microsoft YaHei UI", 9), fg="#666")
        self.sub.pack()
        self.ver_lbl = tk.Label(self.w, font=("Microsoft YaHei UI", 8), fg="#4a6fa5")
        self.ver_lbl.pack(pady=(4, 0))

        btn_row = tk.Frame(self.w)
        btn_row.pack(pady=14)
        self.btn = tk.Button(
            btn_row, font=("Microsoft YaHei UI", 12, "bold"), width=15, height=2,
            fg="white", command=self.toggle, relief="flat", cursor="hand2"
        )
        self.btn.pack(side="left", padx=6)
        self.upd_btn = tk.Button(
            btn_row, text="检查兼容更新", font=("Microsoft YaHei UI", 10), width=12, height=2,
            bg="#eef2f7", fg="#222", relief="groove", command=self.check_update_async, cursor="hand2"
        )
        self.upd_btn.pack(side="left", padx=6)

        opts = tk.Frame(self.w)
        opts.pack(pady=(2, 0))
        self.restart = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opts, text="切换后自动重启 Antigravity", variable=self.restart,
            font=("Microsoft YaHei UI", 9)
        ).pack(anchor="w")
        self.auto_upd = tk.BooleanVar(value=self.c.get_auto_update())
        tk.Checkbutton(
            opts, text="自动按当前 Antigravity 版本从 GitHub 热更新词库",
            variable=self.auto_upd, command=self.on_auto_upd_toggle,
            font=("Microsoft YaHei UI", 9)
        ).pack(anchor="w", pady=(2, 0))

        bar = tk.Frame(self.w)
        bar.pack(fill="x", padx=14, pady=(14, 0))
        tk.Button(
            bar, text="更改路径", font=("Microsoft YaHei UI", 8), relief="groove",
            command=self.pick_path, cursor="hand2"
        ).pack(side="right", padx=(8, 0))
        self.path_lbl = tk.Label(bar, font=("Microsoft YaHei UI", 8), fg="#888", anchor="w")
        self.path_lbl.pack(side="left", fill="x", expand=True)

        self.refresh()

    def on_auto_upd_toggle(self):
        try:
            self.c.set_auto_update(self.auto_upd.get())
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    def pick_path(self):
        p = filedialog.askopenfilename(
            title="选择 Antigravity.exe", filetypes=[("Antigravity.exe", "Antigravity.exe")]
        )
        if p and os.path.isfile(p):
            save_exe(p)
            self.c = Ctl(p)
            self.refresh()

    def refresh(self):
        self.path_lbl.config(text=self.c.exe)
        app_v = self.c.app_version()
        meta = self.c.local_zh_meta()
        zh_v = meta.get("version", "未知")
        rng = f"{meta.get('minAppVersion', '*')}~{meta.get('maxAppVersion', '*')}"
        self.ver_lbl.config(text=f"Antigravity v{app_v}  |  汉化包 v{zh_v}（适配 {rng}）")
        self.auto_upd.set(self.c.get_auto_update())

        on = self.c.enabled()
        stale = on and self.c.stale()
        if on and stale:
            self.lbl.config(text="汉化: 已开启 (底座需更新)", fg="#d98200")
            self.sub.config(text="检测到 Antigravity 或底座已更新，点击下方按钮重新应用")
            self.btn.config(text="重新应用汉化", bg="#d98200", activebackground="#b86e00")
            self.mode = "reapply"
        elif on:
            self.lbl.config(text="汉化: 已开启（插件模式）", fg="#1a8f3c")
            self.sub.config(text="也可在 Antigravity「插件」页直接免重启开关")
            self.btn.config(text="关闭汉化", bg="#c0392b", activebackground="#962d22")
            self.mode = "off"
        else:
            self.lbl.config(text="汉化: 已关闭", fg="#888")
            self.sub.config(text="点击按钮一键安装插件与底座并开启汉化")
            self.btn.config(text="开启汉化", bg="#2b7de9", activebackground="#1f63bd")
            self.mode = "on"

    def check_update_async(self):
        self.upd_btn.config(state="disabled", text="检测中...")
        self.w.update()

        def worker():
            try:
                status, msg = self.c.check_and_apply_update(force=False)
            except Exception as e:
                status, msg = "error", str(e)

            def done():
                self.upd_btn.config(state="normal", text="检查兼容更新")
                self.refresh()
                if status == "error":
                    messagebox.showerror("更新检测失败", msg)
                else:
                    messagebox.showinfo("汉化版本检测", msg)

            self.w.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    def toggle(self):
        was_running = self.c.running()
        want_restart = self.restart.get() and was_running
        self.btn.config(state="disabled", text="处理中...")
        self.upd_btn.config(state="disabled")
        self.w.update()
        try:
            if want_restart:
                self.c.kill()
                time.sleep(1.5)
            if self.mode == "off":
                self.c.disable()
            else:
                self.c.enable(auto_update_pref=self.auto_upd.get())
            if want_restart:
                self.c.start()
            msg = "操作完成。"
            if was_running and not want_restart:
                msg += "\n请完全退出并重新打开 Antigravity 后生效。"
            elif want_restart:
                msg += "\nAntigravity 已重新启动。"
            else:
                msg += "\n下次启动 Antigravity 时生效。"
            messagebox.showinfo("Antigravity 汉化开关", msg)
        except Exception as e:
            messagebox.showerror("出错了", str(e))
        self.btn.config(state="normal")
        self.upd_btn.config(state="normal")
        self.refresh()

    def run(self):
        self.w.mainloop()


def main():
    exe = find_exe()
    if not exe:
        r = tk.Tk()
        r.withdraw()
        messagebox.showinfo("Antigravity 汉化开关", "未找到 Antigravity.exe，请手动选择。")
        exe = filedialog.askopenfilename(
            title="选择 Antigravity.exe", filetypes=[("Antigravity.exe", "Antigravity.exe")]
        )
        if not exe:
            return
    save_exe(exe)
    ctl = Ctl(exe)
    if len(sys.argv) > 1:
        a = sys.argv[1].lower()
        if a == "--on" or (a == "--toggle" and not ctl.enabled()):
            ctl.enable(auto_update_pref=ctl.get_auto_update())
        elif a == "--off" or a == "--toggle":
            ctl.disable()
        elif a == "--check-update":
            _, msg = ctl.check_and_apply_update(force=False)
            print(msg)
        elif a == "--auto-update-on":
            ctl.set_auto_update(True)
        elif a == "--auto-update-off":
            ctl.set_auto_update(False)
        return
    App(ctl).run()


if __name__ == "__main__":
    main()
