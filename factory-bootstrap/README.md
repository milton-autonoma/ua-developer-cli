# One-time platform administrator activation

Review and validate the proposed Terraform policy and run a plan with an authorized administrator. Do not apply until IAM/security approves the bounded role and its scope. Do not assign the factory role to developer devices. The central role can only create IAM roles under reserved path /ua/factory/des/ with the mandatory permissions boundary; it cannot deploy services directly. Protect this path from unmanaged roles, and never grant permission to alter the boundary or role trust to developers.

Activation prerequisites:
1. The workflow factory-des.yml must exist on the default branch for GitHub workflow_dispatch. Promote reviewed workflow to the default branch; the CLI requests ref develop. Protect develop against unreviewed changes and restrict FACTORY_DES environment deployment branches to develop.
2. Configure environment FACTORY_DES with FACTORY_DES_ROLE and FACTORY_SERVICE_BOUNDARY_ARN outputs. Add FACTORY_METADATA_TOKEN as a central secret with private-repo metadata read access only (or adapt to institutional GitHub App); never distribute it to developers. Developers must have permission to dispatch Actions and create private institutional repos/set their variables. A future portal/API will mediate those GitHub operations.
3. Run the administrator-reviewed bootstrap and test the factory with a synthetic new service. Set repository variable FACTORY_DES_READY=true only after prerequisites are configured. The CLI checks readiness before generating or creating any repo. No role or policy has been applied by this change.
4. Existing local-bootstrap roles are outside the reserved path. Do not migrate them automatically. Use the admin fallback for an already-started local bootstrap.

## Remote retirement (0.3.3)
The central Factory must be private. The retirement role (retirement.tf) is opt-in: enable_retirement_role=false by default. Obtain cloud-security review before planning/applying with enable_retirement_role=true. The proposed IAM policy requires AWS integration certification; no live deletion has been tested.

Protect FACTORY_RETIRE_DES with required reviewers (prevent self-review), develop-only deployment branches, and a restricted central GitHub App/token allowed to read/manage generated repositories and their Actions/variables and archive; grant delete permission only if permanent deletion is approved. Configure FACTORY_RETIRE_DES_ROLE from Terraform and FACTORY_RETIRE_TOKEN as an environment secret. Make factory-retire-des.yml available on the default branch after review. Set FACTORY_RETIRE_DES_READY=true only after these controls and the role are verified. If required reviewers cannot be enforced on the GitHub plan, do not enable remote retirement. Never grant retirement permissions to the provisioning role or developer workstations. Existing locally bootstrapped roles are excluded.

The private-repository and protected-branch requirements also apply to FACTORY_DES. Developers use only Git, Python, gh; only the central runner uses AWS and Terraform.



## Python-only client (0.3.4)

Review and register factory-create-des.yml on the default branch. Protect FACTORY_DES and the
develop branch; central GitHub creation requires a dedicated, admin-controlled token/app
(FACTORY_CREATE_TOKEN) with repo creation, workflow/content writes, variable configuration and
collaborator invitation permissions in the configured owner. It must not be exposed to developer
workstations. In the personal-account MVP the token must be authorized to create repositories under
milton-autonoma; the institutional target is an organization and GitHub App.
Set FACTORY_CREATE_DES_READY=true only after central credentials, protected environments, IAM role
and a private repository are verified. FACTORY_DES_READY must also be true for deployment.
Configure a GitHub App for the developer device flow (user token, Actions write and necessary read
permissions to the private central Factory; no AWS or central repo administration privileges).
Users must be authorized to dispatch the workflow. The user access token is not the creation token.
The runner grants the requesting actor write access only to the newly created service repository.
This workflow refuses nonempty repositories, even when marked managed, and does not overwrite code.
A failed request after the initial push requires administrator inspection; no silent force push.
