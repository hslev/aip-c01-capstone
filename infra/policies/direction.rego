# IaC direction rules (#37), run by tflint-ruleset-opa on every stack and
# module. An issue `deny_<x>` is reported as `opa_deny_<x>`.
#
# tflint --recursive runs from infra/, so file names look like
# `stacks/<stack>/<file>.tf` or `modules/<module>/<file>.tf`.
package tflint

import rego.v1

context_stacks := {"claims-handling", "portfolio-analytics"}

context_contracts := {sprintf("%s-contract", [c]) | some c in context_stacks}

# Rule module-call-in-module: stacks call modules; modules never do.
deny_module_call_in_module contains issue if {
	some call in terraform.module_calls({"source": "string"}, {})
	startswith(call.decl_range.filename, "modules/")
	issue := tflint.issue("Modules must not call modules; compose them in the stack instead (#37)", call.decl_range)
}

# Rule terraform-remote-state: stacks read each other only through SSM-backed
# `<stack>-contract` modules.
deny_terraform_remote_state contains issue if {
	some ds in terraform.data_sources("terraform_remote_state", {}, {})
	issue := tflint.issue("No terraform_remote_state: read the producer's <stack>-contract module instead (#37)", ds.decl_range)
}

# Rule context-reads-non-foundation-contract: a context stack consumes only
# foundation-contract.
deny_context_reads_non_foundation_contract contains issue if {
	some call in terraform.module_calls({"source": "string"}, {})
	stack_of(call.decl_range.filename) in context_stacks
	contract := module_name(call.config.source.value)
	endswith(contract, "-contract")
	contract != "foundation-contract"
	issue := tflint.issue(sprintf("Context stacks read only foundation-contract, not %s (#37)", [contract]), call.config.source.range)
}

# Rule context-contract-outside-web: only the web stack reads a context's contract.
deny_context_contract_outside_web contains issue if {
	some call in terraform.module_calls({"source": "string"}, {})
	contract := module_name(call.config.source.value)
	contract in context_contracts
	stack_of(call.decl_range.filename) != "web"
	issue := tflint.issue(sprintf("Only the web stack may read %s (#37)", [contract]), call.config.source.range)
}

# Rule dev-tools-contract-outside-web: only the web stack reads what may exist only in
# dev. Any other stack that did would stop working in prod.
deny_dev_tools_contract_outside_web contains issue if {
	some call in terraform.module_calls({"source": "string"}, {})
	module_name(call.config.source.value) == "dev-tools-contract"
	stack_of(call.decl_range.filename) != "web"
	issue := tflint.issue("Only the web stack may read dev-tools-contract (#145)", call.config.source.range)
}

# Rule role-inline-policy-block: an inline role policy is its own
# aws_iam_role_policy. The IAM gate (#61) skips aws_iam_role's inline_policy,
# which a plan fills with the deployed text, so a block there goes unchecked.
deny_role_inline_policy_block contains issue if {
	some role in terraform.resources("aws_iam_role", {"inline_policy": {}}, {})
	some block in role.config.inline_policy
	issue := tflint.issue("Write inline role policies as aws_iam_role_policy, not an inline_policy block: the IAM gate can't see the block (#61)", block.decl_range)
}

stack_of(filename) := name if {
	parts := split(filename, "/")
	parts[0] == "stacks"
	name := parts[1]
}

stack_of(filename) := "" if not startswith(filename, "stacks/")

# Last path segment of a module source, e.g. ../../modules/foo-contract -> foo-contract.
module_name(source) := name if {
	parts := split(trim_suffix(source, "/"), "/")
	name := parts[count(parts) - 1]
}
