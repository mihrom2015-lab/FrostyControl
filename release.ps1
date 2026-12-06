param(
    [string]$InnoSetupCompiler
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (-not $InnoSetupCompiler) {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($command) {
        $InnoSetupCompiler = $command.Source
    } else {
        $programFilesX86 = [Environment]::GetFolderPath("ProgramFilesX86")
        $candidates = @(
            (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
            (Join-Path $programFilesX86 "Inno Setup 6\ISCC.exe"),
            (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
        )
        $InnoSetupCompiler = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
}

if (-not $InnoSetupCompiler -or -not (Test-Path -LiteralPath $InnoSetupCompiler)) {
    throw "Inno Setup 6 compiler (ISCC.exe) not found. Install Inno Setup 6 or pass -InnoSetupCompiler with its full path."
}

& (Join-Path $PSScriptRoot "build.ps1")
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$distDir = Join-Path $PSScriptRoot "dist"
$setupExe = Join-Path $distDir "FrostyControl-Setup.exe"
if (Test-Path -LiteralPath $setupExe) {
    Remove-Item -LiteralPath $setupExe -Force
}
& $InnoSetupCompiler "/O$distDir" "/FFrostyControl-Setup" (Join-Path $PSScriptRoot "installer.iss")
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$tempRoot = [IO.Path]::GetTempPath()
$stageRoot = Join-Path $tempRoot ("FrostyControl-release-" + [guid]::NewGuid().ToString("N"))
try {
    $portableStage = Join-Path $stageRoot "portable"
    $setupStage = Join-Path $stageRoot "setup"
    New-Item -ItemType Directory -Force -Path $portableStage, $setupStage | Out-Null

    foreach ($file in @("README.md", "README.ru.md", "LICENSE")) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination $portableStage
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination $setupStage
    }
    Copy-Item -LiteralPath (Join-Path $distDir "FrostyControl.exe") -Destination $portableStage
    Copy-Item -LiteralPath $setupExe -Destination $setupStage

    Compress-Archive -Path (Join-Path $portableStage "*") -DestinationPath (Join-Path $distDir "FrostyControl-Portable.zip") -CompressionLevel Optimal -Force
    Compress-Archive -Path (Join-Path $setupStage "*") -DestinationPath (Join-Path $distDir "FrostyControl-Setup.zip") -CompressionLevel Optimal -Force
} finally {
    $fullStage = [IO.Path]::GetFullPath($stageRoot).TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    $fullTemp = [IO.Path]::GetFullPath($tempRoot).TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    if (-not $fullStage.StartsWith($fullTemp, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove staging path outside the temporary directory: $fullStage"
    }
    if (Test-Path -LiteralPath $stageRoot) {
        Remove-Item -LiteralPath $stageRoot -Recurse -Force
    }
}

Write-Host "Created:"
Write-Host "  $distDir\FrostyControl-Portable.zip"
Write-Host "  $distDir\FrostyControl-Setup.zip"