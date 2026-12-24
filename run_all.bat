@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ====================================================================
echo   CHAY TOAN BO PIPELINE BIG DATA (BUOC 1 -^> BUOC 5)
echo   MongoDB -^> HDFS -^> Hadoop MapReduce (Java 11) -^> MongoDB -^> Charts
echo ====================================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay .venv\Scripts\python.exe!
    pause
    exit /b 1
)

set "HADOOP_CMD=hadoop.cmd"
if defined HADOOP_HOME (
    if exist "%HADOOP_HOME%\bin\hadoop.cmd" (
        set "HADOOP_CMD=%HADOOP_HOME%\bin\hadoop.cmd"
    )
)

echo [1/5] Import du lieu tho vao MongoDB (scripts\1_import_to_mongo.py)...
".venv\Scripts\python.exe" scripts\1_import_to_mongo.py
if errorlevel 1 goto :error

echo.
echo [2/5] Chuan hoa Min-Max va day len HDFS (scripts\2_mongo_to_hdfs.py)...
".venv\Scripts\python.exe" scripts\2_mongo_to_hdfs.py
if errorlevel 1 goto :error

echo.
echo [3/5] Chay Hadoop MapReduce K-Means Java 11 (K=4, maxIter=20, eps=0.0001)...
call "%HADOOP_CMD%" jar mapreduce\kmeans.jar kmeans.KMeansDriver -D mapreduce.framework.name=local /phone-input/phones_normalized.txt /phone-kmeans 4 20 0.0001
if errorlevel 1 goto :error

echo.
echo [4/5] Doc ket qua tu HDFS va cap nhat MongoDB (scripts\3_hdfs_to_mongo.py)...
".venv\Scripts\python.exe" scripts\3_hdfs_to_mongo.py
if errorlevel 1 goto :error

echo.
echo [5/5] Xuat 5 bieu do PNG 300 DPI (scripts\4_export_charts.py)...
".venv\Scripts\python.exe" scripts\4_export_charts.py
if errorlevel 1 goto :error

echo.
echo ====================================================================
echo   [HOAN TAT] Da chay thanh cong toan bo pipeline!
echo   Chay start_web.bat de mo dashboard Streamlit.
echo ====================================================================
pause
exit /b 0

:error
echo.
echo [LOI] Pipeline dung lai vi co buoc that bai. Vui long kiem tra log o tren.
pause
exit /b 1
