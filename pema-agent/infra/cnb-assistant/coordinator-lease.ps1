param(
    [Parameter(Mandatory=$true)][ValidateSet('Acquire','Renew','Release')][string]$Action,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9_-]{3,100}$')][string]$Owner,
    [ValidateRange(60,3600)][int]$LifetimeSeconds = 1200,
    [string]$NextTask = ''
)
$ErrorActionPreference = 'Stop'
$repoPath = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
$statePath = Join-Path $repoPath '.local/cnb-assistant'
New-Item -ItemType Directory -Path $statePath -Force | Out-Null
$leasePath = Join-Path $statePath 'coordinator-lease.json'
$lockPath = Join-Path $statePath 'coordinator.lock'
# One process performs read/check/write at a time; a second process fails instead of overlapping.
$guard = [IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
try {
    $now = [DateTimeOffset]::UtcNow
    $current = $null
    if (Test-Path -LiteralPath $leasePath) {
        $current = Get-Content -LiteralPath $leasePath -Raw | ConvertFrom-Json
    }
    if ($Action -eq 'Acquire') {
        if ($null -ne $current -and [DateTimeOffset]::Parse($current.expires_at) -gt $now -and $current.owner -ne $Owner) {
            throw "Another coordinator holds a live lease: $($current.owner). Do not start another worker."
        }
    } elseif ($null -eq $current -or $current.owner -ne $Owner) {
        throw 'Only the current lease owner may renew or release it.'
    }
    $expiry = if ($Action -eq 'Release') { $now } else { $now.AddSeconds($LifetimeSeconds) }
    $record = @{ owner=$Owner; branch='feat/cnb-assistant'; updated_at=$now.ToString('o'); expires_at=$expiry.ToString('o'); next=$NextTask }
    $tempPath = Join-Path $statePath ('lease-' + [Guid]::NewGuid().ToString('N') + '.tmp')
    [IO.File]::WriteAllText($tempPath,($record | ConvertTo-Json),[Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $tempPath -Destination $leasePath -Force
    Write-Output ($record | ConvertTo-Json -Compress)
} finally {
    $guard.Dispose()
}
