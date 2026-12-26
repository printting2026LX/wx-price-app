#!/usr/bin/env python3
"""视频号小店一键改价（桌面版）。

输入商品ID -> 查当天飞书价格快照（没有就拉一次存下）-> 按 SKU 编码对日常售价
-> 预览 -> 确认后改价。标题含「象象」「达人」自动跳过。
凭据由 app.ps1 解密后经环境变量传入，本程序不保存密钥。
"""
import copy
import datetime
import json
import os
import threading
import tkinter as tk
import urllib.parse
import urllib.request
from tkinter import messagebox, scrolledtext

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.join(HERE, "price_snapshot.json")

def env(n): return os.environ.get(n, "").strip()

def req(url, payload=None, headers=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                               headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read().decode())

def load_snapshot(log):
    today = datetime.date.today().isoformat()
    if os.path.exists(SNAP):
        with open(SNAP, encoding="utf-8") as f:
            snap = json.load(f)
        if snap.get("date") == today:
            log(f"用今天的价格快照（{len(snap['prices'])} 个编码）")
            return snap["prices"]
    log("拉取飞书日常售价，存为今天快照...")
    tok = req("https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
              {"app_id": env("FEISHU_APP_ID"), "app_secret": env("FEISHU_APP_SECRET")})
    if tok.get("code") != 0:
        raise RuntimeError(f"飞书取 token 失败: {tok}")
    h = {"Authorization": "Bearer " + tok["tenant_access_token"]}
    base, table = env("FEISHU_BASE_TOKEN"), env("FEISHU_TABLE_ID")
    prices, page = {}, None
    while True:
        url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{base}/tables/{table}/records?page_size=500"
        if page: url += "&page_token=" + urllib.parse.quote(page)
        d = req(url, headers=h)
        if d.get("code") != 0:
            raise RuntimeError(f"飞书读记录失败: {d}")
        for rec in d["data"]["items"]:
            f = rec["fields"]
            code, price = f.get("商品编码"), f.get("日常售价")
            stock = next((f[k] for k in f if "库存" in k), None)
            hang = f.get("前台挂价")
            series = f.get("系列名称")
            if isinstance(code, list):
                code = "".join(x.get("text", "") for x in code if isinstance(x, dict))
            try: price = float(price)
            except (TypeError, ValueError): continue
            if code and price > 0:
                try: stock = int(float(stock))
                except (TypeError, ValueError): stock = None
                try: hang = float(hang)
                except (TypeError, ValueError): hang = None
                prices[str(code).strip()] = {"price": price, "stock": stock, "hang": hang, "series": series}
        if not d["data"].get("has_more"): break
        page = d["data"]["page_token"]
    with open(SNAP, "w", encoding="utf-8") as f:
        json.dump({"date": today, "prices": prices}, f, ensure_ascii=False)
    log(f"快照已存：{len(prices)} 个编码")
    return prices

_wx_tok = None
def wx_token():
    global _wx_tok
    if _wx_tok: return _wx_tok
    d = req("https://api.weixin.qq.com/cgi-bin/stable_token",
            {"grant_type": "client_credential", "appid": env("WXSHOP_APP_ID"),
             "secret": env("WXSHOP_APP_SECRET"), "force_refresh": False})
    if not d.get("access_token"):
        raise RuntimeError(f"微信取 token 失败: {d}")
    _wx_tok = d["access_token"]
    return _wx_tok

def wx_post(path, payload):
    return req("https://api.weixin.qq.com" + path + "?access_token=" + urllib.parse.quote(wx_token()), payload)

