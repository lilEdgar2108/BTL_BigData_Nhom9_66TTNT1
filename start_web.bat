@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ====================================================================
echo   KHOI CHAY DASHBOARD PHAN CUM DIEN THOAI (BTL NHOM 9)
echo ====================================================================

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay .venv\Scripts\python.exe!
    echo Hay cai dat moi truong Python theo huong dan trong README.md.
    pause
    exit /b 1
)

echo [OK] Dang mo Web Streamlit tai http://localhost:8501 ...
echo (Nhan Ctrl+C trong cua so nay de tat server.)
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
if errorlevel 1 (
    echo.
    echo [LOI] Khong the khoi chay Streamlit. Hay kiem tra MongoDB va thu vien Python.
    pause
    exit /b 1
)
