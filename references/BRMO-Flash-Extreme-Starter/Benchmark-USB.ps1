[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$RunDirectory,
    [string]$ExpectedSha256,
    [string]$RestoreDirectory,
    [string]$Methods = 'zip,xz,extreme',
    [ValidateRange(1,10)][int]$Rounds = 1,
    [ValidateRange(1,64)][int]$BlockMiB = 16,
    [ValidatePattern('^[A-Za-z]$')][string]$DriveLetter = 'F',
    [string]$ExpectedLabel = 'USB20FD',
    [string]$Python = 'py'
)
$ErrorActionPreference = 'Stop'
$volume = Get-Volume -DriveLetter $DriveLetter
if ($volume.FileSystemLabel -ne $ExpectedLabel -or $volume.FileSystem -ne 'FAT32') {
    throw 'Unexpected volume label or filesystem. Verify the drive before any writes.'
}
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$run = [IO.Path]::GetFullPath($RunDirectory)
$lab = "${DriveLetter}:\BRMO_Extreme_Lab"
if (!$run.StartsWith($lab + '\', [StringComparison]::OrdinalIgnoreCase)) { throw "RunDirectory must be a new subdirectory of $lab" }
if (Test-Path -LiteralPath $run) { throw 'RunDirectory already exists.' }
$parent = Split-Path -Parent $run
if ($parent -ne $lab) { throw 'RunDirectory must be directly under the lab root.' }
if (!(Test-Path -LiteralPath $lab)) { New-Item -ItemType Directory -Path $lab | Out-Null }
$argsList = @('-m','brmo_extreme','benchmark',$sourcePath,$run,'--methods',$Methods,'--rounds',"$Rounds",'--block-mib',"$BlockMiB")
if ($ExpectedSha256) { $argsList += @('--expected-sha256',$ExpectedSha256) }
if ($RestoreDirectory) { $argsList += @('--restore-dir',[IO.Path]::GetFullPath($RestoreDirectory)) }
if ([IO.Path]::GetFileNameWithoutExtension($Python) -eq 'py') { $argsList = @('-3') + $argsList }
Push-Location $PSScriptRoot
try {
    & $Python @argsList
    if ($LASTEXITCODE -ne 0) { throw "Benchmark exited with code $LASTEXITCODE. Inspect partial logs; do not trust incomplete trials." }
} finally { Pop-Location }
