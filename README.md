# IXION 修改器（存档版 + 内存实时版）

给太空生存管理游戏 **《IXION》**（游戏版本 1.0.6.5）做的两件小工具：

| 工具 | 形态 | 用法 |
|---|---|---|
| **存档修改器** | 离线改 `.sav` 存档文件 | 关掉游戏改档 → 重新读档生效；支持自动备份 + CRC 校验修复 |
| **内存修改器**（风灵月影风格） | 附加运行中的 `Ixion.exe` 实时读写内存 | 开着游戏用；资源总量实时显示、一键锁定（资源不减/无限） |

> 作者建议：**玩不下去了的时候改一下差不多，不要改太多，改满了也没意思。**

两者均用 Python + tkinter 编写，仅依赖标准库，打成 Windows 单文件 exe。

## 下载

- **GitHub Releases** 页面附件（由 GitHub Actions 在每次推送到 `main` 时自动构建并更新）：
  - `IXION-Trainer.exe` —— 存档修改器
  - `IXION-Memory-Trainer.exe` —— 内存实时修改器
- 也可以从 Actions 的构建产物（artifact）或本仓库根目录的 `IXION修改器.exe` / `IXION内存修改器.exe` 下载。
- 纯源码运行：`python ixion_trainer.py` / `python ixion_mem_trainer.py`（需要 Python 3.12+，含 tkinter）。
- 如果 Windows Defender 对单文件 exe 误报（PyInstaller 打包的通病），用 `备用启动-源码运行.bat` / `备用启动-内存版源码运行.bat`，或把 exe 加信任。

---

## 内存修改器（实时版）

> 仅支持 **IXION 1.0.6.5**。原理是按 IL2CPP 转储的偏移追踪游戏里的 `BuildingState`，游戏更新后偏移可能失效。

**使用方法**

1. 启动游戏，**读档进入存档**（在大地图里能看到资源栏）。
2. 打开 `IXION内存修改器.exe`：检测到 `Ixion.exe` 会自动连接并扫描（约 5~15 秒），识别出所有仓库建筑（实测 62 个：小 25 · 中 20 · 大 17）。
3. 界面上 12 种资源的「实时总量」每 0.2 秒刷新一次；把「目标总量」改成想要的数（快捷按钮：`全部 99999` / `全部 999999` / `×10 当前` / `还原当前值`）。
4. 点 **「开始锁定（F1）」**（或按 F1）：工具每 0.2 秒把资源总量重写回目标值 → 资源不减 / 无限。
   点 **「停止锁定（F2）」** 结束；「写入一次」= 只改一次不持续锁定。
5. **「重新扫描（F3）」**：读档/换档后游戏内存重建，需要重新连接时按 F3。

**特性 / 说明**

- 12 种可储存资源：合金、电子元件、食物、聚合物、废料、水、休眠舱、碳、氢、冰、铁、硅。
- 总量 = 所有仓库 `availableStock` 之和；写入时按仓库大小权重（小 1 : 中 2.5 : 大 4）分摊到允许存放该资源的仓库。
- 热键用 `GetAsyncKeyState` 轮询，游戏窗口在前台时也有效（F1 / F2 / F3）。
- 修改只发生在内存里，不主动写存档；如果游戏自动存档/手动存档，当时的（被改过的）状态会被存进对应槽位。
- 建议用管理员身份运行（本机普通权限即可，但部分环境需要）。

**已验证（2026-12-26 实机标定）**

- 在运行中的 IXION（读档进入存档）上：自动扫描识别 62 个仓库建筑（小/中/大数量与存档一致）、正确读出 12 种资源总量。
- 改写后经游戏进程内 `availableStock` 校验 & 游戏 HUD 刷新确认生效；锁定 4 秒内 12 项资源总量稳定保持在目标值，解锁后游戏自身消耗/生产恢复正常。
- **未覆盖**：长时间游玩、频繁读档重建后的重复连接、不同进度存档的稳定性；如遇连接失败/数值异常，按 F3 重新扫描或重开修改器。

---

## 存档修改器（离线版）

**使用方法**

1. **先退出游戏**（至少回到主菜单并存档退出——游戏运行中改存档不会立刻生效，退出时还可能覆盖修改）。
2. 双击 `IXION修改器.exe`，顶部选存档槽位（默认最新手动存档）。
3. 在「资源修改」页填目标总量 → 点「写入存档」→ 重新进游戏读档。

**功能**

