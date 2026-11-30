#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MOD_DIR="$SCRIPT_DIR/../../Will.mpq"
SRC_DIR="$SCRIPT_DIR/文件/Data/HD/vfx/particles/character/enemy/hydra1"
DST_DIR="$MOD_DIR/Data/HD/vfx/particles/character/enemy/hydra1"
FILES=(
  "vfx_hydra1_ambientfire.particles"
  "vfx_hydra1_decal.particles"
  "vfx_hydra1_muzzleflash.particles"
)

if [[ ! -d "$MOD_DIR" ]]; then
  echo "错误：找不到 Will.mpq：$MOD_DIR" >&2
  exit 1
fi

for f in "${FILES[@]}"; do
  if [[ ! -f "$SRC_DIR/$f" ]]; then
    echo "错误：缺少源文件：$SRC_DIR/$f" >&2
    exit 1
  fi
done

enabled=0
for f in "${FILES[@]}"; do
  if [[ -f "$DST_DIR/$f" ]]; then
    enabled=1
    break
  fi
done

if [[ "$enabled" -eq 1 ]]; then
  for f in "${FILES[@]}"; do
    rm -f "$DST_DIR/$f"
  done
  rmdir "$DST_DIR" 2>/dev/null || true
  echo "已关闭屏蔽火蛇：Hydra 火焰特效已恢复。"
else
  mkdir -p "$DST_DIR"
  for f in "${FILES[@]}"; do
    cp -f "$SRC_DIR/$f" "$DST_DIR/$f"
  done
  echo "已开启屏蔽火蛇：Hydra 火焰特效已隐藏。"
fi

echo "请完全退出游戏并重新启动后生效。"
