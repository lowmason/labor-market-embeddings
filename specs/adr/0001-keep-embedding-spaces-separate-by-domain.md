# 0001. Keep embedding spaces separate by domain

| Status | Date | Decider | Scope |
| --- | --- | --- | --- |
| Accepted | 2026-11-30 | Project owner | Model artifacts and their consumers in this repository |

## Context

The owner requested one repository and specified “Separate embeddings for industries, occupations,
and places.” Relatedness and economic features apply to all three domains. An establishment
description should retrieve industries, and a description of job duties should retrieve occupations.
Every requested comparison has a target domain. [Project scope][scope]

Some observations connect two domains. For example, a staffing table can describe an industry by
the occupations it employs, or an occupation by the industries employing it. Either distribution
can inform a within-domain comparison when its evidence role permits that use.
[Staffing products][staffing] · [Evidence roles][roles]

## Decision

Scope every embedding space to a single domain. Interpret a vector comparison within the domain
and artifact version that produced the vectors. A text query uses the retrieval space for its
target code system.

## Consequences

Each domain can choose the dimensions, distance and model suited to its use. A new occupation
release can be evaluated and published independently of the place and industry releases. Codebook
readers, training components and export formats can still be shared.

Consumers must track the domain and version of each artifact they use. An application that needs
occupations associated with an industry would need an explicit relationship, such as staffing
shares. A retrieval check can exercise this boundary by making both code indexes available,
requesting SOC candidates and verifying that every result is a detailed occupation.

## Alternatives considered

- **One joint space.** A single nearest-neighbor index could search across kinds of entity.
  Making the resulting order meaningful would require a cross-domain relevance criterion. The
  eight agreed uses each have a single target domain.
- **Separate spaces with required alignment maps.** A learned map could translate a point from
  one domain into another while retaining domain-specific models. Each supported direction would
  need validation and compatible releases at both ends. The current uses provide no test of such
  a translation.

## Trade-offs and reversibility

Independent releases cost consumers an artifact choice at lookup time. Direct comparison across
domains could be added as a separately versioned artifact. Reinterpreting existing coordinates
would invalidate distance-based results that consumers had already stored. Revisit this decision
when a concrete task needs a cross-domain ranking and there is independent evidence to judge it.

[scope]: ../../README.md
[staffing]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-evaluation-data-stage-9-findings.md
[roles]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/evaluation-protocol.md
