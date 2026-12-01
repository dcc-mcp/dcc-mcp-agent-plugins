# ADR 0003: Agent Plugins owns public Skills

- Status: Accepted
- Date: 2026-09-04
- Supersedes: [ADR 0002](0002-skill-sync-direction.md)

## Context

The four authored public Agent Skills have independent versions, manifests,
tests, and publication channels in this repository. Keeping authoring copies in
`dcc-mcp-core` made ownership ambiguous and required a reverse copy workflow.
That workflow also prevented Core from removing compatibility mirrors after the
distribution repository became self-sufficient.

## Decision

`dcc-mcp-agent-plugins` is the sole source of truth for:

- `dcc-mcp`
- `dcc-mcp-creator`
- `dcc-mcp-skills-creator`
- `dcc-cua`

All instruction bodies, helpers, tests, versions, vendor manifests, archives,
and publication workflows for those Skills are maintained here. Changes land
here and publish from the validated `main` commit. The repository no longer
copies Skill bodies from Core or pins a Core commit for that purpose.

`dcc-model-quality` has a different authoring boundary. Its workflow body,
references, and portable OBJ auditor are maintained in `dcc-mcp/dcc-cua`. This
repository vendors those bytes only from an exact commit already merged to the
official upstream `main`. It owns the published suite-version and `MIT-0`
license projections, Codex interface metadata, hash manifest, tests, packaging,
and channel publication. Updates fail closed unless the pinned commit and every
copied byte match the recorded upstream hashes, and every non-identical field is
recorded as an explicit projection.

Core remains authoritative for runtime code, schemas, CLI behavior, the
released product catalog, and Core-owned/runtime Skills. Product discovery may
still validate against an exact released Core catalog and CLI; that read-only
compatibility check does not transfer Skill ownership back to Core.
The existing Core-owned HTTP signed installation feed remains the publication
directory for installable products and components. Skill distribution and this
vendored workflow do not create a second directory or rewrite that feed.

## Consequences

- Public Skill changes have one owner and one review path.
- Upstream-authored Skills have one pinned source commit and a verifiable
  downstream projection, without maintaining a second editable body.
- Core can remove the four compatibility mirrors without breaking a sync job.
- Runtime or schema changes that require guidance updates need coordinated PRs
  in both repositories, with each repository reviewing its own contract.
- Product discovery and release validation continue to pin released Core
  artifacts independently from Skill authoring.
