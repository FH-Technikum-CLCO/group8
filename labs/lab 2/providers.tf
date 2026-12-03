terraform {
  required_version = ">= 1.5.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Remote state so the pipeline remembers what it deployed between runs.
  # Values are passed in at `terraform init` time (see the workflow / README).
  backend "azurerm" {}
}

# Credentials come from ARM_CLIENT_ID, ARM_CLIENT_SECRET, ARM_TENANT_ID and
# ARM_SUBSCRIPTION_ID environment variables (locally: `az login` is enough).
provider "azurerm" {
  features {}
}
