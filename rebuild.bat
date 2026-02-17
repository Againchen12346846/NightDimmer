@echo off
chcp 65001 >nul
echo ====================================
echo NightDimmer 打包脚本
echo ====================================
echo.

echo [1/4] 清理旧文件...
if exist "build" rd /s /q "build"
if exist "bin" rd /s /q "bin"
if exist "dist" rd /s /q "dist"
echo 清理完成
echo.

echo [2/4] 开始打包...
pyinstaller --distpath bin NightDimmer.spec
if errorlevel 1 (
    echo 打包失败！
    pause
    exit /b 1
)
echo 打包完成
echo.

echo [3/4] 复制配置文件到 bin 目录...
copy Configuration.xml bin\ >nul
echo 配置文件已复制
echo.

echo [4/4] 打包完成！
echo ====================================
echo 输出目录: bin\
echo 可执行文件: bin\NightDimmer.exe
echo ====================================
::pause