class App:
    def __init__(self, root):
        self.root = root
        root.title("RISOKIN · 视频号一键改价")
        root.geometry("680x600")
        # 毛玻璃 + 圆角（Windows 亚克力）
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)  # 圆角
            class ACCENT(ctypes.Structure):
                _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int), ("color", ctypes.c_int), ("anim", ctypes.c_int)]
            class DATA(ctypes.Structure):
                _fields_ = [("attr", ctypes.c_int), ("ptr", ctypes.POINTER(ACCENT)), ("size", ctypes.c_int)]
            acc = ACCENT(4, 0, 0xCC141419, 0)  # 亚克力毛玻璃
            ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(DATA(19, ctypes.byref(acc), ctypes.sizeof(acc))))
        except Exception:
            pass
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x00040000)  # WS_EX_APPWINDOW
        except Exception:
            pass
        root.configure(bg="#101014")
        # 像素点阵背景
        bg = tk.Canvas(root, bg="#101014", highlightthickness=0)
        bg.place(x=0, y=0, relwidth=1, relheight=1)
        for x in range(8, 680, 16):
            for y in range(8, 600, 16):
                bg.create_rectangle(x, y, x+2, y+2, fill="#23232b", outline="")
        tk.Label(root, text="李总NB", bg="#101014", fg="#ffffff",
                 font=("Microsoft YaHei", 30, "bold")).pack(anchor="w", padx=32, pady=(26, 0))
        top = tk.Frame(root, bg="#101014"); top.place(x=430, y=30)
        self.refresh_btn = tk.Label(top, text="⟳ 刷新快照", bg="#1d1d24", fg="#9a9aa5",
                                    font=("Microsoft YaHei", 11), padx=14, pady=7, cursor="hand2")
        self.refresh_btn.pack(side="left", padx=6)
        self.refresh_btn.bind("<Button-1>", lambda e: self.refresh())
        upd = tk.Label(top, text="⬆ 一键升级", bg="#22c55e", fg="#0b140d",
                       font=("Microsoft YaHei", 11, "bold"), padx=14, pady=7, cursor="hand2")
        upd.pack(side="left", padx=6); upd.bind("<Button-1>", lambda e: self.upgrade())
        tk.Label(root, text="▚ 视频号一键改价 · 免审 · 飞书价+库存同步 ▞", bg="#101014", fg="#9a9aa5",
                 font=("Microsoft YaHei", 12)).pack(anchor="w", padx=32, pady=(6, 20))
        wrap = tk.Frame(root, bg="#17171d", highlightbackground="#ffffff", highlightthickness=2)
        wrap.pack(fill="x", padx=32)
        self.entry = tk.Entry(wrap, font=("Consolas", 16), bg="#17171d", fg="#7dff9a",
                              insertbackground="#7dff9a", relief="flat", bd=12)
        self.entry.pack(fill="x")
        self.entry.focus()
        self.entry.bind("<Return>", lambda e: self.query())
        cfg = tk.Frame(root, bg="#101014"); cfg.pack(pady=(14, 0))
        def cfg_entry(label, default):
            tk.Label(cfg, text=label, bg="#101014", fg="#9a9aa5", font=("Microsoft YaHei", 11)).pack(side="left", padx=(10, 4))
            e = tk.Entry(cfg, width=6, font=("Consolas", 12), bg="#17171d", fg="#7dff9a", relief="flat", bd=6, insertbackground="#7dff9a")
            e.insert(0, default); e.pack(side="left"); return e
        self.cfg_stock_minus = cfg_entry("库存减", "2")
        self.cfg_price_delta = cfg_entry("价格加减", "0")
        self.price_source = tk.StringVar(value="日常售价")
        for src in ("日常售价", "前台挂价"):
            tk.Radiobutton(cfg, text=src, variable=self.price_source, value=src, bg="#101014", fg="#d6d6de",
                           selectcolor="#1d1d24", activebackground="#101014", font=("Microsoft YaHei", 11)).pack(side="left", padx=6)
        srow = tk.Frame(root, bg="#101014"); srow.pack(pady=(12, 0))
        tk.Label(srow, text="系列名称", bg="#101014", fg="#9a9aa5", font=("Microsoft YaHei", 11)).pack(side="left", padx=(0, 6))
        self.series_entry = tk.Entry(srow, width=22, font=("Microsoft YaHei", 12), bg="#17171d", fg="#7dff9a",
                                     relief="flat", bd=8, insertbackground="#7dff9a")
        self.series_entry.pack(side="left")
        tk.Button(srow, text="按系列同步", command=self.query_series, font=("Microsoft YaHei", 11, "bold"),
                  bg="#1d2b1f", fg="#7dff9a", relief="flat", bd=0, padx=16, pady=7, cursor="hand2").pack(side="left", padx=8)
        btns = tk.Frame(root, bg="#101014"); btns.pack(pady=20)
        def btn(text, cmd, primary=False):
            c = tk.Canvas(btns, width=176, height=50, bg="#101014", highlightthickness=0, cursor="hand2")
            fill = "#22c55e" if primary else "#1d1d24"
            fg = "#0b140d" if primary else "#ffffff"
            # 像素阶梯边框
            c.create_rectangle(6, 0, 170, 50, fill=fill, outline="")
            c.create_rectangle(0, 6, 176, 44, fill=fill, outline="")
            for dx, dy in [(0,0),(170,0),(0,44),(170,44)]:
                c.create_rectangle(dx, dy, dx+6, dy+6, fill=fill, outline="", tags="bg")
            c.itemconfig("all", tags="bg")
            c.create_text(88, 25, text=text, fill=fg, font=("Microsoft YaHei", 13, "bold"), tags="tx")
            c.bind("<Button-1>", lambda e: cmd() if c.state != "disabled" else None)
            c.pack(side="left", padx=8)
            c.state = "normal"
            def config(state=None):
                c.state = state or c.state
                dim = c.state == "disabled"
                c.itemconfig("bg", fill="#3a3a44" if dim else fill)
            c.config = config
            return c
        btn("▸ 查价预览", self.query)
        btn("▸ 全店同步", self.batch)
        self.apply_btn = btn("▸ 确认改价", self.apply, primary=True)
        self.apply_btn.config(state="disabled")
        self.out = scrolledtext.ScrolledText(root, font=("Microsoft YaHei", 11), bg="#141419",
                                             fg="#d6d6de", relief="flat", bd=14, insertbackground="#7dff9a",
                                             highlightbackground="#33333d", highlightthickness=2)
        self.out.pack(fill="both", expand=True, padx=32, pady=(0, 8))
        ver = tk.Label(root, text=" ", bg="#101014", fg="#9a9aa5", font=("Consolas", 10))
        ver.pack(anchor="e", padx=32, pady=(0, 12))
        ver.bind("<Enter>", lambda e: ver.config(text="v21"))
        ver.bind("<Leave>", lambda e: ver.config(text=" "))
        self.pending = None
        self.log("粘贴商品 ID，点「查价预览」。标题带象象/达人的自动跳过。")

    def target(self, info):
        base = info.get("hang") if self.price_source.get() == "前台挂价" else info.get("price")
        if base is None: base = info.get("price")
        try: delta = float(self.cfg_price_delta.get() or 0)
        except ValueError: delta = 0
        try: minus = int(float(self.cfg_stock_minus.get() or 2))
        except ValueError: minus = 2
        price = round(base + delta, 2) if base is not None else None
        stock = max(info["stock"] - minus, 0) if info.get("stock") is not None else None
        return price, stock

    def guard(self, title, cur, new):
        if cur - new > 30: return f"降价 {cur-new:.0f} 元超 30，需人工核验"
        if new < 20 and "筷子" not in title: return "价格低于 20，需人工核验"
        return None

    LOGS = []
    def log(self, s):
        App.LOGS.append(s); App.LOGS = App.LOGS[-200:]
        self.out.insert("end", s + "\n"); self.out.see("end")

    def run_async(self, fn):
        threading.Thread(target=lambda: self._wrap(fn), daemon=True).start()
    def _wrap(self, fn):
        try: fn()
        except Exception as e: self.log(f"出错：{e}")

    def refresh(self):
        if getattr(self, "_refreshing", False):
            self._cancel_refresh = True
            self.log("已停止刷新，恢复上个快照。")
            return
        def job():
            self._refreshing = True; self._cancel_refresh = False
            backup = None
            if os.path.exists(SNAP):
                with open(SNAP, encoding="utf-8") as f: backup = f.read()
                os.remove(SNAP)
            try:
                load_snapshot(self.log)
                if self._cancel_refresh and backup:
                    with open(SNAP, "w", encoding="utf-8") as f: f.write(backup)
                    self.log("上个快照已恢复。")
            finally:
                self._refreshing = False
        self.run_async(job)

    def load_index(self):
        p = os.path.join(HERE, "code_index.json")
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}

    def save_index(self, idx):
        json.dump(idx, open(os.path.join(HERE, "code_index.json"), "w", encoding="utf-8"))

    def query(self):
        pid = self.entry.get().strip()
        if not pid:
            messagebox.showinfo("提示", "先粘贴商品 ID 或编码"); return
        if not pid.isdigit():
            codes = [c for c in __import__("re").split(r"[\s,，;；]+", pid) if c]
            self.run_async(lambda: self._query_codes(codes)); return
        self.apply_btn.config(state="disabled"); self.pending = None
        def job():
            prices = load_snapshot(self.log)
            d = wx_post("/channels/ec/product/get", {"product_id": pid, "data_type": 1})
            prod = d.get("product")
            if not prod:
                self.log(f"查不到商品：{d}"); return
            title = prod.get("title", "")
            self.log(f"\n商品：{title}")
            self.log(f"类目 cats={prod.get('cats')} cats_v2={prod.get('cats_v2')}")
            if "象象" in title or "达人" in title:
                self.log("标题带象象/达人，按规则跳过，不改。"); return
            changes = []
            for sku in prod.get("skus") or []:
                code = str(sku.get("sku_code") or "").strip()
                cur = sku.get("sale_price", 0) / 100
                info = prices.get(code)
                new, new_stock = self.target(info) if isinstance(info, dict) else (info, None)
                fstock = info.get("stock") if isinstance(info, dict) else None
                cur_stock = sku.get("stock_num")
                if new is None:
                    self.log(f"  SKU {code}：现价 {cur}，飞书没这个编码，跳过")
                elif self.guard(title, cur, new):
                    self.log(f"  ⚠ SKU {code}：价 {cur} -> {new}，{self.guard(title, cur, new)}，跳过")
                elif abs(new - cur) < 0.005 and (new_stock is None or new_stock == cur_stock):
                    self.log(f"  SKU {code}：价 {cur} / 库存 {cur_stock}，和飞书一致，不用改")
                else:
                    self.log(f"  SKU {code}：价 {cur} -> {new}；库存 {cur_stock} -> {new_stock}（飞书 {fstock} 减 2）")
                    changes.append((sku["sku_id"], code, cur, new, new_stock))
            if changes:
                self.pending = (pid, prod, changes)
                self.apply_btn.config(state="normal")
                self.log(f"共 {len(changes)} 个 SKU 要改，确认无误点「确认改价」。")
            else:
                self.log("没有需要改的价格。")
        self.run_async(job)

    def sync_pid(self, pid, prices):
        prod = wx_post("/channels/ec/product/get", {"product_id": pid, "data_type": 1}).get("product")
        if not prod: self.log(f"ID {pid} 查不到"); return
        title = prod.get("title", "")
        if "象象" in title or "达人" in title:
            self.log(f"ID {pid} 标题带象象/达人，跳过"); return
        changes = []
        for sku in prod.get("skus") or []:
            code = str(sku.get("sku_code") or "").strip()
            info = prices.get(code)
            if not isinstance(info, dict): continue
            new_price, new_stock = self.target(info)
            cur = sku.get("sale_price", 0) / 100
            warn = self.guard(title, cur, new_price)
            if warn:
                self.log(f"⚠ ID {pid} 编码 {code} 价 {cur}->{new_price} {warn}，跳过"); continue
            if abs(new_price - cur) >= 0.005 or (new_stock is not None and new_stock != sku.get("stock_num")):
                changes.append((sku["sku_id"], code, cur, new_price, new_stock))
        if not changes:
            self.log(f"ID {pid} 已一致，无需改 {title[:18]}"); return
        d = wx_post("/channels/ec/product/auditfree",
                    {"product_id": pid, "skus": [{"sku_id": str(c[0]), "sale_price": int(round(c[3]*100))} for c in changes]})
        if d.get("errcode") not in (0, None):
            self.log(f"ID {pid} 改价失败 {d}"); return
        for c in changes:
            if c[4] is not None:
                wx_post("/channels/ec/product/stock/update",
                        {"product_id": pid, "sku_id": str(c[0]), "diff_type": 3, "num": c[4]})
        self.log(f"已同步 ID {pid} 编码 {','.join(c[1] for c in changes)} {title[:18]}")

    def _query_codes(self, codes):
        prices = load_snapshot(self.log)
        idx = self.load_index()
        missing = [c for c in codes if c not in idx]
        if missing:
            self.log(f"编码索引缺 {len(missing)} 个，全店扫描建索引（只读）…")
            ids, page = [], None
            while True:
                body = {"status": 5, "page_size": 30}
                if page: body["next_key"] = page
                d = wx_post("/channels/ec/product/list/get", body)
                ids += [str(x) for x in d.get("product_ids", [])]
                np = d.get("next_key")
                if not np or np == page: break
                page = np
            for pid in dict.fromkeys(ids):
                prod = wx_post("/channels/ec/product/get", {"product_id": pid, "data_type": 1}).get("product") or {}
                for sku in prod.get("skus") or []:
                    if sku.get("sku_code"): idx[str(sku["sku_code"]).strip()] = pid
            self.save_index(idx)
            self.log(f"索引建好，共 {len(idx)} 个编码")
        pids = []
        for c in codes:
            if c in idx:
                if idx[c] not in pids: pids.append(idx[c])
            else:
                self.log(f"⚠ 编码 {c} 销售中没找到，跳过")
        for pid in pids:
            self.sync_pid(pid, prices)
        self.log("按编码同步完成。")

    def query_series(self):
        name = self.series_entry.get().strip()
        if not name:
            messagebox.showinfo("提示", "先填系列名称"); return
        self.run_async(lambda: self._query_series(name))

    def _query_series(self, name):
        prices = load_snapshot(self.log)
        codes = [c for c, v in prices.items() if isinstance(v, dict) and name in str(v.get("series") or "")]
        if not codes:
            self.log(f"⚠ 快照里没找到系列含「{name}」，先刷新快照再试"); return
        self.log(f"系列「{name}」共 {len(codes)} 个编码，开始同步…")
        self._query_codes(codes)


    def upgrade(self):
        def job():
            import io, zipfile, subprocess, sys
            url_file = os.path.join(HERE, "update_url.txt")
            if not os.path.exists(url_file):
                self.log("升级地址还没配置，把我发的 update_url.txt 放到程序文件夹里（就这一次）。"); return
            manifest_url = open(url_file, encoding="utf-8").read().strip()
            self.log("检查新版本...")
            with urllib.request.urlopen(manifest_url, timeout=30) as r:
                manifest = json.loads(r.read().decode())
            self.log(f"最新版 v{manifest['version']}，下载中...")
            base = manifest_url.rsplit("/", 1)[0] + "/"
            for name in manifest["files"]:
                if name in ("creds.dat", "price_snapshot.json", "update_url.txt"):
                    continue
                with urllib.request.urlopen(base + name, timeout=60) as r:
                    data = r.read()
                with open(os.path.join(HERE, name), "wb") as f:
                    f.write(data)
            self.log("升级完成，自动重启...")
            subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                              "-File", os.path.join(HERE, "app.ps1")], cwd=HERE)
            self.root.after(500, self.root.destroy)
        self.run_async(job)

    def batch(self):
        if not messagebox.askyesno("全店同步", "把所有销售中商品同步为飞书日常售价+库存减2？\n排除象象/达人，没编码的跳过。"):
            return
        def job():
            import time
            prices = load_snapshot(self.log)
            ids, page = [], None
            while True:
                body = {"status": 5, "page_size": 30}
                if page: body["next_key"] = page
                d = wx_post("/channels/ec/product/list/get", body)
                ids += [str(x) for x in d.get("product_ids", [])]
                new_page = d.get("next_key")
                if not new_page or new_page == page: break
                page = new_page
            ids = list(dict.fromkeys(ids))
            self.log(f"销售中 {len(ids)} 件，开始逐个同步...")
            done = skipped = failed = 0
            for i, pid in enumerate(ids, 1):
                try:
                    prod = wx_post("/channels/ec/product/get", {"product_id": pid, "data_type": 1}).get("product")
                    if not prod: skipped += 1; continue
                    title = prod.get("title", "")
                    if "象象" in title or "达人" in title: skipped += 1; continue
                    changes = []
                    for sku in prod.get("skus") or []:
                        code = str(sku.get("sku_code") or "").strip()
                        info = prices.get(code)
                        if not isinstance(info, dict): continue
                        new_price, new_stock = self.target(info)
                        cur = sku.get("sale_price", 0) / 100
                        warn = self.guard(title, cur, new_price)
                        if warn:
                            self.log(f"[{i}/{len(ids)}] ⚠ ID {pid} 编码 {code} 价 {cur}->{new_price} {warn}，跳过"); continue
                        if abs(new_price - cur) >= 0.005 or (new_stock is not None and new_stock != sku.get("stock_num")):
                            changes.append((sku["sku_id"], code, cur, new_price, new_stock))
                    if not changes: skipped += 1; continue
                    d = wx_post("/channels/ec/product/auditfree",
                                {"product_id": pid, "skus": [{"sku_id": str(c[0]), "sale_price": int(round(c[3] * 100))} for c in changes]})
                    if d.get("errcode") not in (0, None):
                        failed += 1; self.log(f"[{i}/{len(ids)}] {title[:20]} 改价失败 {d}"); continue
                    for c in changes:
                        if c[4] is not None:
                            wx_post("/channels/ec/product/stock/update",
                                    {"product_id": pid, "sku_id": str(c[0]), "diff_type": 3, "num": c[4]})
                    done += 1
                    self.log(f"[{i}/{len(ids)}] 已同步 ID {pid} 编码 {','.join(c[1] for c in changes)} {title[:18]}")
                    time.sleep(0.3)
                except Exception as e:
                    failed += 1; self.log(f"[{i}/{len(ids)}] 出错 {e}")
            self.log(f"全店同步完成：更新 {done} 件，跳过 {skipped} 件，失败 {failed} 件。")
        self.run_async(job)

    def apply(self):
        if not self.pending: return
        pid, prod, changes = self.pending
        if not messagebox.askyesno("确认改价", f"把 {len(changes)} 个 SKU 改成飞书日常售价？"):
            return
        def job():
            # 免审改价 auditfree + 改库存 stock/update（diff_type=3 设置目标值）
            d = wx_post("/channels/ec/product/auditfree",
                        {"product_id": pid,
                         "skus": [{"sku_id": str(c[0]), "sale_price": int(round(c[3] * 100))} for c in changes]})
            self.log(f"免审改价返回：{json.dumps(d, ensure_ascii=False)}")
            ok = d.get("errcode") in (0, None)
            for c in changes:
                if c[4] is not None:
                    sd = wx_post("/channels/ec/product/stock/update",
                                 {"product_id": pid, "sku_id": str(c[0]), "diff_type": 3, "num": c[4]})
                    self.log(f"改库存 SKU {c[1]} -> {c[4]} 返回：{json.dumps(sd, ensure_ascii=False)}")
            if ok:
                self.log("改价提交成功（免审）。回后台刷新确认价格和库存。")
                self.apply_btn.config(state="disabled"); self.pending = None
            else:
                self.log("改价没成功，把上面这行发我看。")
        self.run_async(job)

