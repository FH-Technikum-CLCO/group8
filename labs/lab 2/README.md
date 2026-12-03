# Lab 2 – Deploy an Azure service with Terraform (via a pipeline)

Deploys an **Azure Storage Account** (with a private `data` blob container) into its own
resource group, using Terraform. A GitHub Actions pipeline runs the deployment.

## What gets created

| Resource | Name |
|---|---|
| Resource group | `rg-group8-lab2` |
| Storage account | `stgroup8<random6>` (Standard, LRS, TLS 1.2, no public blobs) |
| Blob container | `data` (private) |

Terraform state is kept in a separate storage account (remote backend), so every
pipeline run knows what is already deployed.

## Files

- `providers.tf` – Terraform/provider versions and the `azurerm` remote backend
- `variables.tf` – location, name prefix, tags
- `storage.tf` – resource group, storage account, container
- `outputs.tf` – names and blob endpoint
- `bootstrap-state.sh` – one-time script that creates the state storage account
- `../../.github/workflows/lab2-terraform.yml` – the pipeline

## Pipeline

| Trigger | What happens |
|---|---|
| Pull request touching `labs/lab 2/` | fmt check → init → validate → **plan** (no changes made) |
| Push / merge to `main` | fmt → init → validate → plan → **apply** |
| Manual run (Actions tab), `destroy` | **destroy** everything – do this after the demo to avoid costs |

## One-time setup

1. **Log in and create the state backend**
   ```bash
   az login
   ./bootstrap-state.sh
   ```
2. **Azure login for the pipeline (OIDC – no secret stored)**
   The app registration / managed identity was connected to this repo in the Azure
   portal with a **federated credential**. It needs:
   - Federated credentials for subject `repo:FH-Technikum-CLCO/group8:ref:refs/heads/main`
     (push + manual runs) and `repo:FH-Technikum-CLCO/group8:pull_request` (PR plans).
   - Role **Contributor** on the subscription (to create resources).
   - Role **Storage Blob Data Contributor** on the state storage account:
     ```bash
     az role assignment create --assignee <CLIENT_ID> --role "Storage Blob Data Contributor" \
       --scope $(az storage account show -n <TF_STATE_STORAGE_ACCOUNT> --query id -o tsv)
     ```
3. **GitHub secrets** (Settings → Secrets and variables → Actions):

   | Secret | Value |
   |---|---|
   | `AZURE_CLIENT_ID` | client ID of the app registration / managed identity |
   | `AZURE_TENANT_ID` | tenant ID |
   | `AZURE_SUBSCRIPTION_ID` | subscription ID |
   | `TF_STATE_RESOURCE_GROUP` | printed by the bootstrap script |
   | `TF_STATE_STORAGE_ACCOUNT` | printed by the bootstrap script |
   | `TF_STATE_CONTAINER` | `tfstate` |

4. Push to `main`, then watch the run in the **Actions** tab.

## Running locally (optional)

```bash
az login
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
terraform init \
  -backend-config="resource_group_name=rg-group8-tfstate" \
  -backend-config="storage_account_name=<TF_STATE_STORAGE_ACCOUNT>" \
  -backend-config="container_name=tfstate" \
  -backend-config="key=lab2.terraform.tfstate"
terraform plan
```
