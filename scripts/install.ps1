<#
.SYNOPSIS
    Copies the mods of this repository into a Grounded 2 installation, or removes them.

.EXAMPLE
    .\scripts\install.ps1 -GameDir "C:\Program Files (x86)\Steam\steamapps\common\Grounded2" -Mod G2C_Recon

.EXAMPLE
    .\scripts\install.ps1 -GameDir "C:\Program Files (x86)\Steam\steamapps\common\Grounded2" -Mod G2C_Recon -Uninstall
#>
[CmdletBinding()]
param(
    # The folder that contains Grounded2.exe.
    [Parameter(Mandatory)]
    [string]$GameDir,

    # Which mods to install. Default: all of them.
    [ValidateSet('G2C_Recon', 'G2C_Companions')]
    [string[]]$Mod = @('G2C_Recon', 'G2C_Companions'),

    [switch]$Uninstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$source = Join-Path (Split-Path -Parent $PSScriptRoot) 'mods'
$modsDir = Join-Path $GameDir 'Augusta\Binaries\Win64\ue4ss\Mods'

if (-not (Test-Path -LiteralPath (Join-Path $GameDir 'Grounded2.exe'))) {
    throw "Grounded2.exe not found in '$GameDir'. Pass the folder that contains it."
}
if (-not (Test-Path -LiteralPath $modsDir)) {
    throw "UE4SS is not installed: '$modsDir' does not exist. Install UE4SS for Grounded 2 first."
}
if (Get-Process -Name 'Grounded2*' -ErrorAction SilentlyContinue) {
    throw 'Grounded 2 is running. Close the game and run this script again.'
}

foreach ($name in $Mod) {
    $target = Join-Path $modsDir $name
    if (Test-Path -LiteralPath $target) {
        Remove-Item -LiteralPath $target -Recurse -Force
    }
    if ($Uninstall) {
        Write-Host "Removed $name"
        continue
    }
    Copy-Item -LiteralPath (Join-Path $source $name) -Destination $target -Recurse
    Get-ChildItem -LiteralPath $target -Recurse -Force -Filter '.gitkeep' | Remove-Item -Force
    Write-Host "Installed $name -> $target"
}
