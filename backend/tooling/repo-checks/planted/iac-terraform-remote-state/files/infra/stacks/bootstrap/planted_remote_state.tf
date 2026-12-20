data "terraform_remote_state" "foundation" {
  backend = "s3"

  config = {
    bucket = "some-state-bucket"
    key    = "dev/foundation.tfstate"
    region = "us-east-1"
  }
}

output "planted_foundation_outputs" {
  value = data.terraform_remote_state.foundation.outputs
}
