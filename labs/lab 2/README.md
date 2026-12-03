# Lab 2 – Deploy an Azure service with Terraform (via a pipeline)

Deploys an **Azure Storage Account** (with a private `data` blob container) into its own
resource group, using Terraform. A GitHub Actions pipeline lints, plans and deploys it.
No Azure login is needed on your laptop: GitHub authenticates to Azure itself via OIDC.

## What gets created

| Resource | Name |
|---|---|
| Resource group | `rg-group8-lab2` |
| Storage account | `stgroup8<random6>` (Standard, LRS, TLS 1.2, no public blobs) |
| Blob container | `data` (private) |

Region: `swedencentral`. The random suffix keeps the storage account name globally unique.

## Files

- `providers.tf` – Terraform/provider versions and the `azurerm` remote state backend
- `variables.tf` – region, name prefix, tags
- `storage.tf` – resource group, storage account, container
- `outputs.tf` – resource names and blob endpoint
- `.tflint.hcl` – lint rules (recommended + Azure rule set)
- `../../.github/workflows/lab2-terraform.yml` – the pipeline

## Workflow

1. Create a branch, make changes, run the [local checks](#local-checks-before-pushing), push.
2. Open a pull request into `main` → the pipeline runs **lint + plan** (no changes in Azure).
3. Review the plan in the run's log.
4. Merge → the pipeline runs **apply** and deploys.
5. After the demo: Actions tab → run the workflow manually with **destroy** to avoid costs.

| Trigger | Steps |
|---|---|
| Pull request touching `labs/lab 2/` | secrets check → `fmt` check → TFLint → `init` → `validate` → **plan** |
| Push / merge to `main` | same checks → plan → **apply** |
| Manual run, `destroy` | **destroy** all lab resources |

## Local checks before pushing

Run from `labs/lab 2/`. None of these need an Azure login.

```bash
terraform fmt -recursive        # fix formatting
terraform init -backend=false   # download providers without touching Azure
terraform validate              # check syntax and references
```

Linting (TFLint) runs in the pipeline on every pull request.

## One-time setup (Azure portal + GitHub)

### Terraform state storage

Terraform keeps a state file recording what it has deployed. It lives in an existing
storage account, created once in the portal:

| | |
|---|---|
| Resource group | `rg-tf-state` |
| Storage account | `tfstatejozwik71305` |
| Container | an existing private container in that account |
| State file (blob) | `lab2.terraform.tfstate` – created automatically on the first run |

### Azure identity for GitHub (OIDC – no client secret)

The app registration / managed identity connected to this repo in the Azure portal needs:

- **Federated credentials** for
  - `repo:FH-Technikum-CLCO/group8:ref:refs/heads/main` (merges and manual runs)
  - `repo:FH-Technikum-CLCO/group8:pull_request` (pull request plans)
- Role **Contributor** on the subscription, to create the lab resources.
- Role **Storage Blob Data Contributor** on `tfstatejozwik71305`
  (storage account → Access control (IAM) → Add role assignment), to read/write state.

### GitHub variables and secrets

Settings → Secrets and variables → Actions.

**Variables** tab (IDs aren't sensitive with OIDC):

| Variable | Value |
|---|---|
| `AZURE_CLIENT_ID` | client ID of the app registration / managed identity |
| `AZURE_TENANT_ID` | tenant ID |
| `AZURE_SUBSCRIPTION_ID` | subscription ID |

**Secrets** tab:

| Secret | Value |
|---|---|
| `TF_STATE_RESOURCE_GROUP` | `rg-tf-state` |
| `TF_STATE_STORAGE_ACCOUNT` | `tfstatejozwik71305` |
| `TF_STATE_CONTAINER` | name of the state container |

The pipeline's first step fails with a clear message if any of these is missing.
