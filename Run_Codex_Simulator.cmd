@echo off
set "RUA_LOCAL_ROOT=D:\RUA_Local"
"D:\RUA_Local\.venv\Scripts\python.exe" "D:\RUA_Local\deployment\run_local.py" --sim-only %*
pause
