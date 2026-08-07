param(
    [string]$OutputDirectory = "dist"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Version = (
    Select-String -Path (Join-Path $Root "pyproject.toml") -Pattern '^version = "(.+)"$'
).Matches.Groups[1].Value
$Stage = Join-Path $env:TEMP "orangevc-xiaozhi-connector-$Version"
$Archive = Join-Path $Root "$OutputDirectory\OrangeVC-XiaoZhi-Connector-$Version-windows.zip"

if (Test-Path -LiteralPath $Stage) {
    Remove-Item -LiteralPath $Stage -Recurse -Force
}
New-Item -ItemType Directory -Path $Stage | Out-Null

$Items = @(
    "orangevc_xiaozhi_connector",
    "examples",
    "docs",
    "OrangeVC-XiaoZhi-Connector.cmd",
    "OrangeVC-StackChan-Connector.cmd",
    "pyproject.toml",
    "README.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "LICENSE",
    "NOTICE",
    "SECURITY.md"
)
foreach ($Item in $Items) {
    Copy-Item -LiteralPath (Join-Path $Root $Item) -Destination $Stage -Recurse
}

# Never ship local bytecode or runtime state copied from a developer checkout.
$ResolvedStage = [IO.Path]::GetFullPath($Stage)
$ResolvedTemp = [IO.Path]::GetFullPath($env:TEMP)
if (-not $ResolvedStage.StartsWith($ResolvedTemp, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to clean an unexpected staging directory: $ResolvedStage"
}
Get-ChildItem -LiteralPath $Stage -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force
Get-ChildItem -LiteralPath $Stage -Recurse -File -Include "*.pyc", "connection-state.json", "mcp-protocol.jsonl*" |
    Remove-Item -Force

New-Item -ItemType Directory -Path (Split-Path $Archive) -Force | Out-Null
if (Test-Path -LiteralPath $Archive) {
    Remove-Item -LiteralPath $Archive -Force
}
Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $Archive
$Hash = Get-FileHash -LiteralPath $Archive -Algorithm SHA256
"$($Hash.Hash.ToLower())  $([IO.Path]::GetFileName($Archive))" |
    Set-Content -LiteralPath "$Archive.sha256" -Encoding ascii

Write-Host "Created $Archive"
Write-Host "SHA256 $($Hash.Hash)"
