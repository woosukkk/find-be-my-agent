# Writes a secret into .env next to this script (default: ANTHROPIC_API_KEY).
# The key is typed hidden, never printed, and .env is git-ignored.
#   .\set-key.ps1                                                   Claude API key (sk-ant-...)
#   .\set-key.ps1 -Name SUPABASE_SERVICE_ROLE_KEY -Prefix sb_secret_  Supabase secret key
param([string]$Name = 'ANTHROPIC_API_KEY', [string]$Prefix = 'sk-ant-')
$envFile = Join-Path $PSScriptRoot '.env'
if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $PSScriptRoot '.env.example') $envFile }

$secure = Read-Host "Paste the value for $Name ($Prefix...) and press Enter. It will not be shown" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr).Trim() }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }

if (-not $key.StartsWith($Prefix)) {
    Write-Host "That does not look right (it should start with $Prefix). Nothing was saved."
    return
}

$lines = @([IO.File]::ReadAllLines($envFile) | Where-Object { $_ -notmatch "^$Name=" })
[IO.File]::WriteAllLines($envFile, @("$Name=$key") + $lines)  # UTF-8, no BOM
$key = $null
Write-Host 'Saved to .env. You can tell Claude it is done.'