- 资源修改：12 种资源总量，按仓库大小（小:中:大 = 1:2:3.5）加权分摊到允许存放的仓库。
- 作弊开关（实验性）：`PlayerState.cheat`（解锁全部科技等 6 项）、`PlayerSettings` 沙盒开关（建筑瞬间建成、禁用市民死亡等 11 项）、科研点数。
- 自动备份：写入前把整个槽位复制到 exe 同级的 `backups/`，界面上「恢复最近备份」一键还原。
- 校验和修复：改完自动重算 `SaveState.sav` 中的 `crc32*`。
- 仅支持手动存档（Odin 文本格式）；自动存档（`-498` 这类二进制文件）不支持编辑。
- 环境变量 `IXION_SAVE_ROOT` / `IXION_BACKUP_ROOT` 可覆盖存档目录与备份目录。

**已验证**：29 个手动存档副本全部可读；写入后总量、CRC32、逐字节差异均核对通过；已实机读档验证修改生效。作弊开关是否全部生效仍未逐项确认。

---

## 原理

**内存版**（偏移来自 Il2CppDumper 导出的 `dump.cs`，实机验证于 1.0.6.5）：

```
BuildingState
  +0x48  priorityGiveResources = -10000000   ← 扫描锚点（固定魔数）
  +0x20  data -> BuildingData
           +0x80 buildingName -> string（"Building/Stockpile_Large_Name" 等，用于识别仓库及大小）
  +0xA8  availableStock -> ResourceContainer
           +0x10 values -> int[21]（数据在数组对象 +0x20，下标 = ResourceData.TYPE）
  +0xE0  stockpile -> BuildingActionStateBehaviourStockpile
           +0x10 allowedResource -> ResourceData（或 null=不限）
                    +0x58 type（资源枚举）
```

扫描流程：读取所有 `MEM_PRIVATE` 可读写内存区，找 `-10000000` 锚点 → 校验 `BuildingState` 结构（类指针聚类、字段合法性、名称含 `Stockpile`）→ 沿指针链取得每个仓库的 `int[21]` 地址，之后所有读写都走指针链，不再全量扫描。

**存档版**：手动存档是 Odin 序列化文本（伪 JSON：`$id/$type/$eref/$iref/$rlength/$rcontent/$plength/$pcontent`），`ixion_core.py` 用自带宽松解析器定位字段偏移，按字符偏移原位替换数字；`SaveState.sav` 的 `crc32*` 用 zlib CRC32 重算回写。资源枚举顺序（0 Alloy, 1 Electronics, 2 Food, 3 Polymer, 4 Waste, 5 Water, 6 CryonicPod, 7 Carbon, 8 Hydrogen, 9 Ice, 10 Iron, 11 Silicon）由 IL2CPP 转储确认，并与存档内数据交叉验证。

## Roadmap

- [x] **v1.0 存档修改**：资源总量、作弊开关、自动备份、CRC 校验修复（已实机读档验证）。
- [x] **v2.0 内存实时修改**：附加进程，实时读取/改写/锁定 12 种资源总量（实机标定并验证）。
- [ ] **v2.1 更多内存项**：科研点数、科技解锁、建造/研究加速等（待逐项标定）。
- [ ] **v1.1 兼容性**：更多存档/版本边界反馈。

## 从源码运行 / 自行打包

```bash
# 需要 Python 3.12+（含 tkinter），仅用标准库
python ixion_trainer.py        # 存档修改器
python ixion_mem_trainer.py    # 内存修改器

# 重新打包单文件 exe
pip install pyinstaller pillow
python tools/make_icon.py icon.ico
pyinstaller --noconfirm --clean --onefile --windowed --name "IXION-Trainer" --icon icon.ico --add-data "icon.ico;." ixion_trainer.py
pyinstaller --noconfirm --clean --onefile --windowed --name "IXION-Memory-Trainer" --icon icon.ico --add-data "icon.ico;." ixion_mem_trainer.py
```

目录结构：

```
ixion_core.py             存档修改核心：解析、资源分配、备份、CRC 回写
ixion_trainer.py          存档修改器 tkinter 界面
ixion_mem_core.py         内存修改核心：进程内存扫描、BuildingState/仓库指针链、资源读写与锁定
ixion_mem_trainer.py      内存修改器 tkinter 界面（热键 F1/F2/F3）
tools/make_icon.py        生成 icon.ico（仓库不放二进制图标，CI 构建时现生成）
.github/workflows/release.yml   推送 main 时自动构建两个 exe 并更新 Release 附件
使用说明.md               存档修改器说明
备用启动-源码运行.bat      exe 被误报时的源码启动脚本
备用启动-内存版源码运行.bat  内存版 exe 被误报时的源码启动脚本
```

## 免责声明

仅供单人游戏离线使用，请自行备份存档。修改器按“现状”提供，不对因使用造成的存档损坏、游戏异常等负责；遇到问题请先用备份恢复。

## License

[MIT](LICENSE)
