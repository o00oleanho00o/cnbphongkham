$ErrorActionPreference = 'Stop'
$repoPath = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
$envPath = Join-Path $PSScriptRoot '.env'
if (!(Test-Path -LiteralPath $envPath)) { throw 'Run setup.ps1 and start the CNB assistant first.' }
$composePath = Join-Path $PSScriptRoot 'compose.yml'
$composeArgs = @('compose','--env-file',$envPath,'-f',$composePath)
# The operator explicitly runs this helper. Use existing CNB home and runtime DB role.
# Only the private .env is writable; no secret appears in command arguments/output.
& docker @composeArgs run --rm --no-deps -v "${repoPath}:/workspace:ro" -v "${envPath}:/run/cnb-config/.env" assistant python /workspace/pema-agent/infra/cnb-assistant/provision-zalo.py /run/cnb-config/.env
if ($LASTEXITCODE -ne 0) { throw 'CNB Zalo provisioning failed. Existing credentials were preserved; inspect the message above.' }
& docker @composeArgs --profile connector up -d --build --no-deps zalo
if ($LASTEXITCODE -ne 0) { throw 'Zalo service startup failed. Do not repeatedly retry; inspect container status.' }
Write-Output 'Zalo service started. Open the Web menu: Tài khoản Zalo → Thêm tài khoản Zalo → Đăng nhập bằng QR.'
