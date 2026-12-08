variable "location" {
  description = "Azure region. Must be allowed by the Azure for Students policy of the subscription."
  type        = string
  default     = "swedencentral"
}

variable "app_service_sku" {
  description = "App Service plan tier. B1 is reliable for demos; F1 is free but sleeps and has quotas."
  type        = string
  default     = "B1"

  validation {
    condition     = contains(["F1", "B1"], var.app_service_sku)
    error_message = "Use F1 or B1 with Azure for Students."
  }
}

variable "table_name" {
  description = "Table Storage table for charger status events."
  type        = string
  default     = "chargerevents"
}

variable "use_managed_identity" {
  description = "true: web app reads tables with its managed identity (needs role-assignment rights). false: connection string in app settings."
  type        = bool
  default     = true
}
