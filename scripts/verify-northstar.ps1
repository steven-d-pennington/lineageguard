$ErrorActionPreference = 'Stop'
$repositoryRoot = Split-Path -Parent $PSScriptRoot

function Invoke-Native {
    param(
        [scriptblock]$Command,
        [string]$Description
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with native exit code $LASTEXITCODE."
    }
}

Push-Location (Join-Path $repositoryRoot 'services/api')
try {
    Invoke-Native {
        cmd /d /s /c "set LINEAGEGUARD_LIVE_DATAHUB=1&& uv run pytest tests/integration/test_datahub_live.py -v -s -m integration"
    } 'Live DataHub integration acceptance'
}
finally {
    Pop-Location
}
