# One-time platform administrator activation

Review and validate the proposed Terraform policy and run a plan with an authorized administrator. Do not apply until IAM/security approves the bounded role and its scope. Do not assign the factory role to developer devices. The central role can only create IAM roles under reserved path /ua/factory/des/ with the mandatory permissions boundary; it cannot deploy services directly. Protect this path from unmanaged roles, and never grant permission to alter the boundary or role trust to developers.

Activation prerequisites:
1. The workflow factory-des.yml must exist on the default branch for GitHub workflow_dispatch. Promote reviewed workflow to the default branch; the CLI requests ref develop. Protect develop against unreviewed changes and restrict FACTORY_DES environment deployment branches to develop.
2. Configure environment FACTORY_DES with FACTORY_DES_ROLE and FACTORY_SERVICE_BOUNDARY_ARN outputs. Add FACTORY_METADATA_TOKEN as a central secret with private-repo metadata read access only (or adapt to institutional GitHub App); never distribute it to developers. Developers must have permission to dispatch Actions and create private institutional repos/set their variables. A future portal/API will mediate those GitHub operations.
3. Run the administrator-reviewed bootstrap and test the factory with a synthetic new service. Set repository variable FACTORY_DES_READY=true only after prerequisites are configured. The CLI checks readiness before generating or creating any repo. No role or policy has been applied by this change.
4. Existing local-bootstrap roles are outside the reserved path. Do not migrate them automatically. Use the admin fallback for an already-started local bootstrap.
