# -*- coding: utf-8 -*-
"""
IXION 存档修改器 —— 图形界面（tkinter）
用法：python ixion_trainer.py   或双击打包好的 exe
"""
import os
import sys
import time
import ctypes
import tkinter as tk
from tkinter import ttk, messagebox, font as tkfont

import ixion_core as core

APP_TITLE = 'IXION 存档修改器'
APP_VER = 'v1.0'

# ---------------- 配色 ----------------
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


def _enable_dpi():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class TrainerApp:
    def __init__(self, root):
        self.root = root
        self.slots = []
        self.snap = None
        self.current_slot = None
        self.backup_root = core.default_backup_root()

        # 动态变量
        self.cur_vars = {}      # idx -> StringVar 当前总量
        self.ent_vars = {}      # idx -> StringVar 目标总量
        self.ent_widgets = {}
        self.cur_labels = {}
        self.cheat_vars = {}    # key -> BooleanVar
        self.setting_vars = {}  # key -> BooleanVar
        self.cheat_widgets = []
        self.setting_widgets = []
        self.science_var = tk.StringVar()
        self.science_entry = None
        self.apply_res_btn = None
        self.apply_cheat_btn = None

        self._setup_style()
        self._build_ui()
        self.root.after(80, self._boot)

    # ============================== 样式 ==============================
    def _setup_style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use('clam')
        except Exception:
            pass
        self.root.option_add('*TCombobox*Listbox.background', PANEL2)
        self.root.option_add('*TCombobox*Listbox.foreground', FG)
        self.root.option_add('*TCombobox*Listbox.selectBackground', ACCENT)
        self.root.option_add('*TCombobox*Listbox.selectForeground', ACCENT_FG)
        self.root.option_add('*TCombobox*Listbox.font', (FONT, 10))
        st.configure('Dark.TCombobox',
                     fieldbackground=INPUT_BG, background=PANEL2, foreground=FG,
                     arrowcolor=FG, bordercolor=BORDER, lightcolor=PANEL2, darkcolor=PANEL2,
                     selectbackground=INPUT_BG, selectforeground=FG, padding=6)
        st.map('Dark.TCombobox',
               fieldbackground=[('readonly', INPUT_BG)],
               foreground=[('readonly', FG), ('disabled', MUTED)],
               background=[('readonly', PANEL2)],
               arrowcolor=[('disabled', MUTED)],
               selectbackground=[('readonly', INPUT_BG)],
               selectforeground=[('readonly', FG)])
        st.configure('Dark.TNotebook', background=BG, borderwidth=0, tabmargins=[0, 0, 0, 0])
        st.configure('Dark.TNotebook.Tab', background=PANEL2, foreground=MUTED,
                     padding=[20, 9], font=(FONT, 10, 'bold'), borderwidth=0, focuscolor=PANEL2)
        st.map('Dark.TNotebook.Tab',
               background=[('selected', PANEL), ('active', '#2b354a')],
               foreground=[('selected', ACCENT), ('active', FG)],
               padding=[('selected', [20, 9])])

    # ============================== 控件工厂 ==============================
    def _btn(self, parent, text, cmd, kind='normal', **kw):
        if kind == 'accent':
            bg, fg, abg = ACCENT, ACCENT_FG, ACCENT_HOVER
        elif kind == 'ghost':
            bg, fg, abg = PANEL2, FG, '#2f3a50'
        else:
            bg, fg, abg = PANEL2, FG, '#2f3a50'
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg,
                      activebackground=abg, activeforeground=fg if kind != 'accent' else ACCENT_FG,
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
        b._hover_bg = abg
        return b

    def _set_btn(self, btn, enabled):
        if enabled:
            btn.configure(state='normal', bg=btn._normal_bg)
        else:
            btn.configure(state='disabled', bg='#2a3042', disabledforeground='#5c657a')

    def _entry(self, parent, textvariable=None, width=12, justify='right'):
        e = tk.Entry(parent, textvariable=textvariable, width=width, justify=justify,
                     bg=INPUT_BG, fg=FG, insertbackground=FG, relief='flat',
                     highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT,
                     font=(FONT, 10), disabledbackground='#161b26', disabledforeground='#5c657a')
        return e

    # ============================== 界面 ==============================
    def _build_ui(self):
        r = self.root
        r.configure(bg=BG)
        r.geometry('900x830')
        r.minsize(880, 790)
        r.title(APP_TITLE)

        # ---------- 头部 ----------
        head = tk.Frame(r, bg=BG)
        head.pack(fill='x', padx=20, pady=(16, 8))
        tk.Label(head, text='IXION 存档修改器', bg=BG, fg=FG, font=(FONT, 19, 'bold')).pack(side='left')
        tk.Label(head, text='  ' + APP_VER + '  ·  资源编辑 / 作弊开关 / 自动备份 / 校验修复',
                 bg=BG, fg=MUTED, font=(FONT, 9)).pack(side='left', pady=(9, 0))
        self.game_pill = tk.Label(head, text='', bg=PANEL, fg=GOOD, font=(FONT, 9, 'bold'), padx=10, pady=4)
        self.game_pill.pack(side='right')

        # ---------- 槽位栏 ----------
        bar = tk.Frame(r, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill='x', padx=20, pady=(6, 10))
        inner = tk.Frame(bar, bg=PANEL)
        inner.pack(fill='x', padx=14, pady=12)
        tk.Label(inner, text='存档槽位', bg=PANEL, fg=MUTED, font=(FONT, 9)).grid(row=0, column=0, sticky='w')
        self.slot_box = ttk.Combobox(inner, style='Dark.TCombobox', state='readonly', font=(FONT, 10))
        self.slot_box.grid(row=1, column=0, sticky='we', padx=(0, 10), pady=(4, 0))
        self.slot_box.bind('<<ComboboxSelected>>', self._on_slot_selected)
        btns = tk.Frame(inner, bg=PANEL)
        btns.grid(row=1, column=1, sticky='e', pady=(4, 0))
        self.btn_refresh = self._btn(btns, '刷新列表', self.refresh_slots)
        self.btn_refresh.pack(side='left', padx=4)
        self.btn_open = self._btn(btns, '打开存档目录', self.open_slot_dir)
        self.btn_open.pack(side='left', padx=4)
        self.btn_restore = self._btn(btns, '恢复最近备份', self.restore_backup)
        self.btn_restore.pack(side='left', padx=4)
        inner.columnconfigure(0, weight=1)
        self.slot_path_lbl = tk.Label(bar, text='', bg=PANEL, fg=MUTED, font=(FONT, 8), anchor='w')
        self.slot_path_lbl.pack(fill='x', padx=14, pady=(0, 10))

        # ---------- 警告横幅 ----------
        self.banner = tk.Label(r, text='', bg=WARN_BG, fg=WARN_FG, font=(FONT, 9, 'bold'),
                               anchor='w', justify='left', padx=14, pady=8)

        # ---------- 主区域 Notebook ----------
        self.nb = ttk.Notebook(r, style='Dark.TNotebook')
        self.nb.pack(fill='both', expand=True, padx=20, pady=(0, 8))
        self.tab_res = tk.Frame(self.nb, bg=PANEL)
        self.tab_cheat = tk.Frame(self.nb, bg=PANEL)
        self.nb.add(self.tab_res, text='  资源修改  ')
        self.nb.add(self.tab_cheat, text='  作弊开关（实验）  ')
        self._build_res_tab()
        self._build_cheat_tab()

        # ---------- 状态栏 ----------
        foot = tk.Frame(r, bg=BG)
        foot.pack(fill='x', padx=20, pady=(0, 12))
        self.status = tk.Label(foot, text='就绪', bg=BG, fg=MUTED, font=(FONT, 9), anchor='w')
        self.status.pack(side='left', fill='x', expand=True)

    # ------------------------------ 资源页 ------------------------------
    def _build_res_tab(self):
        t = self.tab_res
        bottom = tk.Frame(t, bg=PANEL)
        bottom.pack(fill='x', padx=18, pady=(8, 12), side='bottom')
        self.res_info = tk.Label(bottom, text='', bg=PANEL, fg=MUTED, font=(FONT, 9), anchor='w')
        self.res_info.pack(side='left')
        self.apply_res_btn = self._btn(bottom, '写入存档（自动备份 + 重算校验）', self.apply_resources, kind='accent')
        self.apply_res_btn.pack(side='right')

        top = tk.Frame(t, bg=PANEL)
        top.pack(fill='x', padx=18, pady=(10, 2))
        tk.Label(top, text='把「目标总量」改成你想要的数，点下面写入即可。数值会按仓库大小（小/中/大）分摊到所有能存放该资源的仓库。',
                 bg=PANEL, fg=MUTED, font=(FONT, 9), anchor='w', justify='left', wraplength=820).pack(side='left')

        quick = tk.Frame(t, bg=PANEL)
        quick.pack(fill='x', padx=18, pady=(2, 2))
        tk.Label(quick, text='快捷填充：', bg=PANEL, fg=MUTED, font=(FONT, 9)).pack(side='left')
        self._btn(quick, '全部 ×2', self.quick_double).pack(side='left', padx=3)
        self._btn(quick, '全部 9999', lambda: self.quick_fill(9999)).pack(side='left', padx=3)
        self._btn(quick, '全部 99999', lambda: self.quick_fill(99999)).pack(side='left', padx=3)
        self._btn(quick, '还原为当前值', self.quick_restore).pack(side='left', padx=3)

        grid = tk.Frame(t, bg=PANEL)
        grid.pack(fill='both', expand=True, padx=18, pady=(2, 0))
        grid.columnconfigure(0, weight=1)
        hdr = [('资源', 0), ('当前总量', 1), ('目标总量', 2)]
        for text, col in hdr:
            tk.Label(grid, text=text, bg=PANEL, fg=MUTED, font=(FONT, 9, 'bold')).grid(
                row=0, column=col, sticky='w' if col == 0 else 'e', padx=(0 if col == 0 else 12, 0), pady=(0, 2))

        for i, (idx, zh, en) in enumerate(core.RESOURCES):
            row = i + 1
            name = tk.Label(grid, text='%s  %s' % (zh, en), bg=PANEL, fg=FG, font=(FONT, 10), anchor='w')
            name.grid(row=row, column=0, sticky='w', pady=1)
            cv = tk.StringVar(value='—')
            self.cur_vars[idx] = cv
            cl = tk.Label(grid, textvariable=cv, bg=PANEL, fg=ACCENT, font=(FONT, 11, 'bold'), anchor='e', width=10)
            cl.grid(row=row, column=1, sticky='e', padx=(0, 20), pady=1)
            self.cur_labels[idx] = cl
            ev = tk.StringVar()
            self.ent_vars[idx] = ev
            e = self._entry(grid, textvariable=ev, width=12, justify='right')
            e.grid(row=row, column=2, sticky='e', pady=1)
            self.ent_widgets[idx] = e

    # ------------------------------ 作弊页 ------------------------------
    def _build_cheat_tab(self):
        t = self.tab_cheat
        tk.Label(t, text='以下开关直接改 Player.sav。资源修改已按真实存档结构验证；这里的作弊标志/沙盒设置属于实验性功能，'
                         '不保证游戏一定生效（部分模式可能会强制覆盖）。写入前同样会自动备份整个槽位。',
                 bg=PANEL, fg=MUTED, font=(FONT, 9), justify='left', anchor='w', wraplength=820).pack(
            fill='x', padx=18, pady=(14, 8))

        cols = tk.Frame(t, bg=PANEL)
        cols.pack(fill='both', expand=True, padx=18, pady=(0, 4))
        cols.columnconfigure(0, weight=1, uniform='c')
        cols.columnconfigure(1, weight=1, uniform='c')

        bottom = tk.Frame(t, bg=PANEL)
        bottom.pack(fill='x', padx=18, pady=(8, 12), side='bottom')
        tk.Label(bottom, text='勾选即开启；核心作弊标志里「解锁全部科技」一般是真家伙，沙盒开关看游戏心情。',
                 bg=PANEL, fg=MUTED, font=(FONT, 9)).pack(side='left')
        self.apply_cheat_btn = self._btn(bottom, '写入作弊设置', self.apply_cheats, kind='accent')
        self.apply_cheat_btn.pack(side='right')

        left = tk.Frame(cols, bg=PANEL2, highlightthickness=1, highlightbackground=BORDER)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 8))
        tk.Label(left, text='作弊标志  PlayerState.cheat', bg=PANEL2, fg=ACCENT, font=(FONT, 10, 'bold'), anchor='w').pack(
            fill='x', padx=12, pady=(10, 4))
        for key, label in core.CHEAT_FLAGS:
            var = tk.BooleanVar(value=False)
            self.cheat_vars[key] = var
            cb = tk.Checkbutton(left, text=label, variable=var, bg=PANEL2, fg=FG, selectcolor=INPUT_BG,
                                activebackground=PANEL2, activeforeground=FG, highlightthickness=0, bd=0,
                                font=(FONT, 10), anchor='w', padx=2, pady=4, cursor='hand2')
            cb.pack(fill='x', padx=12)
            self.cheat_widgets.append(cb)
        tk.Label(left, text='', bg=PANEL2).pack(pady=4)
        sci = tk.Frame(left, bg=PANEL2)
        sci.pack(fill='x', padx=14, pady=(2, 12))
        tk.Label(sci, text='科研点数  science', bg=PANEL2, fg=MUTED, font=(FONT, 9)).pack(side='left')
        self.science_entry = self._entry(sci, textvariable=self.science_var, width=10)
        self.science_entry.pack(side='right')

        right = tk.Frame(cols, bg=PANEL2, highlightthickness=1, highlightbackground=BORDER)
        right.grid(row=0, column=1, sticky='nsew', padx=(8, 0))
        tk.Label(right, text='沙盒设置  PlayerSettings', bg=PANEL2, fg=ACCENT, font=(FONT, 10, 'bold'), anchor='w').pack(
            fill='x', padx=12, pady=(10, 4))
        for key, label in core.SETTING_FLAGS:
            var = tk.BooleanVar(value=False)
            self.setting_vars[key] = var
            cb = tk.Checkbutton(right, text=label, variable=var, bg=PANEL2, fg=FG, selectcolor=INPUT_BG,
                                activebackground=PANEL2, activeforeground=FG, highlightthickness=0, bd=0,
                                font=(FONT, 10), anchor='w', padx=2, pady=3, cursor='hand2')
            cb.pack(fill='x', padx=12)
            self.setting_widgets.append(cb)
        tk.Label(right, text='', bg=PANEL2).pack(pady=2)

    # ============================== 启动与槽位 ==============================
    def _boot(self):
        self.refresh_slots()
        self._poll_game()

    def _poll_game(self):
        try:
            running = core.is_game_running()
            if running:
                self.game_pill.configure(text='●  IXION 正在运行', fg=BAD)
            else:
                self.game_pill.configure(text='●  游戏未运行', fg=GOOD)
        except Exception:
            pass
        self.root.after(4000, self._poll_game)

    def _slot_display(self, s):
        suffix = '' if s.editable else '   [二进制自动存档 · 不可编辑]'
        return '%s  ·  %s  ·  %s%s' % (s.key, s.title, s.sort_time, suffix)

    def refresh_slots(self, select_key=None):
        old_key = select_key or (self.current_slot.key if self.current_slot else None)
        try:
            self.slots = core.list_slots()
        except Exception as e:
            self.slots = []
            self.set_status('读取存档列表失败：%s' % e, err=True)
        displays = [self._slot_display(s) for s in self.slots]
        self.slot_box['values'] = displays
        if not self.slots:
            self.slot_box.set('')
            self._show_empty('没有找到 IXION 存档。请先确认游戏存档目录是否存在：\n%s' % core.default_save_root())
            return
        target = None
        if old_key is not None:
            for i, s in enumerate(self.slots):
                if s.key == old_key:
                    target = i
                    break
        if target is None:
            for i, s in enumerate(self.slots):
                if s.editable:
                    target = i
                    break
        if target is None:
            target = 0
        self.slot_box.current(target)
        self._on_slot_selected()

    def _on_slot_selected(self, _evt=None):
        idx = self.slot_box.current()
        if idx < 0 or idx >= len(self.slots):
            return
        slot = self.slots[idx]
        self.current_slot = slot
        self.slot_path_lbl.configure(text=slot.path)
        self._hide_banner()
        if not slot.editable:
            self.snap = None
            self._clear_ui()
            self._set_edit_enabled(False)
            self._show_banner('「%s」是自动存档，采用二进制序列化格式，本工具不支持编辑。请选择其他手动存档（例如 保存 29）。' % slot.key)
            self.set_status('当前槽位不可编辑。')
            return
        self.set_status('正在读取存档 %s …' % slot.key)
        self.root.configure(cursor='watch')
        self.root.update_idletasks()
        try:
            snap = core.Snapshot(slot.path)
        except Exception as e:
            self.snap = None
            self._clear_ui()
            self._set_edit_enabled(False)
            self.set_status('读取失败：%s' % e, err=True)
            messagebox.showerror(APP_TITLE, '读取存档失败：\n%s' % e)
            self.root.configure(cursor='')
            return
        finally:
            self.root.configure(cursor='')
        self.snap = snap
        self._fill_ui_from_snapshot()
        self._set_edit_enabled(True)
        n_piles = len(snap.stockpiles)
        if n_piles == 0:
            self._show_banner('这个存档里还没有任何仓库建筑（章节刚开始？），所以没有资源可改。先去游戏里造几个仓库并存个档吧。')
        self.set_status('已读取：%s   仓库 %d 个' % (slot.title, n_piles))

    # ============================== UI 填充 ==============================
    def _fill_ui_from_snapshot(self):
        snap = self.snap
        for idx, zh, en in core.RESOURCES:
            cur = snap.totals[idx] if idx < len(snap.totals) else 0
            self.cur_vars[idx].set('{:,}'.format(cur))
            self.ent_vars[idx].set(str(cur))
            self.cur_labels[idx].configure(fg=ACCENT if cur > 0 else MUTED)
        flags = snap.flag_values()
        for key in self.cheat_vars:
            self.cheat_vars[key].set(bool(flags['cheat'].get(key, False)))
        for key in self.setting_vars:
            self.setting_vars[key].set(bool(flags['settings'].get(key, False)))
        self.science_var.set('' if flags['science'] is None else str(flags['science']))
        self.res_info.configure(text='仓库 %d 个 · 资源总量取所有仓库建筑 availableStock 之和' % len(snap.stockpiles))

    def _clear_ui(self):
        for idx, _zh, _en in core.RESOURCES:
            self.cur_vars[idx].set('—')
            self.ent_vars[idx].set('')
            self.cur_labels[idx].configure(fg=MUTED)
        for v in list(self.cheat_vars.values()) + list(self.setting_vars.values()):
            v.set(False)
        self.science_var.set('')
        self.res_info.configure(text='')

    def _set_edit_enabled(self, enabled):
        state = 'normal' if enabled else 'disabled'
        for e in self.ent_widgets.values():
            e.configure(state=state)
        for w in self.cheat_widgets + self.setting_widgets:
            w.configure(state=state)
        if self.science_entry is not None:
            self.science_entry.configure(state=state)
        self._set_btn(self.apply_res_btn, enabled)
        self._set_btn(self.apply_cheat_btn, enabled)
        self._set_btn(self.btn_restore, enabled)

    def _show_empty(self, msg):
        self.snap = None
        self._clear_ui()
        self._set_edit_enabled(False)
        self._show_banner(msg)

    def _show_banner(self, text):
        self.banner.configure(text=text)
        self.banner.pack_forget()
        self.banner.pack(fill='x', padx=20, pady=(0, 8), before=self.nb)

    def _hide_banner(self):
        self.banner.pack_forget()

    def set_status(self, text, err=False):
        self.status.configure(text=text, fg=BAD if err else MUTED)

    # ============================== 快捷填充 ==============================
    def _current_int(self, idx):
        try:
            return int(self.snap.totals[idx]) if self.snap else 0
        except Exception:
            return 0

    def quick_fill(self, value):
        if not self.snap:
            return
        for idx, _zh, _en in core.RESOURCES:
            self.ent_vars[idx].set(str(value))

    def quick_double(self):
        if not self.snap:
            return
        for idx, _zh, _en in core.RESOURCES:
            cur = self._current_int(idx)
            val = min(cur * 2, 999999) if cur > 0 else 0
            self.ent_vars[idx].set(str(val))
        self.set_status('已按当前总量 ×2 填充（原本为 0 的资源保持 0，可用 9999 按钮拉满）。')

    def quick_restore(self):
        if not self.snap:
            return
        for idx, _zh, _en in core.RESOURCES:
            self.ent_vars[idx].set(str(self._current_int(idx)))
        self.set_status('已还原为当前存档数值。')

    # ============================== 写入：资源 ==============================
    def _confirm_game_running(self, action_name):
        if not core.is_game_running():
            return True
        return messagebox.askyesno(
            APP_TITLE,
            '检测到 IXION 正在运行。\n游戏运行时修改存档通常不会立刻生效，而且游戏退出/保存时可能把修改覆盖掉。\n\n'
            '建议先回到主菜单或退出游戏。仍要继续%s吗？' % action_name)

    def apply_resources(self):
        if not self.snap or not self.current_slot:
            return
        snap = self.snap
        targets = {}
        for idx, zh, en in core.RESOURCES:
            raw = self.ent_vars[idx].get().strip().replace(',', '').replace('，', '')
            if raw == '':
                continue
            try:
                val = int(raw)
            except ValueError:
                messagebox.showerror(APP_TITLE, '「%s」的目标总量不是合法整数：%r' % (zh, raw))
                return
            if val < 0:
                messagebox.showerror(APP_TITLE, '「%s」的目标总量不能是负数。' % zh)
                return
            if val > 999999:
                messagebox.showerror(APP_TITLE, '「%s」的目标总量过大（上限 999999）。' % zh)
                return
            if val != snap.totals[idx]:
                targets[idx] = val
        if not targets:
            self.set_status('资源数值没有变化，无需写入。')
            return
        if not snap.stockpiles:
            messagebox.showwarning(APP_TITLE, '这个存档里没有任何仓库建筑，无法写入资源。')
            return
        # 预览
        lines = []
        for idx, old, new in sorted(((i, snap.totals[i], v) for i, v in targets.items())):
            zh = core.RESOURCES_BY_IDX[idx][1]
            lines.append('  %s：%s → %s' % (zh, '{:,}'.format(old), '{:,}'.format(new)))
        msg = '将向存档「%s」写入以下修改：\n\n%s\n\n写入前会自动备份整个槽位，并重算 SaveState.sav 中的 CRC32 校验。\n继续？' % (
            self.current_slot.title, '\n'.join(lines))
        if len(lines) > 12:
            msg = '将向存档「%s」写入 %d 项资源修改：\n\n%s\n  ……\n\n写入前会自动备份整个槽位，并重算 CRC32 校验。\n继续？' % (
                self.current_slot.title, len(lines), '\n'.join(lines[:12]))
        if not messagebox.askyesno(APP_TITLE, msg):
            return
        if not self._confirm_game_running('写入资源'):
            return
        self._set_edit_enabled(False)
        self.set_status('正在写入资源修改…')
        self.root.configure(cursor='watch')
        self.root.update_idletasks()
        try:
            result = core.apply_resource_targets(snap, targets, self.backup_root)
        except Exception as e:
            self.root.configure(cursor='')
            self._set_edit_enabled(True)
            self.set_status('写入失败：%s' % e, err=True)
            messagebox.showerror(APP_TITLE, '写入失败：\n%s\n\n原存档文件未被修改（或已可从备份恢复）。' % e)
            return
        finally:
            self.root.configure(cursor='')
        self._reload_after_write()
        if result['backup']:
            self.set_status('写入成功：%d 项资源已更新。备份：%s' % (len(result['summary']), result['backup']))
        else:
            self.set_status('没有产生实际修改。')
        if result['warnings']:
            messagebox.showwarning(APP_TITLE, '部分资源被跳过：\n' + '\n'.join(result['warnings']))

    # ============================== 写入：作弊 ==============================
    def apply_cheats(self):
        if not self.snap or not self.current_slot:
            return
        snap = self.snap
        orig = snap.flag_values()
        cheat = {k: bool(v.get()) for k, v in self.cheat_vars.items() if k in snap.cheat_nodes}
        settings = {k: bool(v.get()) for k, v in self.setting_vars.items() if k in snap.setting_nodes}
        science = None
        raw = self.science_var.get().strip().replace(',', '').replace('，', '')
        if raw != '' and snap.science_node is not None:
            try:
                science = int(raw)
            except ValueError:
                messagebox.showerror(APP_TITLE, '科研点数不是合法整数：%r' % raw)
                return
            if science < 0 or science > 99999999:
                messagebox.showerror(APP_TITLE, '科研点数需在 0 ~ 99999999 之间。')
                return
        # 差异预览
        lines = []
        for k, label in core.CHEAT_FLAGS:
            if k in cheat and orig['cheat'].get(k) != cheat[k]:
                lines.append('  [作弊标志] %s：%s → %s' % (label, '开' if orig['cheat'].get(k) else '关', '开' if cheat[k] else '关'))
        labels = dict(core.SETTING_FLAGS)
        for k, label in core.SETTING_FLAGS:
            if k in settings and orig['settings'].get(k) != settings[k]:
                lines.append('  [沙盒设置] %s：%s → %s' % (label, '开' if orig['settings'].get(k) else '关', '开' if settings[k] else '关'))
        if science is not None and orig['science'] is not None and science != orig['science']:
            lines.append('  [科研点数] %s → %s' % (orig['science'], science))
        if not lines:
            self.set_status('作弊设置没有变化，无需写入。')
            return
        msg = '将向存档「%s」写入以下作弊设置：\n\n%s\n\n写入前会自动备份整个槽位，并重算 CRC32 校验。\n' \
              '注意：这些开关属于实验性功能，游戏不一定会全部生效。\n继续？' % (self.current_slot.title, '\n'.join(lines))
        if not messagebox.askyesno(APP_TITLE, msg):
            return
        if not self._confirm_game_running('写入作弊设置'):
            return
        self._set_edit_enabled(False)
        self.set_status('正在写入作弊设置…')
        self.root.configure(cursor='watch')
        self.root.update_idletasks()
        try:
            result = core.apply_player_changes(snap, cheat=cheat, settings=settings, science=science, backup_root=self.backup_root)
        except Exception as e:
            self.root.configure(cursor='')
            self._set_edit_enabled(True)
            self.set_status('写入失败：%s' % e, err=True)
            messagebox.showerror(APP_TITLE, '写入失败：\n%s' % e)
            return
        finally:
            self.root.configure(cursor='')
        self._reload_after_write()
        if result['backup']:
            self.set_status('写入成功：%d 项设置已更新。备份：%s' % (len(result['changed']), result['backup']))
        else:
            self.set_status('没有产生实际修改。')

    def _reload_after_write(self):
        """写完重新读取槽位（校验和/数值都刷新）。"""
        try:
            snap = core.Snapshot(self.current_slot.path)
            self.snap = snap
            self._fill_ui_from_snapshot()
        except Exception as e:
            self.set_status('重新读取失败：%s' % e, err=True)
        self._set_edit_enabled(True)

    # ============================== 其它操作 ==============================
    def open_slot_dir(self):
        slot = self.current_slot
        path = slot.path if slot else core.default_save_root()
        try:
            if os.path.isdir(path):
                os.startfile(path)
            else:
                messagebox.showinfo(APP_TITLE, '目录不存在：\n%s' % path)
        except Exception as e:
            messagebox.showinfo(APP_TITLE, '无法打开目录：\n%s\n%s' % (path, e))

    def restore_backup(self):
        slot = self.current_slot
        if not slot:
            return
        backups = core.list_backups(self.backup_root, slot.key)
        if not backups:
            messagebox.showinfo(APP_TITLE, '还没有这个槽位的备份。\n备份目录：%s' % self.backup_root)
            return
        latest = backups[0]
        name = os.path.basename(latest)
        if not messagebox.askyesno(APP_TITLE, '将用最近一次备份覆盖当前槽位「%s」的全部文件：\n\n%s\n\n'
                                              '当前未备份的修改会丢失。继续？' % (slot.title, name)):
            return
        if not self._confirm_game_running('恢复备份'):
            return
        try:
            n = core.restore_backup(latest, slot.path)
        except Exception as e:
            messagebox.showerror(APP_TITLE, '恢复失败：%s' % e)
            return
        self.set_status('已从备份恢复 %d 个文件：%s' % (n, name))
        try:
            self.snap = core.Snapshot(slot.path)
            self._fill_ui_from_snapshot()
            self._set_edit_enabled(True)
            self._hide_banner()
        except Exception as e:
            self.set_status('恢复后读取失败：%s' % e, err=True)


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
    app = TrainerApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