import traceback
try:
    pass
except Exception:
    open(os.path.join(HERE,"error.log"),"w").write(traceback.format_exc())
if __name__ == "__main__" and "--snapshot" in __import__("sys").argv:
    load_snapshot(print)
elif __name__ == "__main__":
    root = tk.Tk()
    _app = App(root)
    threading.Thread(target=serve_phone, args=(_app,), daemon=True).start()
    root.mainloop()


def serve_phone(app):
    import socket
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from urllib.parse import urlparse, parse_qs
    PAGE = """<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'>
    <title>李总NB</title><style>body{background:#101014;color:#eee;font-family:sans-serif;padding:20px}
    input,button{font-size:18px;padding:12px;border-radius:12px;border:0;margin:6px 0;width:100%;box-sizing:border-box}
    input{background:#1d1d24;color:#7dff9a}button{background:#1d2b1f;color:#7dff9a;font-weight:bold}
    pre{white-space:pre-wrap;font-size:13px;color:#9a9aa5}</style>
    <h2>李总NB · 手机版</h2>
    <input id=q placeholder='商品ID 或 编码(多个空格隔开)'>
    <button onclick="go('/api/query?q='+encodeURIComponent(q.value))">同步这个</button>
    <input id=s placeholder='系列名称'>
    <button onclick="go('/api/series?q='+encodeURIComponent(s.value))">按系列同步</button>
    <button onclick="go('/api/batch')">全店同步</button>
    <button onclick="go('/api/snapshot')">刷新飞书快照</button>
    <pre id=log></pre><script>
    async function go(u){await fetch(u);poll()}
    async function poll(){log.textContent=await (await fetch('/api/log')).text()}
    setInterval(poll,3000);poll()</script>"""
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            u = urlparse(self.path); q = parse_qs(u.query).get("q", [""])[0]
            if u.path == "/":
                body = PAGE.encode(); ct = "text/html; charset=utf-8"
            elif u.path == "/api/log":
                body = "\n".join(App.LOGS[-40:]).encode(); ct = "text/plain; charset=utf-8"
            else:
                if u.path == "/api/batch": threading.Thread(target=app.batch, daemon=True).start()
                elif u.path == "/api/snapshot": threading.Thread(target=app.refresh, daemon=True).start()
                elif u.path == "/api/series": threading.Thread(target=app._query_series, args=(q,), daemon=True).start()
                elif u.path == "/api/query":
                    if q.isdigit(): threading.Thread(target=lambda: app.sync_pid(q, load_snapshot(app.log)), daemon=True).start()
                    else: threading.Thread(target=app._query_codes, args=([c for c in q.split() if c],), daemon=True).start()
                body = b"ok"; ct = "text/plain"
            self.send_response(200); self.send_header("Content-Type", ct); self.end_headers(); self.wfile.write(body)
    try:
        ip = socket.gethostbyname(socket.gethostname())
        app.log(f"手机版已开：同一 WiFi 下手机浏览器打开 http://{ip}:8765，可添加到主屏幕")
        HTTPServer(("0.0.0.0", 8765), H).serve_forever()
    except Exception as e:
        app.log(f"手机版启动失败：{e}")
