variable "location" {
  description = "Azure region to deploy into."
  type        = string
  default     = "swedencentral"
}

variable "prefix" {
  description = "Short lowercase prefix used in resource names."
  type        = string
  default     = "group8"

  validation {
    condition     = can(regex("^[a-z0-9]{1,10}$", var.prefix))
    error_message = "prefix must be 1-10 lowercase letters or digits."
  }
}

variable "tags" {
  description = "Tags applied to all resources."
  type        = map(string)
  default = {
    course     = "CLCO"
    group      = "group8"
    managed_by = "terraform"
  }
}
