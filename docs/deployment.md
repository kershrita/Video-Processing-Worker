# Deployment Guide

Complete step-by-step guide to deploy the video processing worker to Azure Container Apps.

## Prerequisites

- Azure subscription with Contributor or higher role
- Azure CLI installed ([download](https://learn.microsoft.com/cli/azure/install-azure-cli))
- Docker installed ([download](https://www.docker.com/products/docker-desktop/))
- Storage account already created
- Container registry (Azure Container Registry) created

---

## Step 1: Prepare Environment Variables

```powershell
# Your Azure details
$SUBSCRIPTION_ID = "6825e581-7b86-4d67-9fc1-0ba4a15ebbde"  # Your subscription ID
$RESOURCE_GROUP = "mentlms-rg"
$REGION = "East US"
$STORAGE_ACCOUNT = "mentlmsstorage"
$CONTAINER_REGISTRY = "mentlmsregistry-hmabheeydza2dacg"
$IDENTITY_NAME = "video-processor-identity"
$JOB_NAME = "video-processor-job"
$ENVIRONMENT_NAME = "video-processing-venv"

# Login to Azure
az login
az account set --subscription $SUBSCRIPTION_ID
```

---

## Step 2: Create Azure Storage Containers & Queue

```powershell
# Create containers
az storage container create --name raw-videos --account-name $STORAGE_ACCOUNT
az storage container create --name processed-videos --account-name $STORAGE_ACCOUNT

# Create queue
az storage queue create --name video-jobs --account-name $STORAGE_ACCOUNT

# Verify
az storage container list --account-name $STORAGE_ACCOUNT --query "[].name" -o table
az storage queue list --account-name $STORAGE_ACCOUNT --query "[].name" -o table
```

---

## Step 3: Build & Push Container Image

```powershell
# Build the image
docker build -t $CONTAINER_REGISTRY.azurecr.io/video-processor:latest .

# Login to container registry
az acr login --name $CONTAINER_REGISTRY

# Push image
docker push "$CONTAINER_REGISTRY.azurecr.io/video-processor:latest"

# Verify
az acr repository list --name $CONTAINER_REGISTRY
```

---

## Step 4: Create User-Assigned Managed Identity

```powershell
# Create the identity
az identity create `
  --name $IDENTITY_NAME `
  --resource-group $RESOURCE_GROUP `
  --location $REGION

# Get identity details (you'll need these)
$IDENTITY_ID = az identity show `
  --name $IDENTITY_NAME `
  --resource-group $RESOURCE_GROUP `
  --query id -o tsv

$IDENTITY_CLIENT_ID = az identity show `
  --name $IDENTITY_NAME `
  --resource-group $RESOURCE_GROUP `
  --query clientId -o tsv

$IDENTITY_PRINCIPAL_ID = az identity show `
  --name $IDENTITY_NAME `
  --resource-group $RESOURCE_GROUP `
  --query principalId -o tsv

Write-Host "Identity ID: $IDENTITY_ID"
Write-Host "Client ID: $IDENTITY_CLIENT_ID"
Write-Host "Principal ID: $IDENTITY_PRINCIPAL_ID"
```

---

## Step 5: Grant RBAC Permissions

### Grant Storage Permissions

```powershell
# Get storage account resource ID
$STORAGE_ID = az storage account show `
  --name $STORAGE_ACCOUNT `
  --resource-group $RESOURCE_GROUP `
  --query id -o tsv

# Assign Blob Data Contributor role
az role assignment create `
  --assignee $IDENTITY_PRINCIPAL_ID `
  --role "Storage Blob Data Contributor" `
  --scope $STORAGE_ID

# Assign Queue Data Contributor role
az role assignment create `
  --assignee $IDENTITY_PRINCIPAL_ID `
  --role "Storage Queue Data Contributor" `
  --scope $STORAGE_ID

# Verify (wait 30-60 seconds for propagation)
az role assignment list --assignee $IDENTITY_PRINCIPAL_ID --output table
```

### Grant Container Registry Access

```powershell
# Get container registry resource ID
$REGISTRY_ID = az acr show `
  --name $CONTAINER_REGISTRY `
  --resource-group $RESOURCE_GROUP `
  --query id -o tsv

# Assign AcrPull role
az role assignment create `
  --assignee $IDENTITY_PRINCIPAL_ID `
  --role "AcrPull" `
  --scope $REGISTRY_ID
```

---

## Step 6: Create Container Apps Environment

```powershell
# Create the managed environment
az containerapp env create `
  --name $ENVIRONMENT_NAME `
  --resource-group $RESOURCE_GROUP `
  --location $REGION

# Verify
az containerapp env show `
  --name $ENVIRONMENT_NAME `
  --resource-group $RESOURCE_GROUP `
  --query "properties.provisioningState"
```

**Wait for `Succeeded` state before continuing.**

---

## Step 7A: Deploy with ARM Template (Recommended)

### Create ARM Template File

Create `arm-template.json`:

```json
{
  "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#",
  "contentVersion": "1.0.0.0",
  "parameters": {
    "subscriptionId": {
      "type": "string",
      "metadata": {
        "description": "Azure Subscription ID"
      }
    },
    "identityClientId": {
      "type": "string",
      "metadata": {
        "description": "Client ID of the managed identity (from Step 4)"
      }
    },
    "connectionString": {
      "type": "secureString",
      "metadata": {
        "description": "Storage account connection string"
      }
    },
    "webhookUrl": {
      "type": "string",
      "metadata": {
        "description": "Backend webhook URL (optional, leave empty to skip)"
      },
      "defaultValue": ""
    },
    "webhookSecret": {
      "type": "secureString",
      "metadata": {
        "description": "Webhook secret for HMAC verification (optional)"
      },
      "defaultValue": ""
    }
  },
  "resources": [
    {
      "type": "Microsoft.App/jobs",
      "apiVersion": "2024-03-01",
      "name": "video-processor-job",
      "location": "East US",
      "identity": {
        "type": "UserAssigned",
        "userAssignedIdentities": {
          "[concat('/subscriptions/', parameters('subscriptionId'), '/resourcegroups/mentlms-rg/providers/Microsoft.ManagedIdentity/userAssignedIdentities/video-processor-identity')]": {}
        }
      },
      "properties": {
        "environmentId": "[concat('/subscriptions/', parameters('subscriptionId'), '/resourceGroups/mentlms-rg/providers/Microsoft.App/managedEnvironments/video-processing-venv')]",
        "configuration": {
          "triggerType": "Event",
          "replicaTimeout": 7200,
          "replicaRetryLimit": 1,
          "secrets": [
            {
              "name": "queue-connection-string",
              "value": "[parameters('connectionString')]"
            },
            {
              "name": "webhook-secret",
              "value": "[parameters('webhookSecret')]"
            }
          ],
          "registries": [
            {
              "server": "mentlmsregistry-hmabheeydza2dacg.azurecr.io",
              "identity": "[concat('/subscriptions/', parameters('subscriptionId'), '/resourcegroups/mentlms-rg/providers/Microsoft.ManagedIdentity/userAssignedIdentities/video-processor-identity')]"
            }
          ],
          "eventTriggerConfig": {
            "parallelism": 1,
            "replicaCompletionCount": 1,
            "scale": {
              "minExecutions": 0,
              "maxExecutions": 10,
              "pollingInterval": 30,
              "rules": [
                {
                  "name": "queue-scaling",
                  "type": "azure-queue",
                  "metadata": {
                    "accountName": "mentlmsstorage",
                    "queueName": "video-jobs",
                    "queueLength": "1"
                  },
                  "auth": [
                    {
                      "secretRef": "queue-connection-string",
                      "triggerParameter": "connection"
                    }
                  ]
                }
              ]
            }
          }
        },
        "template": {
          "containers": [
            {
              "name": "video-processor-job",
              "image": "mentlmsregistry-hmabheeydza2dacg.azurecr.io/video-processor:latest",
              "resources": {
                "cpu": 2.0,
                "memory": "4Gi"
              },
              "env": [
                { "name": "AZURE_STORAGE_ACCOUNT", "value": "mentlmsstorage" },
                { "name": "AZURE_QUEUE_NAME", "value": "video-jobs" },
                { "name": "RAW_CONTAINER", "value": "raw-videos" },
                { "name": "PROCESSED_CONTAINER", "value": "processed-videos" },
                { "name": "AZURE_CLIENT_ID", "value": "[parameters('identityClientId')]" },
                { "name": "WEBHOOK_URL", "value": "[parameters('webhookUrl')]" },
                { "name": "WEBHOOK_SECRET", "secretRef": "webhook-secret" }
              ]
            }
          ]
        }
      }
    }
  ]
}
```

### Deploy Template

```powershell
# Get connection string
$CONN_STR = az storage account show-connection-string `
  --name $STORAGE_ACCOUNT `
  --resource-group $RESOURCE_GROUP `
  --query connectionString -o tsv

# (Optional) Set webhook variables if using webhooks
$WEBHOOK_URL = "https://your-backend.com/api/videos/webhook/"  # Your backend webhook URL
$WEBHOOK_SECRET = "your-shared-secret"  # Shared secret for HMAC verification

# Deploy
az deployment group create `
  --name "video-processor-deployment" `
  --resource-group $RESOURCE_GROUP `
  --template-file arm-template.json `
  --parameters `
    subscriptionId=$SUBSCRIPTION_ID `
    identityClientId=$IDENTITY_CLIENT_ID `
    connectionString=$CONN_STR `
    webhookUrl=$WEBHOOK_URL `
    webhookSecret=$WEBHOOK_SECRET

# Verify deployment
az containerapp job show `
  --name $JOB_NAME `
  --resource-group $RESOURCE_GROUP
```

---

## Step 7B: Deploy via Azure Portal (Alternative)

### Create Container App Job

1. Go to **Azure Portal** → **Container App Jobs**
2. Click **+ Create**

#### Basics
| Field | Value |
|-------|-------|
| Subscription | Your subscription |
| Resource group | `mentlms-rg` |
| Job name | `video-processor-job` |
| Region | `East US` |
| Environment | `video-processing-venv` |

#### Container
| Field | Value |
|-------|-------|
| Image source | Azure Container Registry |
| Registry | `mentlmsregistry` |
| Image | `video-processor` |
| Tag | `latest` |
| CPU cores | `2` |
| Memory | `4 Gi` |

#### Environment variables
| Name | Value |
|------|-------|
| `AZURE_STORAGE_ACCOUNT` | `mentlmsstorage` |
| `AZURE_QUEUE_NAME` | `video-jobs` |
| `RAW_CONTAINER` | `raw-videos` |
| `PROCESSED_CONTAINER` | `processed-videos` |
| `AZURE_CLIENT_ID` | *(from Step 4)* |

#### Trigger
| Field | Value |
|-------|-------|
| Trigger type | `Event driven` |
| Replica timeout | `7200` |
| Parallelism | `1` |
| Replica completion count | `1` |
| Retry limit | `1` |

#### Scaling
| Field | Value |
|-------|-------|
| Min executions | `0` |
| Max executions | `10` |

Click **+ Add** to add scale rule:
- **Rule name**: `queue-scaling`
- **Type**: `azure-queue`
- **Metadata**:
  - `accountName`: `mentlmsstorage`
  - `queueName`: `video-jobs`
  - `queueLength`: `1`

#### Identity
1. **User assigned**: Click **+ Add**
2. Select `video-processor-identity`

#### Review + Create
Click **Create**

---

## Step 8: Test the Deployment

### Upload Test Video

```powershell
# Create a test video (or use an existing one)
# For testing, you can use a small sample video

# Upload to raw-videos container
$VIDEO_PATH = "C:\path\to\test-video.mp4"
az storage blob upload `
  --account-name $STORAGE_ACCOUNT `
  --container-name raw-videos `
  --name input.mp4 `
  --file $VIDEO_PATH
```

### Send Queue Message

```powershell
# Create job message
$MESSAGE = @{
    jobId = "test-001"
    inputBlob = "input.mp4"
    outputPrefix = "output/test-001"
} | ConvertTo-Json -Compress

# Base64 encode (required for queue messages)
$BYTES = [System.Text.Encoding]::UTF8.GetBytes($MESSAGE)
$BASE64 = [Convert]::ToBase64String($BYTES)

# Send to queue
az storage message put `
  --account-name $STORAGE_ACCOUNT `
  --queue-name video-jobs `
  --content $BASE64

# Verify message in queue
az storage message peek `
  --account-name $STORAGE_ACCOUNT `
  --queue-name video-jobs
```

### Monitor Job Execution

```powershell
# Watch execution history
az containerapp job execution list `
  --name $JOB_NAME `
  --resource-group $RESOURCE_GROUP `
  --output table

# Get latest execution logs
$LATEST_EXECUTION = az containerapp job execution list `
  --name $JOB_NAME `
  --resource-group $RESOURCE_GROUP `
  --query "[0].name" -o tsv

az containerapp job execution logs show `
  --name $JOB_NAME `
  --resource-group $RESOURCE_GROUP `
  --job-execution-name $LATEST_EXECUTION
```

### Verify Output

```powershell
# List processed outputs
az storage blob list `
  --account-name $STORAGE_ACCOUNT `
  --container-name processed-videos `
  --output table

# Check if _SUCCESS marker exists (indicates job completed)
az storage blob exists `
  --account-name $STORAGE_ACCOUNT `
  --container-name processed-videos `
  --name "output/test-001/cmaf/_SUCCESS"
```

---

## Scaling Configuration

### Increase Concurrent Jobs

```powershell
# Allow up to 20 parallel executions
az containerapp job update `
  --name $JOB_NAME `
  --resource-group $RESOURCE_GROUP `
  --max-executions 20
```

### Adjust Scale Rule Sensitivity

Lower threshold to start jobs faster:

```powershell
# Trigger job when 1 message in queue (default)
# Or wait for batches (example: 5 messages):
# Requires re-deployment with updated KEDA rule
```

### Resource Sizing

| Workload | CPU | Memory | Cost/month |
|----------|-----|--------|-----------|
| Light (<30min) | 1 | 2Gi | ~$10 |
| Standard (<2hr) | 2 | 4Gi | ~$30 |
| Heavy (>2hr) | 4 | 8Gi | ~$80 |

---

## Cost Optimization

```powershell
# Monitor cost with these settings:
# - Min executions: 0 (auto-scale to zero when idle)
# - Max executions: 5 (limit concurrent jobs)
# - CPU: 2 cores (good balance)
# - Memory: 4Gi (sufficient for most videos)

# Estimated monthly costs:
# 100 videos @ 2hr each = ~$150-200 + storage
```

---

## Production Checklist

- [ ] Managed identity created with correct client ID
- [ ] RBAC roles assigned (Blob Data Contributor, Queue Data Contributor, AcrPull)
- [ ] Container image pushed to registry
- [ ] Storage containers created (raw-videos, processed-videos)
- [ ] Queue created (video-jobs)
- [ ] Container Apps environment created
- [ ] Container App Job deployed via ARM template
- [ ] Test job executed successfully
- [ ] Processed output verified in blob storage
- [ ] _SUCCESS marker present in output folder
- [ ] Resource limits appropriate for workload
- [ ] Cost budgets configured in Azure
- [ ] Monitoring/alerts configured
- [ ] Backup strategy for important videos documented

---

## Next Steps

1. **Backend Integration**: See [backend-integration.md](backend-integration.md) to integrate with your Django/Flask app
2. **Webhook Setup**: Configure webhook notifications in [backend-integration.md](backend-integration.md#webhook-notifications)
3. **Monitoring**: Set up Application Insights and alerts
4. **Production Deploy**: Use this guide with production subscriptions and storage accounts
5. **Scale Up**: Adjust max executions and resource limits based on video volume
