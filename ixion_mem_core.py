# -*- coding: utf-8 -*-
"""
IXION 内存修改器核心（标准库 + numpy 可选，不需要）
适用版本：IXION 1.0.6.5 (IL2CPP)

原理（偏移来自 IL2CPP 转储）：
  BuildingState.priorityGiveResources @ +0x48 固定为 -10000000（用作锚点扫描）
  BuildingState.data          @ +0x20 -> BuildingData
  BuildingData.buildingName   @ +0x80 -> string  ("Building/Stockpile_Large_Name" 等)
  BuildingState.availableStock@ +0xA8 -> ResourceContainer
  ResourceContainer.values    @ +0x10 -> int[21] 数组（数据在数组对象 +0x20）
  BuildingState.stockpile     @ +0xE0 -> BuildingActionStateBehaviourStockpile
    .allowedResource          @ +0x10 -> ResourceData（或 null）；ResourceData.type @ +0x58
"""
import ctypes
import re
import struct
import subprocess
import time
from ctypes import wintypes

PROCESS_NAME = 'Ixion.exe'
SUPPORTED_VERSION = '1.0.6.5'

# ResourceData.TYPE
RESOURCES = [
    (0,  '合金', 'Alloy'), (1, '电子元件', 'Electronics'), (2, '食物', 'Food'),
    (3,  '聚合物', 'Polymer'), (4, '废料', 'Waste'), (5, '水', 'Water'),
    (6,  '休眠舱', 'CryonicPod'), (7, '碳', 'Carbon'), (8, '氢', 'Hydrogen'),
    (9,  '冰', 'Ice'), (10, '铁', 'Iron'), (11, '硅', 'Silicon'),
]

KIND_WEIGHTS = {'StockpileSmall': 1.0, 'StockpileMedium': 2.5, 'StockpileLarge': 4.0}

OFF_PRIORITY_GIVE = 0x48
MAGIC = -10000000
PATTERN = struct.pack('<i', MAGIC)

OFF_DATA = 0x20
OFF_AVAIL_STOCK = 0xA8
OFF_STOCKPILE_BEH = 0xE0
DATA_NAME = 0x80
RC_VALUES = 0x10
RESDATA_TYPE = 0x58

ARRAY_DATA = 0x20   # int[] 数据起始偏移
ARRAY_LEN = 21
MAX_TARGET = 9999999


class MBI(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p), ('AllocationBase', ctypes.c_void_p),
                ('AllocationProtect', wintypes.DWORD), ('PartitionId', wintypes.WORD),
                ('RegionSize', ctypes.c_size_t), ('State', wintypes.DWORD),
                ('Protect', wintypes.DWORD), ('Type', wintypes.DWORD)]


def find_process_pid(name=PROCESS_NAME):
    try:
        flags = 0x08000000
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq %s' % name, '/FO', 'CSV', '/NH'],
                           capture_output=True, timeout=5, creationflags=flags)
        out = r.stdout.decode('mbcs', errors='ignore')
        m = re.search(r'"%s","(\d+)"' % re.escape(name), out, re.I)
        return int(m.group(1)) if m else None
    except Exception:
        return None


