[CmdletBinding()]
param(
    [ValidateSet('fixture', 'mcp')]
    [string]$Mode = 'fixture',
    [ValidateRange(1, 65535)]
    [int]$ApiPort = 8000,
    [ValidateRange(1, 65535)]
    [int]$WebPort = 3000
)

$ErrorActionPreference = 'Stop'
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$apiRoot = Join-Path $repositoryRoot 'services\api'
$webRoot = Join-Path $repositoryRoot 'apps\web'

function Assert-FreePort {
    param([int]$Port)

    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    if ($listeners.Count -gt 0) {
        throw "Port $Port is already listening. Stop that process before starting LineageGuard."
    }
}

function Start-HiddenProcess {
    param(
        [string]$FileName,
        [string]$WorkingDirectory,
        [string[]]$Arguments,
        [hashtable]$Environment
    )

    $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $argumentString = [string]::Join(' ', $Arguments)
    if ($FileName.EndsWith('.cmd', [System.StringComparison]::OrdinalIgnoreCase)) {
        $startInfo.FileName = $env:ComSpec
        $startInfo.Arguments = "/d /s /c `"`"$FileName`" $argumentString`""
    }
    else {
        $startInfo.FileName = $FileName
        $startInfo.Arguments = $argumentString
    }
    $startInfo.WorkingDirectory = $WorkingDirectory
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    foreach ($name in $Environment.Keys) {
        $startInfo.Environment[$name] = [string]$Environment[$name]
    }

    $process = [System.Diagnostics.Process]::Start($startInfo)
    if ($null -eq $process) {
        throw "Could not start $FileName."
    }
    return $process
}

function Start-HiddenCmdProcess {
    param(
        [string]$FileName,
        [string]$WorkingDirectory,
        [string[]]$Arguments,
        [hashtable]$Environment
    )

    $prior = @{}
    foreach ($name in $Environment.Keys) {
        $prior[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        [Environment]::SetEnvironmentVariable($name, [string]$Environment[$name], 'Process')
    }
    try {
        return Start-Process -FilePath $FileName -WorkingDirectory $WorkingDirectory -ArgumentList $Arguments -WindowStyle Hidden -PassThru
    }
    finally {
        foreach ($name in $Environment.Keys) {
            [Environment]::SetEnvironmentVariable($name, $prior[$name], 'Process')
        }
    }
}

function Wait-Healthy {
    param(
        [string]$Uri,
        [string]$Name
    )

    $deadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $deadline) {
        try {
            $response = Invoke-WebRequest -Uri $Uri -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 400) {
                return
            }
        }
        catch {
            # The child process is still starting; do not emit credentials or child output.
        }
        Start-Sleep -Milliseconds 500
    }
    throw "$Name did not become healthy within 45 seconds."
}

function Stop-StartedListener {
    param(
        [int]$Port,
        [string]$ExpectedCommandPath
    )

    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $listener) {
        return
    }

    $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)" -ErrorAction SilentlyContinue
    if ($null -eq $processInfo -or [string]::IsNullOrWhiteSpace($processInfo.CommandLine) -or $processInfo.CommandLine.IndexOf($ExpectedCommandPath, [System.StringComparison]::OrdinalIgnoreCase) -lt 0) {
        Write-Warning "Refusing to stop listener $($listener.OwningProcess) on port $Port because it was not proven to belong to LineageGuard."
        return
    }

    Stop-Process -Id $listener.OwningProcess -Force
}

function Stop-StartedProcess {
    param([System.Diagnostics.Process]$Process)

    if ($Process -and -not $Process.HasExited) {
        Stop-Process -Id $Process.Id -Force
    }
}

function Remove-StartedProcesses {
    param(
        [System.Diagnostics.Process]$ApiProcess,
        [System.Diagnostics.Process]$WebProcess,
        [bool]$ApiLaunched,
        [bool]$WebLaunched
    )

    if ($WebLaunched) {
        Stop-StartedListener -Port $WebPort -ExpectedCommandPath $webRoot
        Stop-StartedProcess $WebProcess
    }
    if ($ApiLaunched) {
        Stop-StartedListener -Port $ApiPort -ExpectedCommandPath $apiRoot
        Stop-StartedProcess $ApiProcess
    }
}

if ($ApiPort -eq $WebPort) {
    throw 'ApiPort and WebPort must differ.'
}

Assert-FreePort $ApiPort
Assert-FreePort $WebPort

$apiEnvironment = @{ LINEAGEGUARD_GATEWAY_MODE = $Mode }
$apiEnvironment.LINEAGEGUARD_ALLOWED_ORIGINS = "[`"http://127.0.0.1:$WebPort`"]"
if ($Mode -eq 'fixture') {
    $apiEnvironment.LINEAGEGUARD_FIXTURE_PATH = 'tests/fixtures/northstar_context.json'
}
else {
    foreach ($name in @(
        'LINEAGEGUARD_DATAHUB_GMS_URL',
        'LINEAGEGUARD_DATAHUB_MCP_COMMAND',
        'LINEAGEGUARD_DATAHUB_MCP_PACKAGE'
    )) {
        if (-not (Test-Path "Env:$name")) {
            throw "$name must be set before -Mode mcp."
        }
        $apiEnvironment[$name] = (Get-Item "Env:$name").Value
    }
    if (Test-Path 'Env:LINEAGEGUARD_DATAHUB_GMS_TOKEN') {
        $apiEnvironment.LINEAGEGUARD_DATAHUB_GMS_TOKEN = (Get-Item 'Env:LINEAGEGUARD_DATAHUB_GMS_TOKEN').Value
    }
    if (Test-Path 'Env:LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE') {
        $apiEnvironment.LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE = (Get-Item 'Env:LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE').Value
    }
}

$apiProcess = $null
$webProcess = $null
$apiLaunched = $false
$webLaunched = $false
try {
    $apiUrl = "http://127.0.0.1:$ApiPort"
    $webUrl = "http://127.0.0.1:$WebPort"
    $apiProcess = Start-HiddenProcess -FileName 'uv' -WorkingDirectory $apiRoot -Arguments @('run', 'uvicorn', 'lineageguard_api.app:app', '--host', '127.0.0.1', '--port', "$ApiPort") -Environment $apiEnvironment
    $apiLaunched = $true
    Wait-Healthy -Uri "$apiUrl/api/health" -Name 'LineageGuard API'

    $webProcess = Start-HiddenCmdProcess -FileName 'npm.cmd' -WorkingDirectory $webRoot -Arguments @('run', 'dev', '--', '--hostname', '127.0.0.1', '--port', "$WebPort") -Environment @{ NEXT_PUBLIC_API_BASE_URL = $apiUrl }
    $webLaunched = $true
    Wait-Healthy -Uri $webUrl -Name 'LineageGuard web app'

    $apiListener = Get-NetTCPConnection -State Listen -LocalPort $ApiPort -ErrorAction Stop | Select-Object -First 1
    $webListener = Get-NetTCPConnection -State Listen -LocalPort $WebPort -ErrorAction Stop | Select-Object -First 1

    Write-Host "LineageGuard is ready at $webUrl"
    Write-Host "Mode: $Mode. This script does not start, stop, or modify DataHub."
    Write-Host "Cleanup: Stop-Process -Id $($apiListener.OwningProcess), $($webListener.OwningProcess)"
}
catch {
    Remove-StartedProcesses -ApiProcess $apiProcess -WebProcess $webProcess -ApiLaunched $apiLaunched -WebLaunched $webLaunched
    throw
}
