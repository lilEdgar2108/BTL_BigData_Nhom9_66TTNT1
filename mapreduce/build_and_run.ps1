param(
    [string]$InputPath = "/phone-input/phones_normalized.txt",
    [string]$OutputBase = "/phone-kmeans",
    [int]$K = 4,
    [int]$MaxIterations = 20,
    [double]$Epsilon = 0.0001,
    [switch]$UseYarn
)

$ErrorActionPreference = "Stop"

$MapReduceDir = $PSScriptRoot
$SrcDir = Join-Path $MapReduceDir "src\kmeans"
$BuildDir = Join-Path $MapReduceDir "build"
$JarPath = Join-Path $MapReduceDir "kmeans.jar"

# Prioritize JDK 11 (JAVA_HOME or C:\Java\jdk-11)
$JdkBin = $null
if ($env:JAVA_HOME -and (Test-Path (Join-Path $env:JAVA_HOME "bin\javac.exe"))) {
    $JdkBin = Join-Path $env:JAVA_HOME "bin"
} elseif (Test-Path "C:\Java\jdk-11\bin\javac.exe") {
    $JdkBin = "C:\Java\jdk-11\bin"
} else {
    throw "Không tìm thấy javac.exe của JDK 11. Hãy đặt biến môi trường JAVA_HOME."
}

$Javac = Join-Path $JdkBin "javac.exe"
$JarExe = Join-Path $JdkBin "jar.exe"

$HadoopCmd = $null
if ($env:HADOOP_HOME -and (Test-Path (Join-Path $env:HADOOP_HOME "bin\hadoop.cmd"))) {
    $HadoopCmd = Join-Path $env:HADOOP_HOME "bin\hadoop.cmd"
} else {
    $HadoopCmd = "hadoop.cmd"
}

Write-Host "==> Sử dụng Java 11: $Javac"
Write-Host "==> Lấy Hadoop classpath..."
$Classpath = (& $HadoopCmd classpath)
if ($LASTEXITCODE -ne 0) {
    throw "Không thể lấy hadoop classpath."
}

if (Test-Path $BuildDir) {
    Remove-Item -Recurse -Force $BuildDir
}
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null

Write-Host "==> Biên dịch các file Java trong $SrcDir..."
$JavaFiles = Get-ChildItem -Path $SrcDir -Filter "*.java" | ForEach-Object { $_.FullName }
& $Javac -encoding UTF-8 -classpath $Classpath -d $BuildDir $JavaFiles
if ($LASTEXITCODE -ne 0) {
    throw "Biên dịch Java thất bại!"
}

Write-Host "==> Đóng gói $JarPath..."
if (Test-Path $JarPath) {
    Remove-Item -Force $JarPath
}
& $JarExe cvf $JarPath -C $BuildDir .
if ($LASTEXITCODE -ne 0) {
    throw "Đóng gói JAR thất bại!"
}

$ModeArgs = @()
if ($UseYarn) {
    Write-Host "==> Chạy Hadoop MapReduce K-Means trên YARN (K=$K, maxIter=$MaxIterations, eps=$Epsilon)..."
} else {
    Write-Host "==> Chạy Hadoop MapReduce K-Means (HDFS thật + LocalJobRunner, K=$K, maxIter=$MaxIterations, eps=$Epsilon)..."
    $ModeArgs = @("-D", "mapreduce.framework.name=local")
}
& $HadoopCmd jar $JarPath kmeans.KMeansDriver @ModeArgs $InputPath $OutputBase $K $MaxIterations $Epsilon
if ($LASTEXITCODE -ne 0) {
    throw "Job Hadoop MapReduce K-Means thất bại!"
}

Write-Host "==> Hoàn tất!"
