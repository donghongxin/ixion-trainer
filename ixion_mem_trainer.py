# -*- coding: utf-8 -*-
"""
IXION 内存修改器（实时版）—— tkinter 界面
类似风灵月影风格：连接运行中的游戏，实时改写/锁定 12 种资源总量。
支持游戏版本：1.0.6.5
"""
import ctypes
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox

import ixion_mem_core as core

APP_TITLE = 'IXION 内存修改器'
APP_VER = 'v1.0'

BG = '#141821'
PANEL = '#1c2230'
PANEL2 = '#242c3d'
INPUT_BG = '#0f131b'
BORDER = '#2e3a50'
FG = '#e8ecf4'
MUTED = '#8b94a9'
ACCENT = '#f6a723'
ACCENT_HOVER = '#ffbc45'
ACCENT_FG = '#1a1205'
GOOD = '#4adc9a'
BAD = '#ff6b6b'
WARN_BG = '#4a3413'
WARN_FG = '#ffd27a'
FONT = 'Microsoft YaHei UI'

VK_F1, VK_F2, VK_F3 = 0x70, 0x71, 0x72


def _enable_dpi():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class MemTrainerApp:
    def __init__(self, root):
        self.root = root
        self.gm = None
        self.connecting = False
        self.locking = False
        self.lock_targets = {}
        self.cur_vars = {}
        self.ent_vars = {}
        self.cur_labels = {}
        self.ent_widgets = {}
        self._tick_n = 0
        self._key_prev = {VK_F1: False, VK_F2: False, VK_F3: False}
        self._scan_progress = ''
        self._last_pid = None
        self._scan_msgs = []
        self._scan_result = None
        self._scan_error = None
        self._scanning_wait = False

        self._build_ui()
        self.root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.root.after(120, self._boot)

    # ============================== UI ==============================
    def _btn(self, parent, text, cmd, kind='normal'):
        if kind == 'accent':
            bg, fg, abg, afg = ACCENT, ACCENT_FG, ACCENT_HOVER, ACCENT_FG
        else:
            bg, fg, abg, afg = PANEL2, FG, '#2f3a50', FG
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg,
                      activebackground=abg, activeforeground=afg,
                      relief='flat', bd=0, highlightthickness=0, cursor='hand2',
                      font=(FONT, 10, 'bold' if kind == 'accent' else 'normal'),
                      padx=14, pady=7)
        def on_enter(_e):
            if str(b['state']) != 'disabled':
                b.configure(bg=abg)
        def on_leave(_e):
            b.configure(bg=bg)
        b.bind('<Enter>', on_enter)
        b.bind('<Leave>', on_leave)
        b._normal_bg = bg
        return b

    def _set_btn(self, btn, enabled, accent=False):
        if enabled:
            btn.configure(state='normal', bg=btn._normal_bg, fg=ACCENT_FG if accent else FG)
        else:
            btn.configure(state='disabled', bg='#2a3042', disabledforeground='#5c657a')

    def _entry(self, parent, textvariable=None, width=12):
        return tk.Entry(parent, textvariable=textvariable, width=width, justify='right',
                        bg=INPUT_BG, fg=FG, insertbackground=FG, relief='flat',
                        highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT,
                        font=(FONT, 10), disabledbackground='#161b26', disabledforeground='#5c657a')

    def _build_ui(self):
        r = self.root
        r.configure(bg=BG)
        r.geometry('920x800')
        r.minsize(900, 760)
        r.title(APP_TITLE)

        head = tk.Frame(r, bg=BG)
        head.pack(fill='x', padx=20, pady=(16, 6))
        tk.Label(head, text='IXION 内存修改器', bg=BG, fg=FG, font=(FONT, 19, 'bold')).pack(side='left')
        tk.Label(head, text='  ' + APP_VER + '  ·  实时内存修改  ·  仅支持游戏 1.0.6.5',
                 bg=BG, fg=MUTED, font=(FONT, 9)).pack(side='left', pady=(9, 0))
        self.pill = tk.Label(head, text='●  未检测到游戏', bg=PANEL, fg=MUTED, font=(FONT, 9, 'bold'), padx=10, pady=4)
        self.pill.pack(side='right')

        bar = tk.Frame(r, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill='x', padx=20, pady=(6, 8))
        inner = tk.Frame(bar, bg=PANEL)
        inner.pack(fill='x', padx=14, pady=10)
        self.btn_connect = self._btn(inner, '连接游戏并扫描', self.connect, 'accent')
        self.btn_connect.pack(side='left')
        self.btn_scan = self._btn(inner, '重新扫描（F3）', self.rescan)
        self.btn_scan.pack(side='left', padx=8)
        self.scan_info = tk.Label(inner, text='先在游戏里读档进入存档，再点左侧按钮连接。', bg=PANEL, fg=MUTED,
                                  font=(FONT, 9), anchor='w', justify='left')
        self.scan_info.pack(side='left', padx=10)

        self.banner = tk.Label(r, text='', bg=WARN_BG, fg=WARN_FG, font=(FONT, 9, 'bold'),
                               anchor='w', justify='left', padx=14, pady=8)

        panel = tk.Frame(r, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        panel.pack(fill='both', expand=True, padx=20, pady=(0, 8))
        self.panel = panel

        top = tk.Frame(panel, bg=PANEL)
        top.pack(fill='x', padx=18, pady=(12, 2))
        tk.Label(top, text='把「目标总量」填成想要的数（默认按当前值），点「开始锁定」后工具会每 0.2 秒把资源总量重写回目标值，实现资源无限/不减；'
                           '不锁定时可点「写入一次」。',
                 bg=PANEL, fg=MUTED, font=(FONT, 9), anchor='w', justify='left', wraplength=830).pack(side='left')

        quick = tk.Frame(panel, bg=PANEL)
        quick.pack(fill='x', padx=18, pady=(4, 2))
        tk.Label(quick, text='快捷填充：', bg=PANEL, fg=MUTED, font=(FONT, 9)).pack(side='left')
        self._btn(quick, '全部 99999', lambda: self.quick_fill(99999)).pack(side='left', padx=3)
        self._btn(quick, '全部 999999', lambda: self.quick_fill(999999)).pack(side='left', padx=3)
        self._btn(quick, '×10 当前', self.quick_x10).pack(side='left', padx=3)
        self._btn(quick, '还原当前值', self.quick_restore).pack(side='left', padx=3)

        grid = tk.Frame(panel, bg=PANEL)
        grid.pack(fill='both', expand=True, padx=18, pady=(2, 0))
        grid.columnconfigure(0, weight=1)
        for text, col in (('资源', 0), ('实时总量', 1), ('目标总量', 2)):
            tk.Label(grid, text=text, bg=PANEL, fg=MUTED, font=(FONT, 9, 'bold')).grid(
                row=0, column=col, sticky='w' if col == 0 else 'e',
                padx=(0 if col == 0 else 12, 0), pady=(0, 2))
        for i, (idx, zh, en) in enumerate(core.RESOURCES):
            row = i + 1
            tk.Label(grid, text='%s  %s' % (zh, en), bg=PANEL, fg=FG, font=(FONT, 10), anchor='w').grid(
                row=row, column=0, sticky='w', pady=1)
            cv = tk.StringVar(value='—')
            self.cur_vars[idx] = cv
            cl = tk.Label(grid, textvariable=cv, bg=PANEL, fg=ACCENT, font=(FONT, 11, 'bold'), anchor='e', width=11)
            cl.grid(row=row, column=1, sticky='e', padx=(0, 20), pady=1)
            self.cur_labels[idx] = cl
            ev = tk.StringVar()
            self.ent_vars[idx] = ev
            e = self._entry(grid, textvariable=ev, width=12)
            e.grid(row=row, column=2, sticky='e', pady=1)
            self.ent_widgets[idx] = e

        bottom = tk.Frame(panel, bg=PANEL)
        bottom.pack(fill='x', padx=18, pady=(8, 12), side='bottom')
        self.btn_lock = self._btn(bottom, '开始锁定（F1）', self.start_lock, 'accent')
        self.btn_lock.pack(side='left')
        self.btn_unlock = self._btn(bottom, '停止锁定（F2）', self.stop_lock)
        self.btn_unlock.pack(side='left', padx=8)
        self.btn_once = self._btn(bottom, '写入一次', self.write_once)
        self.btn_once.pack(side='left')
        self.lock_info = tk.Label(bottom, text='未连接', bg=PANEL, fg=MUTED, font=(FONT, 9))
        self.lock_info.pack(side='right')

        foot = tk.Frame(r, bg=BG)
        foot.pack(fill='x', padx=20, pady=(0, 10))
        self.status = tk.Label(foot, text='就绪。热键：F1 开始锁定 / F2 停止锁定 / F3 重新扫描（游戏窗口在前台时也有效）。',
                               bg=BG, fg=MUTED, font=(FONT, 9), anchor='w', justify='left')
        self.status.pack(side='left', fill='x', expand=True)

        self._set_connected(False)

    # ============================== 状态 ==============================
    def set_status(self, text, err=False):
        self.status.configure(text=text, fg=BAD if err else MUTED)

    def show_banner(self, text):
        self.banner.configure(text=text)
        self.banner.pack_forget()
        self.banner.pack(fill='x', padx=20, pady=(0, 8), before=self.panel)

    def hide_banner(self):
        self.banner.pack_forget()

    def _set_connected(self, on):
        for w in self.ent_widgets.values():
            w.configure(state='normal' if on else 'disabled')
        self._set_btn(self.btn_scan, on)
        self._set_btn(self.btn_lock, on, accent=True)
        self._set_btn(self.btn_unlock, on)
        self._set_btn(self.btn_once, on)

    def _boot(self):
        self._poll_process()
        self.root.after(200, self._tick)
        self.root.after(30, self._poll_keys)
        # 如果游戏已经在运行，自动连接扫描（类似风灵月影打开即识别）
        if self._last_pid:
            self.root.after(260, self.connect)

    # ============================== 连接/扫描 ==============================
    def _poll_process(self):
        pid = core.find_process_pid()
        if pid:
            self._last_pid = pid
            if self.gm is None and not self.connecting:
                self.pill.configure(text='●  检测到 IXION（PID %d）' % pid, fg=GOOD)
        else:
            self._last_pid = None
            self.pill.configure(text='●  未检测到游戏', fg=MUTED)

    def connect(self):
        if self.gm is not None or self.connecting:
            return
        pid = core.find_process_pid()
        if not pid:
            self.set_status('没有找到运行中的 Ixion.exe。请先启动游戏并读档进入存档。', err=True)
            if not self.banner.winfo_ismapped():
                self.banner.configure(text='未检测到 IXION 进程（Ixion.exe）。请先启动游戏、进入一个存档后再点「连接游戏并扫描」。')
                self.banner.pack(fill='x', padx=20, pady=(0, 8), before=self.panel)
            return
        self.connecting = True
        self._scan_msgs = []
        self._scan_result = None
        self._scan_error = None
        self._set_btn(self.btn_connect, False)
        self.scan_info.configure(text='正在扫描进程内存（约 2~8 秒）…', fg=MUTED)
        self.set_status('正在连接并扫描游戏内存…')

        def worker():
            try:
                gm = core.GameMemory(progress=lambda s: self._scan_msgs.append(s))
                self._scan_result = gm
            except Exception as e:
                self._scan_error = str(e)

        threading.Thread(target=worker, daemon=True).start()
        if not self._scanning_wait:
            self._scanning_wait = True
            self.root.after(100, self._poll_scan)

    def _poll_scan(self):
        # 在主线程里消化扫描线程的消息与结果（不跨线程碰 tk）
        while self._scan_msgs:
            msg = self._scan_msgs.pop(0)
            self.scan_info.configure(text=msg, fg=MUTED)
        if self._scan_result is not None:
            gm = self._scan_result
            self._scan_result = None
            self._scanning_wait = False
            self._connected(gm)
            return
        if self._scan_error is not None:
            err = self._scan_error
            self._scan_error = None
            self._scanning_wait = False
            self._connect_failed(err)
            return
        if self._scanning_wait:
            self.root.after(100, self._poll_scan)

    def _connected(self, gm):
        self.connecting = False
        self.gm = gm
        self.locking = False
        self.hide_banner()
        kc = gm.kind_counts()
        txt = '已识别 %d 个仓库（小 %d · 中 %d · 大 %d）' % (
            len(gm.stockpiles), kc.get('StockpileSmall', 0), kc.get('StockpileMedium', 0), kc.get('StockpileLarge', 0))
        self.scan_info.configure(text=txt, fg=FG)
        self.pill.configure(text='●  已连接 IXION（PID %d）' % gm.pid, fg=GOOD)
        self._set_connected(True)
        self._set_btn(self.btn_connect, True)
        gm.read_values()
        tot = gm.totals()
        for idx, _zh, _en in core.RESOURCES:
            self.cur_vars[idx].set('{:,}'.format(tot[idx]))
            self.ent_vars[idx].set(str(tot[idx]))
        self.lock_info.configure(text='未锁定', fg=MUTED)
        self.set_status('连接成功。可先填写目标总量，再点「开始锁定」或按 F1。')

    def _connect_failed(self, err):
        self.connecting = False
        self._set_btn(self.btn_connect, True)
        self.scan_info.configure(text='扫描失败', fg=BAD)
        self.set_status('连接失败：%s' % err, err=True)
        messagebox.showerror(APP_TITLE, '连接失败：\n%s' % err)

    def rescan(self):
        if self.connecting:
            return
        if self.locking:
            self.stop_lock()
        if self.gm is not None:
            try:
                self.gm.close()
            except Exception:
                pass
            self.gm = None
        self._set_connected(False)
        self._set_btn(self.btn_connect, True)
        self.connect()

    # ============================== 快捷填充 ==============================
    def _current_vals(self):
        if self.gm is None:
            return [0] * len(core.RESOURCES)
        self.gm.read_values()
        return self.gm.totals()

    def quick_fill(self, value):
        if self.gm is None:
            return
        for idx, _zh, _en in core.RESOURCES:
            self.ent_vars[idx].set(str(value))

    def quick_x10(self):
        if self.gm is None:
            return
        tot = self._current_vals()
        for idx, _zh, _en in core.RESOURCES:
            self.ent_vars[idx].set(str(min(tot[idx] * 10, core.MAX_TARGET)))

    def quick_restore(self):
        if self.gm is None:
            return
        tot = self._current_vals()
        for idx, _zh, _en in core.RESOURCES:
            self.ent_vars[idx].set(str(tot[idx]))

    # ============================== 锁定 / 写入 ==============================
    def _collect_targets(self, report_errors=True):
        targets = {}
        for idx, zh, _en in core.RESOURCES:
            raw = self.ent_vars[idx].get().strip().replace(',', '').replace('，', '')
            if raw == '':
                if report_errors:
                    messagebox.showerror(APP_TITLE, '「%s」的目标总量不能为空。' % zh)
                    return None
                continue
            try:
                v = int(raw)
            except ValueError:
                if report_errors:
                    messagebox.showerror(APP_TITLE, '「%s」的目标总量不是合法整数：%r' % (zh, raw))
                    return None
                continue
            if v < 0 or v > core.MAX_TARGET:
                if report_errors:
                    messagebox.showerror(APP_TITLE, '「%s」的目标总量需在 0 ~ %s 之间。' % (zh, '{:,}'.format(core.MAX_TARGET)))
                    return None
                continue
            targets[idx] = v
        return targets

    def start_lock(self):
        if self.gm is None:
            return
        targets = self._collect_targets()
        if targets is None:
            return
        self.lock_targets = targets
        self.locking = True
        try:
            n = self.gm.write_allocation(targets)
        except Exception as e:
            self.locking = False
            self.set_status('写入失败：%s' % e, err=True)
            return
        self.lock_info.configure(text='●  锁定中：%d 项资源 · 每 0.2s 重写' % len(targets), fg=GOOD)
        self.set_status('已开始锁定（写入 %d 个仓库）。资源总量会持续保持在目标值；按 F2 停止。' % n)

    def stop_lock(self):
        if self.locking:
            self.locking = False
            self.lock_targets = {}
            if self.gm is not None:
                self.lock_info.configure(text='已停止锁定（资源停留在最后一次写入的数值）', fg=WARN_FG)
            self.set_status('已停止锁定。')
        elif self.gm is not None:
            self.lock_info.configure(text='未锁定', fg=MUTED)

    def write_once(self):
        if self.gm is None:
            return
        targets = self._collect_targets()
        if targets is None:
            return
        try:
            n = self.gm.write_allocation(targets)
        except Exception as e:
            self.set_status('写入失败：%s' % e, err=True)
            return
        self.gm.read_values()
        tot = self.gm.totals()
        for idx, _zh, _en in core.RESOURCES:
            self.cur_vars[idx].set('{:,}'.format(tot[idx]))
        self.set_status('已写入一次（%d 个仓库被改写）。未开启锁定，游戏会继续正常消耗/生产。' % n)

    # ============================== 定时刷新 ==============================
    def _tick(self):
        try:
            self._tick_n += 1
            if self.gm is not None:
                # 每 ~2 秒确认一次进程还在
                if self._tick_n % 8 == 0 and not core.find_process_pid():
                    self._on_game_gone()
                else:
                    if self.locking and self.lock_targets:
                        try:
                            self.gm.write_allocation(self.lock_targets)
                        except Exception as e:
                            self._on_game_gone('写入失败：%s' % e)
                            raise
                    self.gm.read_values()
                    tot = self.gm.totals()
                    for idx, _zh, _en in core.RESOURCES:
                        self.cur_vars[idx].set('{:,}'.format(tot[idx]))
                    if self.locking:
                        # 锁定期间目标框与实时值保持一致
                        pass
            else:
                if self._tick_n % 8 == 0:
                    self._poll_process()
        except Exception:
            pass
        finally:
            self.root.after(220, self._tick)

    def _on_game_gone(self, reason=None):
        if self.gm is not None:
            try:
                self.gm.close()
            except Exception:
                pass
        self.gm = None
        self.locking = False
        self.lock_targets = {}
        self._set_connected(False)
        self._set_btn(self.btn_connect, True)
        self.pill.configure(text='●  游戏连接已断开', fg=BAD)
        self.scan_info.configure(text='连接已断开', fg=BAD)
        self.lock_info.configure(text='未连接', fg=MUTED)
        for idx, _zh, _en in core.RESOURCES:
            self.cur_vars[idx].set('—')
        self.banner.configure(text='与游戏的连接已断开（游戏退出或在读档时重建了内存）。请重新点「连接游戏并扫描」。')
        if not self.banner.winfo_ismapped():
            self.banner.pack(fill='x', padx=20, pady=(0, 8), before=self.panel)
        self.set_status(reason or '游戏已退出，连接断开。', err=True)

    # ============================== 热键 ==============================
    def _poll_keys(self):
        try:
            u = ctypes.windll.user32
            for vk in (VK_F1, VK_F2, VK_F3):
                down = bool(u.GetAsyncKeyState(vk) & 0x8000)
                if down and not self._key_prev[vk]:
                    if vk == VK_F1:
                        self.start_lock()
                    elif vk == VK_F2:
                        self.stop_lock()
                    elif vk == VK_F3:
                        self.rescan()
                self._key_prev[vk] = down
        except Exception:
            pass
        self.root.after(30, self._poll_keys)

    # ============================== 退出 ==============================
    def on_close(self):
        self.locking = False
        if self.gm is not None:
            try:
                self.gm.close()
            except Exception:
                pass
            self.gm = None
        self.root.destroy()


def resource_path(name):
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def main():
    _enable_dpi()
    root = tk.Tk()
    try:
        root.iconbitmap(resource_path('icon.ico'))
    except Exception:
        pass
    app = MemTrainerApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
