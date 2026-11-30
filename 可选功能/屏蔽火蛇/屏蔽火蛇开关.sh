#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MOD_DIR="$SCRIPT_DIR/../../Will.mpq"
SRC_ROOT="$SCRIPT_DIR/文件/Data"
DST_ROOT="$MOD_DIR/Data"

FILES=(
  "HD/vfx/particles/character/enemy/hydra1/vfx_hydra1_ambientfire.particles"
  "HD/vfx/particles/character/enemy/hydra1/vfx_hydra1_decal.particles"
  "HD/vfx/particles/character/enemy/hydra1/vfx_hydra1_muzzleflash.particles"
  "HD/character/enemy/hydra1/textures/hydra_alb.texture"
)

if [[ ! -d "$MOD_DIR" ]]; then
  echo "错误：找不到 Will.mpq：$MOD_DIR" >&2
  exit 1
fi

for rel in "${FILES[@]}"; do
  if [[ ! -f "$SRC_ROOT/$rel" ]]; then
    echo "错误：缺少源文件：$SRC_ROOT/$rel" >&2
    exit 1
  fi
done

enabled=0
for rel in "${FILES[@]}"; do
  if [[ -f "$DST_ROOT/$rel" ]]; then
    enabled=1
    break
  fi
done

if [[ "$enabled" -eq 1 ]]; then
  for rel in "${FILES[@]}"; do
    rm -f "$DST_ROOT/$rel"
  done
  rmdir "$DST_ROOT/HD/vfx/particles/character/enemy/hydra1" 2>/dev/null || true
  rmdir "$DST_ROOT/HD/character/enemy/hydra1/textures" 2>/dev/null || true
  echo "已关闭屏蔽火蛇：Hydra 火焰特效和本体贴图已恢复。"
else
  for rel in "${FILES[@]}"; do
    mkdir -p "$DST_ROOT/$(dirname "$rel")"
    cp -f "$SRC_ROOT/$rel" "$DST_ROOT/$rel"
  done
  echo "已开启屏蔽火蛇：Hydra 火焰特效和本体贴图已隐藏。"
fi

echo "请完全退出游戏并重新启动后生效。"