class MemProcess:
    def __init__(self, pid):
        self.k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k = self.k32
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.VirtualQueryEx.restype = ctypes.c_size_t
        k.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
        k.ReadProcessMemory.restype = wintypes.BOOL
        k.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                        ctypes.POINTER(ctypes.c_size_t)]
        k.WriteProcessMemory.restype = wintypes.BOOL
        k.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                         ctypes.POINTER(ctypes.c_size_t)]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.pid = pid
        self.h = k.OpenProcess(0x1F0FFF, False, pid)
        if not self.h:
            self.h = k.OpenProcess(0x0010 | 0x0020 | 0x0008 | 0x0400, False, pid)
        if not self.h:
            raise OSError('OpenProcess 失败（错误码 %d），试试用管理员身份运行' % ctypes.get_last_error())

    def close(self):
        try:
            if self.h:
                self.k32.CloseHandle(self.h)
        except Exception:
            pass
        self.h = None

    def read(self, addr, size):
        if not self.h:
            return None
        buf = ctypes.create_string_buffer(size)
        n = ctypes.c_size_t(0)
        ok = self.k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, size, ctypes.byref(n))
        if not ok or n.value == 0:
            return None
        return buf.raw[:n.value]

    def write(self, addr, data):
        if not self.h:
            return False
        n = ctypes.c_size_t(0)
        ok = self.k32.WriteProcessMemory(self.h, ctypes.c_void_p(addr), data, len(data), ctypes.byref(n))
        return bool(ok) and n.value == len(data)

    def u64(self, addr):
        b = self.read(addr, 8)
        return struct.unpack('<Q', b)[0] if b and len(b) == 8 else None

    def i32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack('<i', b)[0] if b and len(b) == 4 else None

    def i32_array(self, addr, count):
        b = self.read(addr, 4 * count)
        if not b or len(b) < 4 * count:
            return None
        return list(struct.unpack('<%di' % count, b))

    def csharp_string(self, addr):
        if not addr or addr < 0x10000:
            return None
        b = self.read(addr, 0x80)
        if not b or len(b) < 0x16:
            return None
        ln = struct.unpack('<i', b[0x10:0x14])[0]
        if ln < 0 or ln > 300:
            return None
        b2 = b[0x14:0x14 + ln * 2]
        if len(b2) < ln * 2:
            b2 = self.read(addr + 0x14, ln * 2) or b''
        try:
            return b2.decode('utf-16-le', 'ignore')
        except Exception:
            return None

    # ------------------------------------------------------------
    def private_regions(self):
        regions = []
        addr = 0x10000
        mbi = MBI()
        while True:
            r = self.k32.VirtualQueryEx(self.h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi))
            if not r:
                break
            base = mbi.BaseAddress or 0
            size = mbi.RegionSize
            if mbi.State == 0x1000 and size >= 4096 and mbi.Type == 0x20000:  # MEM_COMMIT, MEM_PRIVATE
                prot = mbi.Protect & 0xff
                if prot in (0x04, 0x08, 0x20, 0x40):
                    regions.append((base, size))
            addr = base + size
            if addr > 0x7FFFFFFFFFFF:
                break
        return regions


class Stockpile:
    __slots__ = ('base', 'name', 'kind', 'weight', 'allowed', 'vals_ptr', 'values')

    def __init__(self, base, name, kind, weight, allowed, vals_ptr, values):
        self.base = base
        self.name = name
        self.kind = kind          # StockpileSmall / Medium / Large
        self.weight = weight
        self.allowed = allowed    # None=不限 / 0..11 / -2=无法识别
        self.vals_ptr = vals_ptr  # int[] 对象地址
        self.values = values      # list[int] len 21


