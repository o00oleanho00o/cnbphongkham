$ErrorActionPreference = 'Stop'
$envPath = Join-Path $PSScriptRoot '.env'
if (Test-Path -LiteralPath $envPath) { throw 'A .env already exists. Preserve it; use the documented startup command.' }
function New-CnbSecret {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes); return -join ($bytes | ForEach-Object { $_.ToString('x2') }) }
    finally { $rng.Dispose() }
}
@("CNB_PG_PASSWORD=$(New-CnbSecret)", "CNB_APP_PASSWORD=$(New-CnbSecret)", 'CNB_PORT=8091', "CNB_ZALO_SECRET=$(New-CnbSecret)", 'CNB_CONNECTOR_KEY=') | Set-Content -LiteralPath $envPath -Encoding ascii
Write-Output 'Created private .env. Start: docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml up -d --build'
