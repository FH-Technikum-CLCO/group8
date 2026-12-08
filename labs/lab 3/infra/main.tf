terraform {
  required_version = ">= 1.6"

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

  # Same remote-state storage as before. Resource group, storage account and
  # container come from -backend-config in the workflow (GitHub secrets).
  # Lab 3 gets its own state key so it never touches earlier labs' state.
  backend "azurerm" {
    key              = "lab3-ev-chargers.tfstate"
    use_azuread_auth = true
  }
}

# Subscription comes from ARM_SUBSCRIPTION_ID (pipeline variable, or export locally).
provider "azurerm" {
  features {}
}

resource "random_string" "suffix" {
  length  = 5
  upper   = false
  special = false
}

locals {
  name = "group8-ev-${random_string.suffix.result}"
  tags = {
    project = "campus-ev-dashboard"
    lab     = "lab3"
    team    = "group8"
  }
}

resource "azurerm_resource_group" "rg" {
  name     = "rg-group8-lab3"
  location = var.location
  tags     = local.tags
}

# --- Storage: Table Storage for charger status events ----------------------

resource "azurerm_storage_account" "data" {
  name                     = "group8ev${random_string.suffix.result}"
  resource_group_name      = azurerm_resource_group.rg.name
  location                 = azurerm_resource_group.rg.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
  min_tls_version          = "TLS1_2"
  tags                     = local.tags
}

# The table itself is created by the app at startup (create_table_if_not_exists),
# so the pipeline identity never needs data-plane rights on this account.

# --- Compute: App Service (Linux, Python) ----------------------------------

resource "azurerm_service_plan" "plan" {
  name                = "asp-${local.name}"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  os_type             = "Linux"
  sku_name            = var.app_service_sku
  tags                = local.tags
}

resource "azurerm_linux_web_app" "app" {
  name                = "app-${local.name}"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  service_plan_id     = azurerm_service_plan.plan.id
  https_only          = true
  tags                = local.tags

  identity {
    type = "SystemAssigned"
  }

  site_config {
    always_on        = var.app_service_sku == "F1" ? false : true
    app_command_line = "gunicorn --bind=0.0.0.0 --timeout 600 app:app"

    application_stack {
      python_version = "3.12"
    }
  }

  app_settings = merge(
    {
      SCM_DO_BUILD_DURING_DEPLOYMENT = "true"
      TABLE_ENDPOINT                 = azurerm_storage_account.data.primary_table_endpoint
      TABLE_NAME                     = var.table_name
    },
    # Fallback when the pipeline cannot create role assignments (see README).
    var.use_managed_identity ? {} : {
      AZURE_STORAGE_CONNECTION_STRING = azurerm_storage_account.data.primary_connection_string
    }
  )
}

# --- App permissions: web app identity -> Table data ----------------------
# Needs the deploying identity to be allowed to write role assignments
# (Owner, User Access Administrator or Role Based Access Control Administrator).

resource "azurerm_role_assignment" "app_tables" {
  count                = var.use_managed_identity ? 1 : 0
  scope                = azurerm_storage_account.data.id
  role_definition_name = "Storage Table Data Contributor"
  principal_id         = azurerm_linux_web_app.app.identity[0].principal_id
}
