@echo off
chcp 65001 >nul
setlocal

set "SCRIPT_DIR=%~dp0"
set "MOD_DIR=%SCRIPT_DIR%..\..\Will.mpq"
set "SRC_DIR=%SCRIPT_DIR%文件\Data\HD\vfx\particles\character\enemy\hydra1"
set "DST_DIR=%MOD_DIR%\Data\HD\vfx\particles\character\enemy\hydra1"

if not exist "%MOD_DIR%" (
  echo 错误：找不到 Will.mpq：%MOD_DIR%
  pause
  exit /b 1
)

for %%F in (vfx_hydra1_ambientfire.particles vfx_hydra1_decal.particles vfx_hydra1_muzzleflash.particles) do (
  if not exist "%SRC_DIR%\%%F" (
    echo 错误：缺少源文件：%SRC_DIR%\%%F
    pause
    exit /b 1
  )
)

set "ENABLED="
for %%F in (vfx_hydra1_ambientfire.particles vfx_hydra1_decal.particles vfx_hydra1_muzzleflash.particles) do (
  if exist "%DST_DIR%\%%F" set "ENABLED=1"
)

if defined ENABLED (
  for %%F in (vfx_hydra1_ambientfire.particles vfx_hydra1_decal.particles vfx_hydra1_muzzleflash.particles) do (
    del /f /q "%DST_DIR%\%%F" >nul 2>nul
  )
  rmdir "%DST_DIR%" >nul 2>nul
  echo 已关闭屏蔽火蛇：Hydra 火焰特效已恢复。
) else (
  if not exist "%DST_DIR%" mkdir "%DST_DIR%"
  for %%F in (vfx_hydra1_ambientfire.particles vfx_hydra1_decal.particles vfx_hydra1_muzzleflash.particles) do (
    copy /y "%SRC_DIR%\%%F" "%DST_DIR%\%%F" >nul
  )
  echo 已开启屏蔽火蛇：Hydra 火焰特效已隐藏。
)

echo 请完全退出游戏并重新启动后生效。
pause
