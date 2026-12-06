$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

python -m PyInstaller --version *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller is missing. Install the build dependencies with: python -m pip install -r requirements-build.txt"
    exit 1
}

$distDir = Join-Path $PSScriptRoot "dist"
$workDir = Join-Path $PSScriptRoot "build\pyinstaller"
$specDir = Join-Path $PSScriptRoot "build\spec"
$iconPath = Join-Path $PSScriptRoot "frosty.ico"
New-Item -ItemType Directory -Force -Path $distDir, $workDir, $specDir | Out-Null

$buildArgs = @(
    "--clean",
    "--noconfirm",
    "--onefile",
    "--windowed",
    "--name", "FrostyControl",
    "--icon", $iconPath,
    "--add-data", "$iconPath;.",
    "--hidden-import", "hid",
    "--distpath", $distDir,
    "--workpath", $workDir,
    "--specpath", $specDir,
    "main.py"
)
python -m PyInstaller @buildArgs

if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "Created $distDir\FrostyControl.exe"