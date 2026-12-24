# Atlas writes the migrations and checks them; it never applies them. It needs a
# TCP connection, and the cluster has only the Data API (ADR 0005), so
# capstone_platform.migrations applies them instead.

variable "migrations" {
  type        = string
  default     = "src/claims_handling/adapters/postgres/migrations"
  description = "The migration folder; the drift gate points it at a copy."
}

variable "dev_url" {
  type        = string
  default     = getenv("ATLAS_DEV_URL")
  description = "A throwaway Postgres; scripts/atlas.sh sets the pinned image."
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
  }
}
