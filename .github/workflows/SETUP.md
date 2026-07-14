# GitHub CI/CD Setup Guide - Video Processing Worker

## Quick Setup (3 Steps)

### Step 1: Run Configuration Script

```powershell
cd "D:\Work\MentLMS\video processing worker\.github\workflows"
.\setup-azure.ps1
```

**Important:** Copy the JSON output for `AZURE_CREDENTIALS` - you'll need it in the next step!

---

### Step 2: Add GitHub Secrets

Go to: `https://github.com/YOUR_USERNAME/YOUR_REPO/settings/secrets/actions`

Click "New repository secret" and add these secrets:

#### For Test Environment:

| Secret Name | Value |
|------------|-------|
| `REGISTRY_LOGIN_SERVER` | `mentlmsregistry-hmabheeydza2dacg.azurecr.io` |
| `REGISTRY_USERNAME` | `mentlmsregistry` |
| `REGISTRY_PASSWORD` | `xxx` |
| `AZURE_CREDENTIALS` | *(Paste the JSON from Step 1)* |
| `AZURE_CONTAINER_APP_JOB_NAME` | `video-processor-job` |
| `AZURE_RESOURCE_GROUP` | `mentlms-rg` |

#### For Production Environment (add these additionally):

| Secret Name | Value |
|------------|-------|
| `AZURE_CREDENTIALS_PROD` | *(Separate service principal JSON)* |
| `AZURE_CONTAINER_APP_JOB_NAME_PROD` | *(Your production container app job name)* |
| `AZURE_RESOURCE_GROUP_PROD` | *(Your production resource group)* |

---

### Step 3: Deploy

#### Deploy to Test:
```bash
git checkout test
git add .
git commit -m "Setup CI/CD"
git push origin test
```

#### Deploy to Production:
```bash
git checkout main
git add .
git commit -m "Deploy to production"
git push origin main
```

Watch your deployment at: `https://github.com/YOUR_REPO/actions`

---

## How It Works

```
Push to test/main branch
    ↓
GitHub Actions runs
    ↓
Builds Docker image with Python 3.11, FFmpeg & Shaka Packager
    ↓
Tags: latest & {SHA} for test, prod-latest & prod-{SHA} for production
    ↓
Pushes to Azure Container Registry
    ↓
Azure Container App Job automatically updates with new image
    ↓
Job triggers on queue messages and processes videos ✓
```

---

## Verify Deployment

```powershell
# Check container app job status
az containerapp job show --name video-processor-job --resource-group mentlms-rg

# View job execution history
az containerapp job execution list --name video-processor-job --resource-group mentlms-rg

# View logs from latest execution
az containerapp job logs show --name video-processor-job --resource-group mentlms-rg

# Check images in registry
az acr repository show-tags --name mentlmsregistry --repository video-processor
```

---

## Troubleshooting

**Problem:** GitHub Actions fails with authentication error  
**Solution:** Verify all secrets are added correctly in GitHub (6 for test + 3 for production)

**Problem:** Container App Job doesn't update after successful deployment  
**Solution:** 
```powershell
az containerapp job show --name video-processor-job --resource-group mentlms-rg
az containerapp job stop --name video-processor-job --resource-group mentlms-rg
```

**Problem:** Job not triggering on queue messages  
**Solution:** Check environment variables and queue configuration:
```powershell
az containerapp job show --name video-processor-job --resource-group mentlms-rg --query "properties.configuration"
```

**Problem:** Container registry authentication fails  
**Solution:** Re-run the setup script: `.\setup-azure.ps1`

---

## Daily Workflow

### Development:
1. Make your changes to video processing code
2. Test locally with Docker: `docker build -t video-worker . && docker run video-worker`
3. Commit to `test` branch
4. Push: `git push origin test`
5. Monitor: GitHub Actions tab
6. Verify: Check queue processing and logs

### Production:
1. Merge `test` → `main` branch (after testing)
2. Push: `git push origin main`
3. Monitor: GitHub Actions tab
4. Verify: Production worker is processing

Done! No manual deployment needed.
