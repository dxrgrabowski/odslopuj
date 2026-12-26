# ADR-0001: Consolidate Four Service Repositories into a Monorepo

- **Status:** Proposed
- **Date:** 2026-12-26
- **Deciders:** Engineering leads of the affected services (to be confirmed)
- **Draft note:** AI-assisted draft. Review and adjust before adoption.

## Context

Our system is developed in four separate service repositories. Services communicate through API contracts that are defined and versioned independently in each repository.

Pain points today:

- **Contract changes are expensive.** A change to an API contract takes **three PRs on average**: typically one for the provider, one or more for consumers, and often a follow-up to align versions or fix integration issues.
- **Coordination overhead.** PRs must be merged and released in a specific order, which causes waiting, temporary incompatibilities, and drift between contract versions.
- **Integration problems surface late.** Breaking changes are often found only after merge, when a consumer repository updates its dependency.
- **Duplicated tooling.** CI configuration, linting, and dependency management are maintained four times.

Constraint: **CI must build and test only the services affected by a change.** Moving to a monorepo must not mean running every build on every commit.

## Decision

We will merge the four service repositories into a single monorepo, preserving history for each service.

1. **Layout**
   - `services/<service-name>/` for each service
   - `contracts/` for shared API definitions (e.g. OpenAPI/Protobuf), owned by the provider but visible to all
   - `tools/` and `.ci/` for shared build and CI tooling
2. **Atomic contract changes.** A contract change and all affected provider and consumer updates land in **one PR**, target: one PR per change instead of three.
3. **Affected-only CI.** The pipeline determines changed paths and builds the dependency graph to run only impacted services:
   - Use a build tool with dependency-graph awareness (e.g. Nx, Bazel, Pants, or Turborepo; final choice to be made in a spike) or path-based pipeline triggers as a minimum.
   - A change in `contracts/` triggers the provider and every declared consumer of that contract.
   - A change in shared tooling or root configuration triggers a full build.
   - Each service declares its dependencies explicitly so the graph is accurate.
4. **Ownership.** `CODEOWNERS` maps each directory to its owning team, so reviews are still routed to the right people.
5. **Independent deployability.** Services keep their own build artifacts, versions, and deployment pipelines. Merging repositories does not couple release cycles.
6. **Migration.** Import each repository with history (e.g. `git subtree` or `git filter-repo`), migrate one service at a time, then archive the old repositories as read-only.

## Consequences

### Positive

- Contract changes ship in a single, atomically reviewed PR, reducing PR count from ~3 to ~1.
- Breaking changes are detected in the same PR via consumer builds and contract tests.
- One CI, lint, and dependency configuration to maintain.
- Easier cross-service refactoring and code discovery.

### Negative / Risks

- **CI complexity.** Affected-only builds require a correct dependency graph. Mitigation: explicit dependency declarations, plus a scheduled full build to catch graph errors.
- **Repository growth.** Clone and tooling performance can degrade over time. Mitigation: shallow/partial clones, sparse checkout, build caching.
- **Shared main branch.** A broken main affects all teams. Mitigation: required checks, merge queue, fast revert policy.
- **Access control.** Everyone gets read access to all services. Mitigation: confirm this is acceptable under client contracts and internal policy before migration; use `CODEOWNERS` for write control.
- **Migration cost.** Short-term disruption to open PRs, links, and pipelines.
- **Cultural shift.** Teams need conventions for commit scope, review, and release tagging.

## Alternatives Considered

1. **Keep separate repositories, add a shared contracts repository.** Reduces version drift but still requires multiple PRs per change.
2. **Keep separate repositories, automate dependency-update PRs.** Lowers manual effort but not the number of PRs or the coordination delay.
3. **Git submodules.** Adds complexity and does not enable atomic changes.

## Success Metrics

- Average PRs per contract change: from ~3 to ≤1.2 within three months of migration.
- Median CI duration for a single-service change does not exceed the current per-repository median.
- Share of CI runs that build all services: below 10% (excluding scheduled full builds).
- Cross-service breaking changes detected pre-merge: trending toward 100%.

## Open Questions

- Which build tool will compute the affected graph (spike required)?
- Do any client contracts or NDAs restrict co-locating the services' source code?
- What is the cutover plan for in-flight PRs and release branches?
- How will shared secrets and per-service deployment permissions be separated in CI?
