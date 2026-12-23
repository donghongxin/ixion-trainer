# IXION 存档修改器

一个给太空生存管理游戏 **《IXION》**（存档版本 1.0.6.x）用的本地存档修改器：改 12 种资源总量、开作弊开关，写入前自动备份并重算校验和。Windows 单文件 exe，无需安装。

> 仅支持单人游戏的手动存档（Odin 文本格式）。自动存档（`-498` 这类二进制文件）不支持编辑。

## 下载

- **可执行文件**：见本仓库的 [Releases](../../releases) 页面，附件 `IXION-Trainer.exe` 由 GitHub Actions 在每次推送到 `main` 时自动构建并更新（本地用 PyInstaller 打出来的同名程序叫 `IXION修改器.exe`，内容一致）。也可以从 Actions 的构建产物（artifact）下载。
- **纯源码运行**：`python ixion_trainer.py`（需要 Python 3.12+，含 tkinter，只用标准库）。
- 如果 Windows Defender 对单文件 exe 误报（PyInstaller 打包的通病），用 `备用启动-源码运行.bat`，或把 exe 加信任。

## 功能

- **资源修改**：合金、电子元件、食物、聚合物、废料、水、休眠舱、碳、氢、冰、铁、硅共 12 种可储存资源。改「目标总量」后按仓库大小（小:中:大 = 1:2:3.5）加权分摊到所有允许存放该资源的仓库，其余仓库对应槽位清零。快捷按钮：`全部 ×2` / `9999` / `99999` / `还原当前值`。
- **作弊开关（实验性）**：`PlayerState.cheat`（解锁全部科技等 6 项）、`PlayerSettings` 沙盒开关（建筑瞬间建成、禁用市民死亡等 11 项）、科研点数。
- **自动备份**：每次写入前把整个槽位复制到 exe 同级的 `backups/`，界面上「恢复最近备份」一键还原。
- **校验和修复**：改完存档后自动重算 `SaveState.sav` 中的 `crc32*` 校验值，避免读档时报存档损坏。
- **安全写入**：只在原文本中按字符偏移替换数字，存档其余内容逐字节不变；先写临时文件再原子替换。

## 使用方法

1. **先退出游戏**（至少回到主菜单并存档退出——游戏运行中改存档不会立刻生效，退出时还可能覆盖修改）。
2. 双击 `IXION修改器.exe`。
3. 顶部选择存档槽位（默认自动选中最新手动存档，例如「保存 29」）。
4. 在「资源修改」页填目标总量 → 点「写入存档」→ 确认。
5. 重新进游戏读取该存档。

备份目录默认在 exe 同级的 `backups/`；也可以用环境变量 `IXION_SAVE_ROOT` / `IXION_BACKUP_ROOT` 覆盖存档根目录与备份目录。界面里顶部胶囊会提示游戏是否正在运行，写入前也会再次确认。

## 原理

- 存档位于 `%USERPROFILE%\AppData\LocalLow\BulwarkStudios\Ixion\Saves\<槽位>\`，手动存档是 Odin 序列化文本（伪 JSON：`$id` / `$type` / `$eref` / `$iref` / `$rlength` / `$rcontent` / `$plength` / `$pcontent`，`$type` 后还可能有位置参数），不是合法 JSON。`ixion_core.py` 内置宽松解析器，只用来定位字段偏移。
- 库存数据在 `Buildings.sav`：`states` 列表里 `StockpileSmall / Medium / Large` 建筑的 `availableStock.values.$pcontent`，是 `int[21]`，下标即游戏 `ResourceData.TYPE` 枚举（由 IL2CPP 转储确认）：`0 Alloy, 1 Electronics, 2 Food, 3 Polymer, 4 Waste, 5 Water, 6 CryonicPod, 7 Carbon, 8 Hydrogen, 9 Ice, 10 Iron, 11 Silicon`，其余为科学点/工人等非库存项。
- 仓库建筑通过 `stockpile.allowedResource` 限定可存资源（为空表示不限）。游戏内资源总量 = 所有仓库 `availableStock` 之和。
- `SaveState.sav` 记录了每个存档文件的 CRC32（zlib，小写 hex）。修改文件后必须同步更新对应 `crc32<Name>`，否则读档会判定损坏。
- 写入流程：备份整个槽位 → 原位替换数字 → 原子写回 → 重算 CRC → 更新 `SaveState.sav`。

## 已验证 / 未验证

已验证（在 29 个手动存档的**副本**上）：

- 全部可读取，总量口径与游戏内 HUD 一致（例如存档 29：合金 2344、电子元件 57、食物 841……；休眠舱总数 4543 与 `cryopodsFoundInSpace` 吻合，交叉验证了下标顺序）。
- 写入后：重新解析的总量等于目标值；`crc32Building` / `crc32Player` 与文件实际 CRC32 一致；除被替换的数字外全文逐字节不变；备份、恢复流程正常。
- 打包后的 exe 实际启动并截图确认界面正常。
- **实机读取验证**：用修改器写入后的存档进入游戏读取正常，资源修改已生效（存档修改这条路线可用）。

**尚未逐项确认**：

- 仓库本身有容量上限（小/中/大 约 120/300/480，随资源密度略有差异），目标值调得过高（如 99999）时游戏一般只是不再往里运货，不保证所有情况都温和；建议先试 9999 以内。（建议就是玩不下去了的时候改一下差不多，不要太多也没有意思）
- 作弊开关是 `Player.sav` 中真实存在的字段，但普通存档下游戏是否全部认账尚未逐项实机验证，部分模式可能强制覆盖。

如果读档后资源被夹回或出现异常，点「恢复最近备份」即可；也欢迎把现象反馈到 Issues。

## Roadmap

- [x] **v1.0 存档修改**：资源总量、作弊开关、自动备份、CRC 校验修复；修改后的存档已在游戏内读档验证。
- [ ] **v1.1 灰度发布**：小范围收集不同存档/进度/版本的兼容性反馈，补齐边界情况（异常存档、容量上限表现、更多可改字段）。
- [ ] **v2.0 内存实时修改**：附加 `Ixion.exe` 进程直接读写内存，游戏运行中即时改资源/冻结数值（待定：数值扫描式或定偏移式，后者需要实机标定地址）。

## 从源码运行 / 自行打包

```bash
# 需要 Python 3.12+（含 tkinter），仅用标准库
python ixion_trainer.py

# 重新打包单文件 exe
pip install pyinstaller pillow
python tools/make_icon.py icon.ico
pyinstaller --noconfirm --clean --onefile --windowed --name "IXION-Trainer" --icon icon.ico --add-data "icon.ico;." ixion_trainer.py
```

目录结构：

```
ixion_core.py            解析、资源分配计划、备份、CRC 回写（无 GUI 依赖）
ixion_trainer.py         tkinter 界面
tools/make_icon.py       生成 icon.ico（仓库不放二进制文件，CI 构建时现生成）
.github/workflows/release.yml   推送 main / 打 tag 时自动构建 exe 并更新 Release
使用说明.md              详细说明（与 README 内容基本一致）
备用启动-源码运行.bat     exe 被误报时的源码启动脚本
```

## 免责声明

仅供单人游戏离线使用，请自行备份存档。修改器按“现状”提供，不对因使用造成的存档损坏或游戏异常负责；遇到问题请先用备份恢复。

## License

[MIT](LICENSE)
