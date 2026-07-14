# GitHub Actions CI/CD Configuration Script (PowerShell)
# This script configures existing Azure resources for GitHub Actions deployment
# Run this script in PowerShell with Azure CLI installed

# ============================================
# CONFIGURATION - UPDATE THESE VALUES
# ============================================

$SUBSCRIPTION_ID = "6825e581-7b86-4d67-9fc1-0ba4a15ebbde"
$RG = "mentlms-rg"
$REGISTRY_URL = "mentlmsregistry-hmabheeydza2dacg.azurecr.io"
$IMAGE_NAME = "video-processor"
$CONTAINER_APP_JOB_NAME = "video-processor-job"

# Registry credentials
$REGISTRY_USERNAME = "mentlmsregistry"
$REGISTRY_PASSWORD = "xxxx"

# ============================================
# STEP 1: Set Subscription
# ============================================

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Step 1: Setting Azure Subscription" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

az account set --subscription $SUBSCRIPTION_ID
Write-Host "Subscription set: $SUBSCRIPTION_ID" -ForegroundColor Green

# ============================================
# STEP 2: Verify Container App Job Configuration
# ============================================

Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Step 2: Verifying Container App Job" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

Write-Host "Checking container app job..." -ForegroundColor Yellow
az containerapp job show `
  --name $CONTAINER_APP_JOB_NAME `
  --resource-group $RG `
  --query "name" `
  --output tsv

Write-Host "Container App Job verified: $CONTAINER_APP_JOB_NAME" -ForegroundColor Green

# ============================================
# STEP 3: Create Service Principal for GitHub
# ============================================

Write-Host ""
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Step 3: Creating Service Principal for GitHub Actions" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

Write-Host "Creating Service Principal..." -ForegroundColor Yellow
$timestamp = [DateTimeOffset]::Now.ToUnixTimeSeconds()
$SP = az ad sp create-for-rbac `
  --name "video-worker-github-$timestamp" `
  --role contributor `
  --scopes "/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG" `
  --sdk-auth

Write-Host ""
Write-Host "AZURE_CREDENTIALS (Add to GitHub Secrets):" -ForegroundColor Magenta
Write-Host "==============================================" -ForegroundColor Magenta
Write-Host $SP -ForegroundColor White
Write-Host "==============================================" -ForegroundColor Magenta
Write-Host ""

# ============================================
# SUMMARY
# ============================================

Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host "CI/CD CONFIGURATION COMPLETED!" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host ""
Write-Host "GitHub Secrets Configuration:" -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host "Go to: GitHub Repository -> Settings -> Secrets and variables -> Actions" -ForegroundColor White
Write-Host ""
Write-Host "Add these secrets:" -ForegroundColor Yellow
Write-Host ""
Write-Host "For Test Environment:" -ForegroundColor Magenta
Write-Host "1. REGISTRY_LOGIN_SERVER" -ForegroundColor Cyan
Write-Host "   $REGISTRY_URL" -ForegroundColor White
Write-Host "2. REGISTRY_USERNAME" -ForegroundColor Cyan
Write-Host "   $REGISTRY_USERNAME" -ForegroundColor White
Write-Host "3. REGISTRY_PASSWORD" -ForegroundColor Cyan
Write-Host "   $REGISTRY_PASSWORD" -ForegroundColor White
Write-Host "4. AZURE_CREDENTIALS (JSON from above)" -ForegroundColor Cyan
Write-Host "5. AZURE_CONTAINER_APP_JOB_NAME" -ForegroundColor Cyan
Write-Host "   $CONTAINER_APP_JOB_NAME" -ForegroundColor White
Write-Host "6. AZURE_RESOURCE_GROUP" -ForegroundColor Cyan
Write-Host "   $RG" -ForegroundColor White
Write-Host ""
Write-Host "For Production Environment (add these with _PROD suffix):" -ForegroundColor Magenta
Write-Host "- AZURE_CREDENTIALS_PROD" -ForegroundColor Cyan
Write-Host "- AZURE_CONTAINER_APP_JOB_NAME_PROD" -ForegroundColor Cyan
Write-Host "- AZURE_RESOURCE_GROUP_PROD" -ForegroundColor Cyan
Write-Host ""
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host "Test Your CI/CD Pipeline:" -ForegroundColor Yellow
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host "   git push origin test    # Deploys to test environment" -ForegroundColor White
Write-Host ""
Write-Host "Monitor at: https://github.com/YOUR_REPO/actions" -ForegroundColor White
Write-Host "==============================================" -ForegroundColor Cyan
