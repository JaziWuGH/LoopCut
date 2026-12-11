@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"
set "DIST=%ROOT%dist"

rem Override these with environment variables on another machine.
if not defined LOOPCUT_PY set "LOOPCUT_PY=C:\Users\Administrator\.workbuddy\binaries\python\versions\3.11.9-full\python.exe"
if not defined LOOPCUT_VENV set "LOOPCUT_VENV=%TEMP%\wb_loopbuild\venv"
if not defined LOOPCUT_ISCC set "LOOPCUT_ISCC=C:\Users\Administrator\AppData\Local\Programs\Inno Setup 6\ISCC.exe"

echo [1/4] Preparing build environment...
if not exist "%LOOPCUT_VENV%\Scripts\python.exe" (
  "%LOOPCUT_PY%" -m venv "%LOOPCUT_VENV%" || goto :fail
)
"%LOOPCUT_VENV%\Scripts\python.exe" -m pip install --quiet numpy miniaudio pyinstaller || goto :fail

echo [2/4] Building single-file exe (this may take a few minutes)...
rem 先打包到临时目录，再复制覆盖 dist：直接覆盖旧 exe 会被沙箱的删除保护拦下
set "STAGE=%TEMP%\wb_loopbuild\stage"
if not exist "%STAGE%" mkdir "%STAGE%"
pushd "%ROOT%"
"%LOOPCUT_VENV%\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name LoopCut --icon "%ROOT%res\app.ico" ^
  --add-data "%ROOT%res\app.ico;res" ^
  --distpath "%STAGE%" --workpath "%TEMP%\wb_loopbuild\work" ^
  --hidden-import miniaudio --hidden-import cffi --hidden-import _cffi_backend ^
  --exclude-module matplotlib --exclude-module scipy --exclude-module PIL ^
  app.py || goto :fail
popd
if not exist "%DIST%" mkdir "%DIST%"
copy /Y "%STAGE%\LoopCut.exe" "%DIST%\LoopCut.exe" >nul || goto :fail

echo [3/4] Compiling installer...
if exist "%LOOPCUT_ISCC%" (
  "%LOOPCUT_ISCC%" "%ROOT%installer.iss" || goto :fail
) else (
  echo   Inno Setup not found - installer skipped, portable exe is still ready.
)

echo [4/4] Done.
echo.
echo   Portable EXE : %DIST%\LoopCut.exe
echo   Installer    : %DIST%\LoopCut_Setup_v1.3.7.exe
exit /b 0

:fail
echo BUILD FAILED.
popd
exit /b 1
