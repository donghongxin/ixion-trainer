# -*- coding: utf-8 -*-
"""
IXION 存档核心逻辑（无第三方依赖，仅标准库）
- 宽松解析 IXION 的存档文本（Odin 风格的伪 JSON：$id / $type / $eref / $iref / 位置参数）
- 读取 / 修改仓库建筑 (StockpileSmall / Medium / Large) 的 availableStock（int[21]，索引 = ResourceData.TYPE）
- 修改 Player.sav 中的作弊标志 / 沙盒开关 / 科研点数
- 修改后重算 SaveState.sav 中的 CRC32（zlib crc32，已用原生存档验证）
- 写入前自动备份到 backups/ 目录
"""
import os
import re
import sys
import json
import time
import shutil
import zlib

# ----------------------------------------------------------------------------
# 常量
# ----------------------------------------------------------------------------
# ResourceData.TYPE 枚举（来自游戏 IL2CPP 转储），数组下标即枚举值
RESOURCES = [
    (0,  '合金',     'Alloy'),
    (1,  '电子元件', 'Electronics'),
    (2,  '食物',     'Food'),
    (3,  '聚合物',   'Polymer'),
    (4,  '废料',     'Waste'),
    (5,  '水',       'Water'),
    (6,  '休眠舱',   'CryonicPod'),
    (7,  '碳',       'Carbon'),
    (8,  '氢',       'Hydrogen'),
    (9,  '冰',       'Ice'),
    (10, '铁',       'Iron'),
    (11, '硅',       'Silicon'),
]
EN2IDX = {en: idx for idx, _zh, en in RESOURCES}
MAX_RES = 21  # ResourceContainer 数组长度

# 仓库建筑（BuildingData.name）
STOCKPILE_KINDS = ('StockpileSmall', 'StockpileMedium', 'StockpileLarge')

# PlayerState.cheat 内的布尔作弊标志
CHEAT_FLAGS = [
    ('unlockAllTechnologies',      '解锁全部科技'),
    ('allTechnologiesAreUnlockable', '所有科技均可解锁（无视前置）'),
    ('allStellarObjectAreAccessible', '所有星体均可访问'),
    ('canBuildDebris',             '允许建造残骸相关建筑'),
    ('doNotRotateTorus',           '停止船舱旋转'),
    ('recordIn60fps',              '以 60fps 录制'),
]

# PlayerState.settings 内的沙盒开关（PlayerBoolSetting.value）
SETTING_FLAGS = [
    ('disableHull',                  '关闭船体损伤'),
    ('disableTrust',                 '关闭信任度崩溃'),
    ('disableCitizenDeath',          '禁用市民死亡'),
    ('disableCitizenInjury',         '禁用市民受伤'),
    ('disableCitizenStarving',       '禁用市民挨饿'),
    ('disableBuildingAccidents',     '禁用建筑事故'),
    ('buildBuildingsInstantly',      '建筑瞬间建成'),
    ('buildShipsInstantly',          '舰船瞬间建成'),
    ('shipsTravelInstantly',         '舰船瞬间抵达'),
    ('eventOptionsCompleteInstantly', '事件选项瞬间完成'),
    ('canAddResourcesInStockpile',   '允许直接向仓库添加资源'),
]


def default_save_root():
    env = os.environ.get('IXION_SAVE_ROOT')
    if env:
        return env
    home = os.environ.get('USERPROFILE') or os.path.expanduser('~')
    return os.path.join(home, 'AppData', 'LocalLow', 'BulwarkStudios', 'Ixion', 'Saves')


def default_backup_root():
    env = os.environ.get('IXION_BACKUP_ROOT')
    if env:
        return env
    base = os.path.dirname(os.path.abspath(sys.argv[0])) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, 'backups')


# ----------------------------------------------------------------------------
# 宽松解析器
# ----------------------------------------------------------------------------
class Node:
    __slots__ = ('kind', 'val', 'start', 'end', 'key', 'children')

    def __init__(self, kind, val, start, end):
        self.kind = kind      # object / array / str / int / float / bool / null / ref / raw
        self.val = val
        self.start = start    # 在原始文本中的起止偏移（字符下标）
        self.end = end
        self.key = None
        self.children = None

    def __repr__(self):
        return '<Node %s key=%r val=%r>' % (self.kind, self.key, self.val)


