# 0003 Docker runner on a VM, behind a Runner interface

Status: accepted (2026-12-08)

**Context.** Small team, so scale is not a concern yet. Runs need isolation and pinned dbt versions.

**Decision.** Run each dbt invocation in its own Docker container on the VM. Hide this behind the `Runner` protocol.

**Consequences.** Simple to operate and to reason about. The API needs access to the Docker socket (security trade-off documented in [Prod (VM)](../infrastructure/prod-vm.md)). Scaling out later means writing another `Runner`, not changing the API.
