plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

# Azure-specific checks (invalid regions, SKUs, names, ...)
plugin "azurerm" {
  enabled = true
  version = "0.33.0"
  source  = "github.com/terraform-linters/tflint-ruleset-azurerm"
}

# Lab resources are torn down with the pipeline's `destroy` run after each demo,
# and prevent_destroy would block that. Data protection isn't needed here.
rule "azurerm_resources_missing_prevent_destroy" {
  enabled = false
}
