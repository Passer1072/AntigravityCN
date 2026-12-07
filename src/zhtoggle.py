# -*- coding: utf-8 -*-
"""Antigravity 一键汉化开关。

原理: Electron 在 resources/app 目录存在时优先于 app.asar 加载。
开启 = 解包 app.asar 到 resources/app, 注入翻译模块; 关闭 = 删除 resources/app。
原始 app.asar 不会被修改, 关闭即完全还原。
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox

DEFAULT_EXE = r"C:\Users\11630\AppData\Local\Programs\antigravity\Antigravity.exe"
EXE_NAME = "Antigravity.exe"


def res(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def cfg_path():
    return os.path.join(os.environ.get("APPDATA", "."), "AntigravityZhToggle.json")


def find_exe():
    try:
        p = json.load(open(cfg_path(), encoding="utf-8")).get("exe")
        if p and os.path.isfile(p):
            return p
    except Exception:
        pass
    cands = [DEFAULT_EXE,
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "antigravity", EXE_NAME),
             os.path.join(os.environ.get("ProgramFiles", ""), "Antigravity", EXE_NAME)]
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


# ---------- state ----------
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

    def signature(self, path=None):
        st = os.stat(path or self._source_asar())
        return {"size": st.st_size, "mtime": int(st.st_mtime)}

    def enabled(self):
        return os.path.isfile(self.marker)

    def stale(self):
        if os.path.isfile(self.asar):
            # app.asar 仍存在 (旧版安装或 Antigravity 自动更新写入了新 app.asar)，Electron 会优先加载 app.asar
            return True
        try:
            m = json.load(open(self.marker, encoding="utf-8"))
            return m.get("sig") != self.signature(self.asar_bak) or m.get("dict_ver") != self.dict_ver()
        except Exception:
            return True

    @staticmethod
    def dict_ver():
        total = 0
        for n in ("zh_dict.json", "zh_rules.json", "zh_translator.js", "zh_inject.js", "zh_preload.js"):
            try:
                total += os.stat(res(n)).st_size
            except Exception:
                pass
        return total

    def running(self):
        try:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + EXE_NAME, "/NH"],
                                 capture_output=True, text=True,
                                 creationflags=0x08000000).stdout
            return EXE_NAME.lower() in out.lower()
        except Exception:
            return False

    def kill(self):
        subprocess.run(["taskkill", "/F", "/T", "/IM", EXE_NAME], capture_output=True,
                       creationflags=0x08000000)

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
        raise RuntimeError(f"无法移动 {os.path.basename(src)}，请先完全关闭 Antigravity 或勾选「切换后自动重启」后重试。\n({last_err})")

    def enable(self):
        src_asar = self._source_asar()
        sig = self.signature(src_asar)
        for d in (self.tmp, self.app):
            self._rmtree(d)
        if os.path.exists(self.app):
            raise RuntimeError("无法清理旧目录 " + self.app + "，请先完全关闭 Antigravity 后重试")
        extract_asar(src_asar, self.unpacked, self.tmp)
        dist = os.path.join(self.tmp, "dist")
        mainjs = os.path.join(dist, "main.js")
        src = open(mainjs, encoding="utf-8").read()
        hook = 'try{require("./zh_inject.js")}catch(e){}'
        if hook not in src:
            if src.startswith('"use strict";'):
                src = '"use strict";' + hook + src[len('"use strict";'):]
            else:
                src = hook + "\n" + src
            open(mainjs, "w", encoding="utf-8", newline="").write(src)
        preloadjs = os.path.join(dist, "preload.js")
        if os.path.isfile(preloadjs):
            psrc = open(preloadjs, encoding="utf-8").read()
            phook = 'try{require("./zh_preload.js")}catch(e){}'
            if phook not in psrc:
                if psrc.startswith('"use strict";'):
                    psrc = '"use strict";' + phook + psrc[len('"use strict";'):]
                else:
                    psrc = phook + "\n" + psrc
                open(preloadjs, "w", encoding="utf-8", newline="").write(psrc)
        for n in ("zh_inject.js", "zh_preload.js", "zh_translator.js", "zh_dict.json", "zh_rules.json"):
            shutil.copyfile(res(n), os.path.join(dist, n))
        json.dump({"sig": sig, "dict_ver": self.dict_ver()},
                  open(os.path.join(self.tmp, "zh_marker.json"), "w", encoding="utf-8"))
        os.rename(self.tmp, self.app)
        if os.path.isfile(self.asar):
            # Electron 会优先加载 app.asar，必须将 app.asar 暂存为备份才会加载 resources/app
            self._rename_retry(self.asar, self.asar_bak)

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
        self.w.title("Antigravity 汉化开关")
        self.w.geometry("450x265")
        self.w.resizable(False, False)
        self.lbl = tk.Label(self.w, font=("Microsoft YaHei UI", 14, "bold"))
        self.lbl.pack(pady=(18, 4))
        self.sub = tk.Label(self.w, font=("Microsoft YaHei UI", 9), fg="#666")
        self.sub.pack()
        self.btn = tk.Button(self.w, font=("Microsoft YaHei UI", 13, "bold"), width=16, height=2,
                             fg="white", command=self.toggle, relief="flat", cursor="hand2")
        self.btn.pack(pady=16)
        self.restart = tk.BooleanVar(value=True)
        tk.Checkbutton(self.w, text="切换后自动重启 Antigravity", variable=self.restart,
                       font=("Microsoft YaHei UI", 9)).pack()
        bar = tk.Frame(self.w)
        bar.pack(fill="x", padx=14, pady=(12, 0))
        tk.Button(bar, text="更改路径", font=("Microsoft YaHei UI", 8), relief="groove",
                  command=self.pick_path, cursor="hand2").pack(side="right", padx=(8, 0))
        self.path_lbl = tk.Label(bar, font=("Microsoft YaHei UI", 8), fg="#888", anchor="w")
        self.path_lbl.pack(side="left", fill="x", expand=True)
        self.refresh()

    def pick_path(self):
        p = filedialog.askopenfilename(title="选择 Antigravity.exe",
                                       filetypes=[("Antigravity.exe", "Antigravity.exe")])
        if p and os.path.isfile(p):
            save_exe(p)
            self.c = Ctl(p)
            self.refresh()

    def refresh(self):
        self.path_lbl.config(text=self.c.exe)
        on = self.c.enabled()
        stale = on and self.c.stale()
        if on and stale:
            self.lbl.config(text="汉化: 已开启 (需更新)", fg="#d98200")
            self.sub.config(text="检测到 Antigravity 或词库已更新, 点击下方按钮重新应用")
            self.btn.config(text="重新应用汉化", bg="#d98200", activebackground="#b86e00")
            self.mode = "reapply"
        elif on:
            self.lbl.config(text="汉化: 已开启", fg="#1a8f3c")
            self.sub.config(text="点击按钮关闭汉化, 恢复英文原版")
            self.btn.config(text="关闭汉化", bg="#c0392b", activebackground="#962d22")
            self.mode = "off"
        else:
            self.lbl.config(text="汉化: 已关闭", fg="#888")
            self.sub.config(text="点击按钮开启汉化")
            self.btn.config(text="开启汉化", bg="#2b7de9", activebackground="#1f63bd")
            self.mode = "on"

    def toggle(self):
        was_running = self.c.running()
        want_restart = self.restart.get() and was_running
        self.btn.config(state="disabled", text="处理中...")
        self.w.update()
        try:
            if want_restart:
                self.c.kill()
                time.sleep(1.5)
            if self.mode == "off":
                self.c.disable()
            else:
                self.c.enable()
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
        self.refresh()

    def run(self):
        self.w.mainloop()


def main():
    exe = find_exe()
    if not exe:
        r = tk.Tk(); r.withdraw()
        messagebox.showinfo("Antigravity 汉化开关", "未找到 Antigravity.exe, 请手动选择。")
        exe = filedialog.askopenfilename(title="选择 Antigravity.exe",
                                         filetypes=[("Antigravity.exe", "Antigravity.exe")])
        if not exe:
            return
    save_exe(exe)
    ctl = Ctl(exe)
    if len(sys.argv) > 1:  # 命令行: --on / --off / --toggle
        a = sys.argv[1].lower()
        if a == "--on" or (a == "--toggle" and not ctl.enabled()):
            ctl.enable()
        elif a == "--off" or a == "--toggle":
            ctl.disable()
        return
    App(ctl).run()


if __name__ == "__main__":
    main()
