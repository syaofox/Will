@echo off
chcp 65001 >nul
setlocal

set "SCRIPT_DIR=%~dp0"
set "MOD_DIR=%SCRIPT_DIR%..\..\Will.mpq"
set "SRC_ROOT=%SCRIPT_DIR%文件\Data"
set "DST_ROOT=%MOD_DIR%\Data"

if not exist "%MOD_DIR%" (
  echo 错误：找不到 Will.mpq：%MOD_DIR%
  pause
  exit /b 1
)

for %%R in (
  "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_ambientfire.particles"
  "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_decal.particles"
  "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_muzzleflash.particles"
  "HD\character\enemy\hydra1\textures\hydra_alb.texture"
) do (
  if not exist "%SRC_ROOT%\%%~R" (
    echo 错误：缺少源文件：%SRC_ROOT%\%%~R
    pause
    exit /b 1
  )
)

set "ENABLED="
for %%R in (
  "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_ambientfire.particles"
  "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_decal.particles"
  "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_muzzleflash.particles"
  "HD\character\enemy\hydra1\textures\hydra_alb.texture"
) do (
  if exist "%DST_ROOT%\%%~R" set "ENABLED=1"
)

if defined ENABLED (
  for %%R in (
    "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_ambientfire.particles"
    "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_decal.particles"
    "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_muzzleflash.particles"
    "HD\character\enemy\hydra1\textures\hydra_alb.texture"
  ) do (
    del /f /q "%DST_ROOT%\%%~R" >nul 2>nul
  )
  rmdir "%DST_ROOT%\HD\vfx\particles\character\enemy\hydra1" >nul 2>nul
  rmdir "%DST_ROOT%\HD\character\enemy\hydra1\textures" >nul 2>nul
  echo 已关闭屏蔽火蛇：Hydra 火焰特效和本体贴图已恢复。
) else (
  if not exist "%DST_ROOT%\HD\vfx\particles\character\enemy\hydra1" mkdir "%DST_ROOT%\HD\vfx\particles\character\enemy\hydra1"
  if not exist "%DST_ROOT%\HD\character\enemy\hydra1\textures" mkdir "%DST_ROOT%\HD\character\enemy\hydra1\textures"
  for %%R in (
    "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_ambientfire.particles"
    "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_decal.particles"
    "HD\vfx\particles\character\enemy\hydra1\vfx_hydra1_muzzleflash.particles"
    "HD\character\enemy\hydra1\textures\hydra_alb.texture"
  ) do (
    copy /y "%SRC_ROOT%\%%~R" "%DST_ROOT%\%%~R" >nul
  )
  echo 已开启屏蔽火蛇：Hydra 火焰特效和本体贴图已隐藏。
)

echo 请完全退出游戏并重新启动后生效。
pause
