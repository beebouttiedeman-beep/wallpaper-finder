<#
.SYNOPSIS
    一键安装 wallpaper-finder 技能到本地 AI Agent 技能目录（Windows PowerShell）。
.EXAMPLE
    .\install.ps1
    .\install.ps1 -Target claude
    .\install.ps1 -Target all -RunDoctor
#>
param(
    [ValidateSet("agents", "claude", "all")]
    [string]$Target = "agents",
    [switch]$RunDoctor
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

function Install-ToDir([string]$DestDir) {
    Write-Host "正在安装 wallpaper-finder 到: $DestDir" -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path (Join-Path $DestDir "scripts") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $DestDir "references") | Out-Null

    Copy-Item -Force (Join-Path $RepoRoot "SKILL.md") (Join-Path $DestDir "SKILL.md")
    Copy-Item -Force (Join-Path $RepoRoot "scripts\we_finder.py") (Join-Path $DestDir "scripts\we_finder.py")
    Copy-Item -Force (Join-Path $RepoRoot "references\troubleshooting.md") (Join-Path $DestDir "references\troubleshooting.md")
}

$Targets = @()
if ($Target -eq "agents" -or $Target -eq "all") {
    $Targets += (Join-Path $HOME ".agents\skills\wallpaper-finder")
}
if ($Target -eq "claude" -or $Target -eq "all") {
    $Targets += (Join-Path $HOME ".claude\skills\wallpaper-finder")
}

foreach ($dir in $Targets) {
    Install-ToDir $dir
}

Write-Host "`n正在检查 Python 与 Pillow 依赖..." -ForegroundColor Cyan
python -c "import PIL; print('Pillow OK:', PIL.__version__)"
if ($LASTEXITCODE -ne 0) {
    Write-Warning "未检测到 Pillow，请执行: pip install Pillow"
} else {
    Write-Host "安装完成！现在可以直接向 AI 发送壁纸截图并说“帮我找一下这张壁纸”。" -ForegroundColor Green
    if ($RunDoctor) {
        python (Join-Path $Targets[0] "scripts\we_finder.py") doctor
    }
}
