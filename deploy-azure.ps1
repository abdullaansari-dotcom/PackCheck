# Deploys PackCheck to Azure Container Apps (website + API in one container).
#
# The image is built by GitHub Actions (.github/workflows/docker-image.yml) and stored at ghcr.io, because
# Azure for Students does not allow building images inside Azure. This script only tells Azure to run it.
#
# Run from the PackCheck folder in PowerShell:
#   .\deploy-azure.ps1 -Image ghcr.io/<github-user>/packcheck:latest -GhcrUser <github-user> -GhcrToken <token>
# (-GhcrUser/-GhcrToken are only needed while the image is private; see DEPLOY.md.)
# Re-run it after a new image is built or after changing .env: it updates the same app and address.
# Needs: Azure CLI (winget install Microsoft.AzureCLI) and a signed-in Azure for Students subscription (az login).

param(
    [Parameter(Mandatory = $true)][string]$Image,
    [string]$GhcrUser = "",
    [string]$GhcrToken = "",
    [string]$ResourceGroup = "packcheck-rg",
    [string]$AppName = "packcheck",
    [string]$Location = "centralindia",   # if Azure refuses this region, try: southindia, eastus, westeurope
    [string]$Cpu = "2",
    [string]$Memory = "4Gi"
)
# "Continue", not "Stop": in Windows PowerShell 5.1 a warning that az prints would otherwise end the script.
# Failures are caught instead by checking the exit code of each az call (RunAz).
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

function Need($ok, $msg) { if (-not $ok) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 } }
# (named RunAz, not Az: PowerShell ignores case, so a function called "Az" would call itself instead of az)
function RunAz { & az.cmd @args; if ($LASTEXITCODE -ne 0) { Write-Host "ERROR: az $($args[0..2] -join ' ') failed" -ForegroundColor Red; exit 1 } }

Need (Get-Command az -ErrorAction SilentlyContinue) "Azure CLI not found. Install it: winget install Microsoft.AzureCLI, then open a NEW PowerShell window."
Need (Test-Path ".env") "No .env file here. Run this from the PackCheck folder that has your .env."
$Image = $Image.ToLower()
Need ($Image.StartsWith("ghcr.io/")) "-Image should look like ghcr.io/<github-user>/packcheck:latest"

# ---- read .env ------------------------------------------------------------------------------------------
$envVars = [ordered]@{}
foreach ($line in Get-Content ".env") {
    $t = $line.Trim()
    if ($t -eq "" -or $t.StartsWith("#") -or -not $t.Contains("=")) { continue }
    $k, $v = $t.Split("=", 2)
    $k = $k.Trim(); $v = $v.Trim().Trim('"').Trim("'")
    if ($v -ne "") { $envVars[$k] = $v }
}
Need ($envVars.Contains("SUPABASE_URL") -and $envVars.Contains("SUPABASE_SERVICE_KEY")) "SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in .env."

# ---- signed in? + one-time setup ------------------------------------------------------------------------
cmd /c "az account show -o none >nul 2>nul"
if ($LASTEXITCODE -ne 0) { RunAz login }
Write-Host "Subscription: $(az account show --query name -o tsv)"
RunAz extension add --name containerapp --upgrade --only-show-errors
RunAz provider register --namespace Microsoft.App --wait
RunAz provider register --namespace Microsoft.OperationalInsights --wait

# ---- create/update the app from the GitHub-built image ---------------------------------------------------
RunAz group create --name $ResourceGroup --location $Location --only-show-errors -o none
$registry = @()
if ($GhcrToken -ne "") {
    Need ($GhcrUser -ne "") "-GhcrUser is needed together with -GhcrToken"
    $registry = @("--registry-server", "ghcr.io", "--registry-username", $GhcrUser, "--registry-password", $GhcrToken)
}
Write-Host "Creating/updating the app from $Image (a few minutes)..." -ForegroundColor Cyan
RunAz containerapp up --name $AppName --resource-group $ResourceGroup --location $Location `
    --image $Image --ingress external --target-port 8000 @registry

$fqdn = az containerapp show -n $AppName -g $ResourceGroup --query properties.configuration.ingress.fqdn -o tsv
$url = "https://$fqdn"

# ---- settings: secret values go into Container Apps secrets, the rest into plain env vars ----------------
$secretKeys = @("SUPABASE_SERVICE_KEY", "AUTH_SECRET", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "BREVO_API_KEY", "SMTP_PASSWORD")
# Reset links must point at the live site. Keep an APP_URL from .env if it is a public address (e.g. the
# Cloudflare Worker / your own domain); otherwise use the Azure address.
if (-not $envVars.Contains("APP_URL") -or $envVars["APP_URL"] -match "localhost|127\.0\.0\.1") { $envVars["APP_URL"] = $url }
$url = $envVars["APP_URL"]
$envVars["OCR_WARMUP"] = "true"            # load OCR models right after start, not on the first scan
if (-not $envVars.Contains("OCR_ENGINE")) { $envVars["OCR_ENGINE"] = "paddleocr" }

$secretArgs = @(); $envArgs = @()
foreach ($k in $envVars.Keys) {
    if ($secretKeys -contains $k) {
        $name = $k.ToLower().Replace("_", "-")
        $secretArgs += "$name=$($envVars[$k])"
        $envArgs += "$k=secretref:$name"
    } else {
        $envArgs += "$k=$($envVars[$k])"
    }
}
if ($secretArgs.Count) { RunAz containerapp secret set -n $AppName -g $ResourceGroup --secrets @secretArgs -o none }

# 2 CPU / 4 GiB for the OCR models; 0 replicas when idle (no cost), at most 1 (history and models live in it).
# DEPLOYED_AT changes every run, so Azure always makes a new revision and pulls the newest :latest image.
# (A revision suffix would do the same, but "Express" environments reject it.)
$envArgs += "DEPLOYED_AT=$(Get-Date -Format 'yyyyMMddHHmmss')"
RunAz containerapp update -n $AppName -g $ResourceGroup --image $Image --cpu $Cpu --memory $Memory `
    --min-replicas 0 --max-replicas 1 --set-env-vars @envArgs -o none

Write-Host ""
Write-Host "Deployed: $url" -ForegroundColor Green
Write-Host "Check:    $url/health   and   $url/api/db-test"
Write-Host "After it has been idle, the first visit takes about a minute while the container starts."