_REF_RE = re.compile(r'\$[a-z]+:(\d+)')
_NUM_RE = re.compile(r'-?\d+')
_FLOAT_RE = re.compile(r'-?(\d+\.\d*|\.\d+)([eE][-+]?\d+)?')
_TOKEN_RE = re.compile(r'[^,\s\]\}]+')
_WS = ' \t\r\n'


class Parser:
    def __init__(self, s):
        self.s = s
        self.i = 0
        self.n = len(s)

    def ws(self):
        s, n, i = self.s, self.n, self.i
        while i < n and s[i] in _WS:
            i += 1
        self.i = i

    def parse(self):
        self.ws()
        node = self.value()
        return node

    def value(self):
        self.ws()
        s = self.s
        c = s[self.i]
        st = self.i
        if c == '{':
            return self.obj()
        if c == '[':
            return self.arr()
        if c == '"':
            v = self.string()
            return Node('str', v, st, self.i)
        m = _REF_RE.match(s, self.i)
        if m:
            self.i = m.end()
            return Node('ref', int(m.group(1)), st, self.i)
        m = _TOKEN_RE.match(s, self.i)
        if not m:
            raise ValueError('unexpected char %r at %d' % (s[self.i], self.i))
        tok = m.group(0)
        self.i = m.end()
        if tok == 'true':
            return Node('bool', True, st, self.i)
        if tok == 'false':
            return Node('bool', False, st, self.i)
        if tok == 'null':
            return Node('null', None, st, self.i)
        if _NUM_RE.fullmatch(tok):
            return Node('int', int(tok), st, self.i)
        if _FLOAT_RE.fullmatch(tok):
            return Node('float', float(tok), st, self.i)
        return Node('raw', tok, st, self.i)

    def string(self):
        s, n = self.s, self.n
        i = self.i
        assert s[i] == '"'
        i += 1
        out = []
        while i < n:
            c = s[i]
            if c == '\\':
                nxt = s[i + 1]
                if nxt == 'u':
                    out.append(chr(int(s[i + 2:i + 6], 16)))
                    i += 6
                else:
                    out.append({'n': '\n', 'r': '\r', 't': '\t', '"': '"', '\\': '\\', '/': '/', 'b': '\b', 'f': '\f'}.get(nxt, nxt))
                    i += 2
            elif c == '"':
                i += 1
                self.i = i
                return ''.join(out)
            else:
                out.append(c)
                i += 1
        raise ValueError('unterminated string')

    def obj(self):
        s = self.s
        st = self.i
        self.i += 1
        node = Node('object', None, st, None)
        node.children = []
        pos = 0
        while True:
            self.ws()
            c = s[self.i]
            if c == '}':
                self.i += 1
                node.end = self.i
                break
            if c == '"':
                k = self.string()
                self.ws()
                # 理论上必有冒号；极少数结构可能没有
                if self.i < self.n and s[self.i] == ':':
                    self.i += 1
                    v = self.value()
                else:
                    v = Node('null', None, self.i, self.i)
                v.key = k
                node.children.append(v)
            elif c in ',}':
                self.i += 1
                if c == '}':
                    node.end = self.i
                    break
                continue
            else:
                v = self.value()
                v.key = ('#pos', pos)
                pos += 1
                node.children.append(v)
            self.ws()
            if self.i < self.n and s[self.i] == ',':
                self.i += 1
        return node

    def arr(self):
        s = self.s
        st = self.i
        self.i += 1
        node = Node('array', None, st, None)
        node.children = []
        while True:
            self.ws()
            if s[self.i] == ']':
                self.i += 1
                node.end = self.i
                break
            node.children.append(self.value())
            self.ws()
            if self.i < self.n and s[self.i] == ',':
                self.i += 1
        return node


def get(node, key):
    if node is None or node.kind != 'object':
        return None
    for c in node.children:
        if c.key == key:
            return c
    return None


def get_all(node, key):
    if node is None or node.kind != 'object':
        return []
    return [c for c in node.children if c.key == key]


def parse_text(text):
    return Parser(text).parse()