class GameMemory:
    """连接到 Ixion.exe 后的操作封装。"""

    def __init__(self, progress=None):
        pid = find_process_pid()
        if not pid:
            raise RuntimeError('没有找到 IXION 进程（Ixion.exe）。请先启动游戏并进入存档。')
        self.proc = MemProcess(pid)
        self.pid = pid
        self.stockpiles = []
        self.array_klass = None
        self._progress = progress or (lambda s: None)
        self.scan()

    def close(self):
        self.proc.close()

    # ------------------------------------------------------------
    def scan(self):
        self._progress('正在扫描进程内存（约几秒）…')
        p = self.proc
        t0 = time.time()
        hits = []
        CH = 16 * 1024 * 1024
        for base, size in p.private_regions():
            off = 0
            while off < size:
                ln = min(CH, size - off)
                if ln < 256:
                    break
                buf = p.read(base + off, ln)
                if buf:
                    st = 0
                    while True:
                        i = buf.find(PATTERN, st)
                        if i < 0:
                            break
                        st = i + 1
                        if (i & 3) == 0:
                            hits.append(base + off + i)
                off += ln - 8
        self._progress('发现 %d 个锚点，正在校验建筑指针链…' % len(hits))
        cands = []
        klass_count = {}
        for pos in hits:
            base = pos - OFF_PRIORITY_GIVE
            if base <= 0x10000:
                continue
            k = p.u64(base)
            if not k or k < 0x10000:
                continue
            cs = p.i32(base + 0x3C)
            if cs is None or cs < 0 or cs > 8:
                continue
            if p.i32(base + OFF_PRIORITY_GIVE) != MAGIC:
                continue
            cands.append((base, k))
            klass_count[k] = klass_count.get(k, 0) + 1
        if not klass_count:
            raise RuntimeError('没有识别到 BuildingState 结构（游戏版本可能不是 %s）' % SUPPORTED_VERSION)
        main_klass = max(klass_count, key=klass_count.get)

        piles = []
        array_klasses = {}
        for base, k in cands:
            if k != main_klass:
                continue
            data = p.u64(base + OFF_DATA)
            if not data or data < 0x10000:
                continue
            nm = p.csharp_string(p.u64(data + DATA_NAME) or 0)
            if not nm or 'Stockpile' not in nm:
                continue
            if 'Small' in nm:
                kind = 'StockpileSmall'
            elif 'Medium' in nm:
                kind = 'StockpileMedium'
            elif 'Large' in nm:
                kind = 'StockpileLarge'
            else:
                continue
            av = p.u64(base + OFF_AVAIL_STOCK)
            if not av or av < 0x10000:
                continue
            vp = p.u64(av + RC_VALUES)
            if not vp or vp < 0x10000:
                continue
            ml = p.i32(vp + 0x18)
            if ml != ARRAY_LEN:
                continue
            vals = p.i32_array(vp + ARRAY_DATA, ARRAY_LEN)
            if vals is None:
                continue
            if any(v < 0 or v > 2000000000 for v in vals):
                continue
            vk = p.u64(vp)
            array_klasses[vk] = array_klasses.get(vk, 0) + 1
            allowed = None
            spb = p.u64(base + OFF_STOCKPILE_BEH)
            if spb and spb > 0x10000:
                ar = p.u64(spb + 0x10)
                if ar and ar > 0x10000:
                    t = p.i32(ar + RESDATA_TYPE)
                    allowed = t if (t is not None and 0 <= t <= 20) else -2
            piles.append(Stockpile(base, nm, kind, KIND_WEIGHTS[kind], allowed, vp, vals))
        if not piles:
            raise RuntimeError('找到了建筑结构，但没有解析到仓库（Stockpile）数据。请在游戏里至少建一个仓库再试。')
        self.array_klass = max(array_klasses, key=array_klasses.get) if array_klasses else None
        self.stockpiles = piles
        self.scanned_at = time.time()
        self.scan_seconds = time.time() - t0
        self.klass = main_klass
        self._progress('扫描完成：识别 %d 个仓库建筑' % len(piles))
        return piles

    # ------------------------------------------------------------
    def kind_counts(self):
        out = {}
        for sp in self.stockpiles:
            out[sp.kind] = out.get(sp.kind, 0) + 1
        return out

    def read_values(self):
        """重新从内存读取每个仓库的 21 个 int，并更新 sp.values。"""
        for sp in self.stockpiles:
            v = self.proc.i32_array(sp.vals_ptr + ARRAY_DATA, ARRAY_LEN)
            if v is not None:
                sp.values = v

    def totals(self):
        tot = [0] * len(RESOURCES)
        for sp in self.stockpiles:
            for i in range(len(RESOURCES)):
                tot[i] += sp.values[i]
        return tot

    def plan_allocation(self, targets):
        """
        targets: {资源下标: 目标总量}
        返回 [(Stockpile, [新21个int])]，只包含数值有变化的仓库；
        按仓库大小权重把总量分摊到允许存放该资源的仓库，不相关仓库对应槽位清零。
        """
        result = {}
        for sp in self.stockpiles:
            result[id(sp)] = [sp, list(sp.values)]
        changed = set()
        for idx, target in targets.items():
            if idx < 0 or idx >= len(RESOURCES):
                continue
            target = max(0, min(int(target), MAX_TARGET))
            eligible = [sp for sp in self.stockpiles if sp.allowed is None or sp.allowed == idx]
            if not eligible:
                continue
            wsum = sum(sp.weight for sp in eligible)
            alloc = [int(target * sp.weight / wsum) for sp in eligible]
            left = target - sum(alloc)
            order = sorted(range(len(eligible)), key=lambda j: (-eligible[j].weight, j))
            for k in range(left):
                alloc[order[k % len(order)]] += 1
            for j, sp in enumerate(eligible):
                result[id(sp)][1][idx] = alloc[j]
                changed.add(id(sp))
            for sp in self.stockpiles:
                if sp.allowed is not None and sp.allowed != idx and result[id(sp)][1][idx] != 0:
                    result[id(sp)][1][idx] = 0
                    changed.add(id(sp))
        out = []
        for k in changed:
            sp, arr = result[k]
            if arr != sp.values:
                out.append((sp, arr))
        return out

    def write_allocation(self, targets):
        """把 targets 对应的分配结果写入内存；返回写入的仓库数。"""
        n = 0
        for sp, arr in self.plan_allocation(targets):
            data = struct.pack('<%di' % ARRAY_LEN, *arr)
            if self.proc.write(sp.vals_ptr + ARRAY_DATA, data):
                sp.values = arr
                n += 1
        return n
