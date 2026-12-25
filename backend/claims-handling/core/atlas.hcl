# Atlas writes the migrations and checks them; it never applies them. It needs a
# TCP connection, and the cluster has only the Data API (ADR 0005), so
# capstone_platform.migrations applies them instead.

variable "migrations" {
  type        = string
  default     = "src/claims_handling/adapters/postgres/migrations"
  description = "The migration folder; the drift gate points it at a copy, the planted fixtures at their own."
}

variable "dev_url" {
  type        = string
  default     = getenv("ATLAS_DEV_URL")
  description = "A throwaway Postgres; scripts/atlas_dev.sh sets the pinned image."
}

variable "allow_data_dependent" {
  type        = bool
  default     = false
  description = "Only warn about data-dependent changes; scripts/lint_newest_migration.sh sets it for one shipped migration."
}

env "local" {
  src = "file://src/claims_handling/adapters/postgres/schema.sql"
  dev = var.dev_url

  migration {
    dir = "file://${var.migrations}"
  }

  lint {
    destructive {
      error = true
    }
    # Changes that may fail on existing rows: a NOT NULL column without a default, for one.
    data_depend {
      error = !var.allow_data_dependent
    }
  }
}
