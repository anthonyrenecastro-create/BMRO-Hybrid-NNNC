[CmdletBinding()]
param([string]$Python = 'py')
$ErrorActionPreference = 'Stop'
$argsList = @('-m','unittest','discover','-s','tests','-v')
if ([IO.Path]::GetFileNameWithoutExtension($Python) -eq 'py') { $argsList = @('-3') + $argsList }
Push-Location $PSScriptRoot
try {
    & $Python @argsList
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
} finally { Pop-Location }
