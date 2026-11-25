# 底材标注生成工具

用于给 `item-names.json` 里的底材名称追加：

- 最大孔数
- 武器基础攻速（WSM）

数据从本机 D2R 客户端的 `weapons.txt`、`armor.txt`、`itemtypes.txt` 读取。
Steam 版 D2R 使用静态容器格式（`data/.build.config` + `NN-NNNNNNNN.data`），
脚本直接读 TVFS，只解码这 3 个表，不需要全量解包游戏。

## 用法

在仓库根目录运行：

```bash
# 先看会改哪些内容，不写入
python3 tools/update_item_annotations.py --dry-run

# 正式写入 item-names.json
python3 tools/update_item_annotations.py
```

脚本会自动查找 D2R 安装目录。如果找不到：

```bash
python3 tools/update_item_annotations.py --game-dir "/path/to/Diablo II Resurrected"
```

也可以先用独立脚本提取 3 个表，再用 `--no-extract`：

```bash
python3 tools/d2r_casc.py -o tools/base-data
python3 tools/update_item_annotations.py --no-extract
```

如果 3 个表在别的目录：

```bash
python3 tools/update_item_annotations.py --base-data-dir /path/to/excel
```

`tools/base-data/` 是生成目录，已加入 `.gitignore`，不要提交游戏原始文件。

## 标注格式

```text
名称|普[底3-6孔·速0]      有“有用孔数”备注；B 为最大孔数
名称|精[最6孔·速-10]      没有“有用孔数”备注；只标最大孔数（3孔及以上）
名称|普[底3-4孔:467/E700] 防具保留最大防御值
名称|普[速0]              武器最大孔数小于3，只标攻速
```

规则：

- 原有 `[底...]` 连续孔数会改成 `底A-B孔`，上界补到最大孔数。
- 最大孔数小于 3 的底材不标孔数，避免满屏 `[最2孔]`。
- 所有武器都标 `[速N]`，包括 `0`。
- `N` 是 WSM：负数更快，`0` 为普通，正数更慢。
- 繁中孔数沿用圈号：`[底③-⑥孔·速0]`、`[最⑥孔·速-10]`。
- 只修改 `zhCN` 和 `zhTW`，其他语言和物品名保持原样。

## 最大孔数的算法

```text
min( gemsockets, invwidth * invheight, itemtypes.MaxSockets3, 6 )
```

`MaxSockets3` 是物品等级 41+ 的上限。低等级掉落的最大孔数可能更少。
暗金/套装/亮金/魔法物品的实际打孔上限和底材最大孔数不同，此标注是
白/灰底材打孔参考。

## 每次游戏更新后

```bash
python3 tools/update_item_annotations.py --dry-run
python3 tools/update_item_annotations.py
git diff -- Will.mpq/Data/Local/Lng/Strings/item-names.json
```

如果暴雪新增了底材，脚本会报告“没有 item-names 条目”的代码；需要先在
`item-names.json` 中补上该底材的 `|普/扩/精` 名称。
