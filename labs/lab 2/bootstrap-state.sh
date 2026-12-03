#!/usr/bin/env bash
# One-time setup: creates the storage account that holds Terraform state.
# Run this once after `az login`. It prints the values to add as GitHub secrets.
set -euo pipefail

LOCATION="${LOCATION:-swedencentral}"
RG="rg-group8-tfstate"
SA="group8tfstate$RANDOM"   # must be globally unique
CONTAINER="tfstate"

az group create --name "$RG" --location "$LOCATION" -o none
az storage account create --name "$SA" --resource-group "$RG" --location "$LOCATION" \
  --sku Standard_LRS --min-tls-version TLS1_2 --allow-blob-public-access false -o none
az storage container create --name "$CONTAINER" --account-name "$SA" --auth-mode login -o none

echo
echo "Add these as GitHub repository secrets:"
echo "  TF_STATE_RESOURCE_GROUP = $RG"
echo "  TF_STATE_STORAGE_ACCOUNT = $SA"
echo "  TF_STATE_CONTAINER = $CONTAINER"
