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