def apply_edits(text, edits):
    """edits: [(start, end, replacement_str)]，互不重叠。"""
    for st, en, rep in sorted(edits, key=lambda e: e[0], reverse=True):
        text = text[:st] + rep + text[en:]
    return text


# ----------------------------------------------------------------------------
# 文件读写（保留 BOM 与原始换行）
# ----------------------------------------------------------------------------
def read_text(path):
    raw = open(path, 'rb').read()
    bom = raw.startswith(b'\xef\xbb\xbf')
    text = raw[3:].decode('utf-8') if bom else raw.decode('utf-8')
    return text, bom


def write_text(path, text, bom=False):
    data = text.encode('utf-8')
    if bom:
        data = b'\xef\xbb\xbf' + data
    # 先写临时文件再替换，避免写坏原文件
    tmp = path + '.tmp_ixion'
    with open(tmp, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def crc32_file(path):
    with open(path, 'rb') as f:
        return zlib.crc32(f.read()) & 0xffffffff


# ----------------------------------------------------------------------------
# 存档槽位
# ----------------------------------------------------------------------------
def _decode_unescape(raw):
    try:
        return json.loads('"' + raw + '"')
    except Exception:
        return raw


def read_savestate_meta(slot_dir):
    meta = {'name': '', 'chapter': None, 'cycles': None, 'index': None, 'version': '', 'text': None, 'root': None, 'bom': False}
    p = os.path.join(slot_dir, 'SaveState.sav')
    if not os.path.exists(p):
        return meta
    try:
        text, bom = read_text(p)
        meta['text'], meta['bom'] = text, bom
        m = re.search(r'"saveStateName":\s*"((?:[^"\\]|\\.)*)"', text)
        if m:
            meta['name'] = _decode_unescape(m.group(1))
        m = re.search(r'"chapter":\s*(\d+)', text)
        if m:
            meta['chapter'] = int(m.group(1))
        m = re.search(r'"cycles":\s*(\d+)', text)
        if m:
            meta['cycles'] = int(m.group(1))
        m = re.search(r'"index":\s*(-?\d+)', text)
        if m:
            meta['index'] = int(m.group(1))
        m = re.search(r'"version":\s*"([^"]*)"', text)
        if m:
            meta['version'] = m.group(1)
    except Exception:
        pass
    return meta


class SlotInfo:
    def __init__(self, key, path, mtime, meta, editable=True):
        self.key = key
        self.path = path
        self.mtime = mtime
        self.meta = meta
        self.editable = editable

    @property
    def title(self):
        label = self.meta.get('name') or ('存档 ' + self.key)
        if self.meta.get('chapter') is not None:
            label += ' · 第%d章' % (self.meta['chapter'] + 1)
        if self.meta.get('cycles') is not None:
            label += ' · %d周期' % self.meta['cycles']
        return label

    @property
    def sort_time(self):
        return time.strftime('%Y-%m-%d %H:%M', time.localtime(self.mtime))


def list_slots(save_root=None):
    root = save_root or default_save_root()
    out = []
    if not os.path.isdir(root):
        return out
    for name in os.listdir(root):
        d = os.path.join(root, name)
        if not os.path.isdir(d):
            continue
        if not (os.path.exists(os.path.join(d, 'Buildings.sav')) and os.path.exists(os.path.join(d, 'Player.sav'))):
            continue
        meta = read_savestate_meta(d)
        mtime = os.path.getmtime(os.path.join(d, 'SaveState.sav')) if os.path.exists(os.path.join(d, 'SaveState.sav')) else os.path.getmtime(d)
        editable = _is_text_save(d)
        out.append(SlotInfo(name, d, mtime, meta, editable))
    out.sort(key=lambda s: s.mtime, reverse=True)
    return out


def _is_text_save(slot_dir):
    """手动存档是 Odin 文本(JSON)格式；自动存档(-498 等)是二进制格式，本工具不支持。"""
    try:
        with open(os.path.join(slot_dir, 'Buildings.sav'), 'rb') as f:
            b1 = f.read(1)
        with open(os.path.join(slot_dir, 'Player.sav'), 'rb') as f:
            b2 = f.read(1)
        return b1 in (b'{', b'\xef') and b2 in (b'{', b'\xef')
    except Exception:
        return False


# ----------------------------------------------------------------------------
# 槽位数据快照
# ----------------------------------------------------------------------------
class Snapshot:
    """读取一个存档槽位后的内存快照（包含解析树，用于定位要改的文本片段）。"""

    def __init__(self, slot_dir):
        self.slot_dir = slot_dir
        if not _is_text_save(slot_dir):
            raise ValueError('BINARY_SAVE')
        # ---- Buildings.sav ----
        self.b_text, self.b_bom = read_text(os.path.join(slot_dir, 'Buildings.sav'))
        self.b_root = parse_text(self.b_text)
        self.refs = self._parse_refs(os.path.join(slot_dir, 'Buildings.sav.ref'))
        self.stockpiles = []
        self._collect_stockpiles()
        self.totals = [0] * len(RESOURCES)
        for sp in self.stockpiles:
            for n in range(len(RESOURCES)):
                self.totals[n] += sp['vals'][n]
        # ---- Player.sav ----
        self.p_text, self.p_bom = read_text(os.path.join(slot_dir, 'Player.sav'))
        self.p_root = parse_text(self.p_text)
        self.player_state = get(self.p_root, 'state')
        self._read_player()
        # ---- SaveState.sav ----
        self.s_text, self.s_bom = read_text(os.path.join(slot_dir, 'SaveState.sav'))
        self.s_root = parse_text(self.s_text)

    # ---------------- refs ----------------
    @staticmethod
    def _parse_refs(ref_path):
        if not os.path.exists(ref_path):
            return []
        text, _bom = read_text(ref_path)
        root = parse_text(text)
        lst = get(root, 'refObjects')
        rc = get(lst, '$rcontent') if lst is not None else None
        refs = []
        if rc is not None and rc.children:
            for r in rc.children:
                nm = get(r, 'name')
                tp = get(r, 'type')
                refs.append((nm.val if nm is not None else '', tp.val if tp is not None else ''))
        return refs

    # ---------------- stockpiles ----------------
    def _collect_stockpiles(self):
        states = get(self.b_root, 'states')
        rc = get(states, '$rcontent') if states is not None else None
        if rc is None or not rc.children:
            return
        for st in rc.children:
            if st.kind != 'object':
                continue
            data_ref = get(st, 'data')
            if data_ref is None or data_ref.kind != 'ref':
                continue
            idx = data_ref.val
            if not (0 <= idx < len(self.refs)):
                continue
            kind_name = self.refs[idx][0]
            if kind_name not in STOCKPILE_KINDS:
                continue
            if get(st, 'previewMod') is not None and get(st, 'previewMod').val is True:
                continue
            av = get(st, 'availableStock')
            if av is None or av.kind != 'object':
                continue
            values = get(av, 'values')
            pc = get(values, '$pcontent') if values is not None else None
            if pc is None or pc.kind != 'array' or not pc.children:
                continue
            if len(pc.children) < len(RESOURCES):
                continue
            # allowedResource
            allowed = None
            spb = get(st, 'stockpile')
            if spb is not None:
                ar = get(spb, 'allowedResource')
                if ar is not None and ar.kind == 'ref':
                    if 0 <= ar.val < len(self.refs):
                        allowed = EN2IDX.get(self.refs[ar.val][0])
                    else:
                        allowed = -2  # 无法识别，视为不可用
            self.stockpiles.append({
                'guid': get(st, 'guid').val if get(st, 'guid') else '',
                'kind': kind_name,
                'allowed': allowed,
                'pc': pc,                      # $pcontent 数组节点
                'vals': [int(pc.children[i].val) for i in range(len(RESOURCES))],
            })

    # ---------------- player ----------------
    def _read_player(self):
        self.cheat_nodes = {}
        self.setting_nodes = {}
        self.science_node = None
        ps = self.player_state
        if ps is None:
            return
        cheat = get(ps, 'cheat')
        if cheat is not None and cheat.kind == 'object':
            for c in cheat.children:
                if c.kind == 'bool':
                    self.cheat_nodes[c.key] = c
        settings = get(ps, 'settings')
        if settings is not None and settings.kind == 'object':
            for c in settings.children:
                if c.kind == 'object':
                    v = get(c, 'value')
                    if v is not None and v.kind == 'bool':
                        self.setting_nodes[c.key] = v
        self.science_node = get(ps, 'science')

    # ---------------- 便捷属性 ----------------
    def flag_values(self):
        return {
            'cheat': {k: bool(n.val) for k, n in self.cheat_nodes.items()},
            'settings': {k: bool(n.val) for k, n in self.setting_nodes.items() if k in dict(SETTING_FLAGS)},
            'science': int(self.science_node.val) if self.science_node is not None and self.science_node.kind == 'int' else None,
        }


# ----------------------------------------------------------------------------
# 资源分配计划
# ----------------------------------------------------------------------------
def plan_resource_edits(snap, targets):
    """
    targets: {resource_index: desired_total}
    规则：把目标总量平均分配到允许存放该资源的仓库；不允许存放的仓库该槽位清零。
    返回 (edits, summary, warnings)
    """
    edits = []
    summary = []   # (idx, old_total, new_total)
    warnings = []
    for idx, target in targets.items():
        if idx < 0 or idx >= len(RESOURCES):
            continue
        target = max(0, min(int(target), 999999))
        eligible = []
        others = []
        for sp in snap.stockpiles:
            if sp['allowed'] is None or sp['allowed'] == idx:
                eligible.append(sp)
            else:
                others.append(sp)
        if not eligible:
            warnings.append('%s：没有允许存放该资源的仓库，已跳过' % RESOURCES_BY_IDX[idx][0])
            continue
        # 按仓库大小加权分配：大仓库多放，小仓库少放（近似游戏内 120 / 300 / 480 的容量比例）
        weights = [PILE_WEIGHTS.get(sp['kind'], 1.0) for sp in eligible]
        wsum = sum(weights)
        alloc = [int(target * w / wsum) for w in weights]
        leftover = target - sum(alloc)
        order = sorted(range(len(eligible)), key=lambda j: (-weights[j], j))
        for k in range(leftover):
            alloc[order[k % len(order)]] += 1
        new_total = 0
        for j, sp in enumerate(eligible):
            val = alloc[j]
            new_total += val
            if sp['vals'][idx] != val:
                node = sp['pc'].children[idx]
                edits.append((node.start, node.end, str(val)))
        for sp in others:
            if sp['vals'][idx] != 0:
                node = sp['pc'].children[idx]
                edits.append((node.start, node.end, '0'))
        if new_total != snap.totals[idx]:
            summary.append((idx, snap.totals[idx], new_total))
    return edits, summary, warnings


RESOURCES_BY_IDX = {idx: (idx, zh, en) for idx, zh, en in RESOURCES}

# 仓库容量权重（近似比例，仅用于把目标总量按仓库大小分摊）
PILE_WEIGHTS = {'StockpileSmall': 1.0, 'StockpileMedium': 2.0, 'StockpileLarge': 3.5}


# ----------------------------------------------------------------------------
# 备份 / 恢复
# ----------------------------------------------------------------------------
def backup_slot(slot_dir, backup_root, reason='edit'):
    root = backup_root or default_backup_root()
    os.makedirs(root, exist_ok=True)
    key = os.path.basename(os.path.normpath(slot_dir))
    stamp = time.strftime('%Y%m%d_%H%M%S')
    dest = os.path.join(root, '%s_%s_%s' % (key, stamp, reason))
    k = 1
    while os.path.exists(dest):
        k += 1
        dest = os.path.join(root, '%s_%s_%s_%d' % (key, stamp, reason, k))
    shutil.copytree(slot_dir, dest)
    return dest


def list_backups(backup_root, slot_key):
    root = backup_root or default_backup_root()
    if not os.path.isdir(root):
        return []
    out = []
    for name in os.listdir(root):
        d = os.path.join(root, name)
        if os.path.isdir(d) and name.startswith(slot_key + '_'):
            rest = name[len(slot_key) + 1:]
            if rest[:8].isdigit():
                out.append(d)
    out.sort(reverse=True)
    return out


def restore_backup(backup_dir, slot_dir):
    """用备份目录中的文件覆盖当前槽位文件。返回覆盖的文件数。"""
    n = 0
    for name in os.listdir(backup_dir):
        src = os.path.join(backup_dir, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(slot_dir, name))
            n += 1
    return n


# ----------------------------------------------------------------------------
# 校验和回写
# ----------------------------------------------------------------------------
def _update_crc_in_savestate(snap, crc_key, new_crc_hex):
    """在 SaveState.sav 文本里，把 crc_key 对应的 8 位 hex 字符串值替换为新值，返回新文本。"""
    node = get(snap.s_root, crc_key)
    if node is None or node.kind != 'str':
        raise RuntimeError('SaveState.sav 中找不到字段 ' + crc_key)
    new_hex = '%08x' % (new_crc_hex & 0xffffffff)
    if node.val == new_hex:
        return snap.s_text
    return snap.s_text[:node.start + 1] + new_hex + snap.s_text[node.end - 1:]


# ----------------------------------------------------------------------------
# 应用修改
# ----------------------------------------------------------------------------
def apply_resource_targets(snap, targets, backup_root=None):
    """
    将 targets ({资源下标: 目标总量}) 写入 Buildings.sav，并更新 SaveState.sav 校验。
    返回 dict(backup=..., summary=[(idx, old, new)], warnings=[...])
    """
    edits, summary, warnings = plan_resource_edits(snap, targets)
    if not edits:
        return {'backup': None, 'summary': [], 'warnings': warnings or ['没有需要修改的数值']}
    backup = backup_slot(snap.slot_dir, backup_root, 'res')
    new_b_text = apply_edits(snap.b_text, edits)
    b_path = os.path.join(snap.slot_dir, 'Buildings.sav')
    write_text(b_path, new_b_text, snap.b_bom)
    new_crc = crc32_file(b_path)
    snap.s_text = _update_crc_in_savestate(snap, 'crc32Building', new_crc)
    write_text(os.path.join(snap.slot_dir, 'SaveState.sav'), snap.s_text, snap.s_bom)
    return {'backup': backup, 'summary': summary, 'warnings': warnings}


def apply_player_changes(snap, cheat=None, settings=None, science=None, backup_root=None):
    """
    cheat/settings: {flag_name: bool}；science: int 或 None
    返回 dict(backup=..., changed=[(label, old, new)])
    """
    edits = []
    changed = []
    if cheat:
        for k, v in cheat.items():
            node = snap.cheat_nodes.get(k)
            if node is None:
                continue
            want = bool(v)
            if bool(node.val) != want:
                edits.append((node.start, node.end, 'true' if want else 'false'))
                changed.append((k, bool(node.val), want))
    if settings:
        labels = dict(SETTING_FLAGS)
        for k, v in settings.items():
            node = snap.setting_nodes.get(k)
            if node is None:
                continue
            want = bool(v)
            if bool(node.val) != want:
                edits.append((node.start, node.end, 'true' if want else 'false'))
                changed.append((labels.get(k, k), bool(node.val), want))
    if science is not None and snap.science_node is not None and snap.science_node.kind == 'int':
        want = max(0, min(int(science), 99999999))
        if int(snap.science_node.val) != want:
            edits.append((snap.science_node.start, snap.science_node.end, str(want)))
            changed.append(('科研点数', int(snap.science_node.val), want))
    if not edits:
        return {'backup': None, 'changed': []}
    backup = backup_slot(snap.slot_dir, backup_root, 'player')
    new_p_text = apply_edits(snap.p_text, edits)
    p_path = os.path.join(snap.slot_dir, 'Player.sav')
    write_text(p_path, new_p_text, snap.p_bom)
    new_crc = crc32_file(p_path)
    snap.s_text = _update_crc_in_savestate(snap, 'crc32Player', new_crc)
    write_text(os.path.join(snap.slot_dir, 'SaveState.sav'), snap.s_text, snap.s_bom)
    return {'backup': backup, 'changed': changed}


# ----------------------------------------------------------------------------
# 小工具
# ----------------------------------------------------------------------------
def is_game_running():
    """检测 Ixion.exe 是否在运行（Windows）。"""
    try:
        import subprocess
        flags = 0x08000000 if os.name == 'nt' else 0  # CREATE_NO_WINDOW
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq Ixion.exe', '/FO', 'CSV', '/NH'],
                           capture_output=True, timeout=4, creationflags=flags)
        out = r.stdout.decode('mbcs', errors='ignore').lower()
        return 'ixion.exe' in out
    except Exception:
        return False
