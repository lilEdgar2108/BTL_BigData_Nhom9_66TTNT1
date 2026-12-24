@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ====================================================================
echo   NAP DU LIEU SNAPSHOT VAO MONGODB (KHONG CAN HADOOP)
echo ====================================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay .venv\Scripts\python.exe!
    echo Hay tao .venv va cai thu vien theo huong dan trong BaoCaoBTL\HUONG_DAN_THANH_VIEN_NHOM.md.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" scripts\mongo_snapshot.py restore
if errorlevel 1 (
    echo.
    echo [LOI] Nap snapshot that bai. Vui long kiem tra dich vu MongoDB va thu lai.
    pause
    exit /b 1
)

echo.
pause
exit /b 0
