
# Technical Debt Register

## Overview

This document tracks known technical limitations,
architectural improvements, and software quality gaps
in the Sports Intelligence project.

The initial register was established during the v0.2.0
Final Code Review and contained 29 technical debt items.

The v0.3.0 assessment updates the historical items and
introduces additional findings identified during pipeline
development and live API acceptance testing.

Resolved items remain in the register to preserve
engineering traceability and development history.

## Priority Classification

| Priority | Description |
|---|---|
| High | Significant impact on reliability, data quality, or data integrity |
| Medium | Important improvement to maintainability, robustness, or operational quality |
| Low | Limited immediate impact or incremental improvement |

## Status Classification

| Status | Description |
|---|---|
| Open | The issue remains unresolved or requires further investigation |
| In Progress | Part of the required improvement has been implemented |
| Resolved | The original issue has been addressed within its defined scope |
| Deferred | The remaining work has been intentionally postponed |

In Progress describes partial implementation and does not
necessarily indicate that development is currently active.

Deferred items remain part of the outstanding technical debt.

## Historical Technical Debt Register

### SportsDB Collector

| ID | Technical Debt | Priority | Status |
|---|---|---|---|
| TD-001 | Missing unit tests for HTTP retry mechanism | High | Resolved |
| TD-002 | Missing API response schema validation | High | In Progress |
| TD-003 | Missing retry handling for HTTP 5xx and connection errors | Medium | Resolved |
| TD-004 | Missing HTTP-date support for Retry-After | Low | Resolved |
| TD-005 | Print statements instead of structured logging | Medium | Open |
| TD-006 | Missing HTTP connection reuse using requests.Session | Low | Open |
| TD-007 | Missing type hints and docstrings | Medium | Resolved |

### Application Orchestration

| ID | Technical Debt | Priority | Status |
|---|---|---|---|
| TD-008 | Missing league record validation | High | In Progress |
| TD-009 | Missing protection against overwriting data when no leagues are returned | High | Resolved |
| TD-010 | Missing match deduplication | Medium | Resolved |
| TD-011 | Missing explicit handling of league discovery failures | Medium | Resolved |
| TD-012 | Missing collection timestamps | Medium | In Progress |
| TD-013 | Missing dedicated exit codes for partial collection | Medium | Resolved |
| TD-014 | Unnecessary request delay after the final league | Low | Resolved |
| TD-015 | Missing automated dataset completeness validation | High | In Progress |

### Storage Layer

| ID | Technical Debt | Priority | Status |
|---|---|---|---|
| TD-016 | Missing atomic JSON file writes | High | Resolved |
| TD-017 | File paths depend on the current working directory | Medium | Resolved |
| TD-018 | Missing dedicated storage unit tests | Medium | Resolved |
| TD-019 | Missing storage type hints and docstrings | Low | Resolved |
| TD-020 | Missing filename validation | Low | Resolved |

### Automated Testing

| ID | Technical Debt | Priority | Status |
|---|---|---|---|
| TD-021 | Missing automated code coverage measurement | Medium | Resolved |
| TD-022 | Missing empty league dataset test | High | Resolved |
| TD-023 | Missing complete collection failure test | Medium | Resolved |
| TD-024 | Missing verification of collector call arguments | Medium | Resolved |
| TD-025 | Missing test for collection continuation after a league failure | High | Resolved |
| TD-026 | Missing automated test execution through CI/CD | Medium | Open |

### Dependency Management

| ID | Technical Debt | Priority | Status |
|---|---|---|---|
| TD-027 | Missing automated dependency vulnerability scanning | Medium | Open |
| TD-028 | Missing automated dependency update management | Low | Open |
| TD-029 | Missing clean environment installation test | Medium | Open |

## Historical Resolution Evidence

The following assessment records the implementation
and verification evidence available at the v0.3.0
release preparation checkpoint.

| ID | Resolution Evidence or Remaining Limitation |
|---|---|
| TD-001 | Dedicated retry policy and SportsDB retry test suites. |
| TD-002 | Invalid JSON responses are handled and downstream records are validated. Full provider response schema validation remains incomplete. |
| TD-003 | Shared retry policy supports configured retryable HTTP statuses, connection errors, and timeouts. |
| TD-004 | parse_retry_after supports numeric delay values and HTTP-date values. SportsDBCollector uses the shared parser. |
| TD-005 | Execution summaries and diagnostics exist, but structured logging is not implemented. |
| TD-006 | SportsDBCollector uses requests.get without a persistent collector-level Session. |
| TD-007 | The active SportsDBCollector class and its methods have type hints and docstrings. Legacy collector modules are outside this resolution scope. |
| TD-008 | Configured league selection, duplicate league selection protection, and missing league diagnostics exist. Full league record schema validation remains incomplete. |
| TD-009 | Empty required source datasets cause FAILED execution without entering the complete dataset persistence workflow. |
| TD-010 | Match cleaning implements duplicate detection and removal, with conflicting records handled separately. |
| TD-011 | League discovery failures are handled through the pipeline exception handling and FAILED execution path. |
| TD-012 | Pipeline start and finish timestamps and metadata generation timestamps exist. Explicit source collection timestamps remain incomplete. |
| TD-013 | ExecutionStatus defines SUCCESS, FAILED, and PARTIAL. The application returns exit codes 0, 1, and 2 respectively. |
| TD-014 | The orchestrator avoids the inter-league request delay after the final league. |
| TD-015 | Collection assessment, missing league diagnostics, required source checks, and data validation exist. Full dataset completeness verification remains incomplete. |
| TD-016 | Individual JSON files are persisted through temporary files and atomic replacement. Dataset-level atomicity is tracked separately under TD-030. |
| TD-017 | Default storage paths are derived from the project root rather than the current working directory. |
| TD-018 | Dedicated JSON storage, serialization, processing storage, and storage integration tests exist. |
| TD-019 | The JSON storage module and its functions have type hints and docstrings, including documented arguments and exceptions. |
| TD-020 | Filename validation rejects unsupported types, empty names, surrounding whitespace, directory separators, null characters, and invalid extensions. Additional destination path checks are implemented. |
| TD-021 | Coverage.py and branch coverage measurement are configured through development dependencies and coverage configuration. |
| TD-022 | Dedicated empty league response and empty league list test scenarios exist. |
| TD-023 | Failed collection and missing required source scenarios are covered by automated pipeline tests. |
| TD-024 | Automated tests verify collector call counts, arguments, and execution order. |
| TD-025 | Pipeline tests verify collection continuation after a league failure, including a failure between successful league collections. |
| TD-026 | Automated tests can be executed locally. CI/CD integration remains outstanding. |
| TD-027 | Dependency versions are recorded, but automated vulnerability scanning has not been implemented. |
| TD-028 | Dependency versions are maintained manually. Automated update management has not been implemented. |
| TD-029 | pip check confirms consistency of the current environment. A dedicated clean environment installation test has not been verified. |

## Additional Technical Debt - v0.3.0

| ID | Technical Debt | Priority | Status |
|---|---|---|---|
| TD-030 | Missing dataset-level atomic persistence | High | Deferred |
| TD-031 | Limited distinction between valid empty API responses and missing required source data | Medium | Deferred |
| TD-032 | Incomplete cross-provider team alias resolution | High | Deferred |
| TD-033 | Missing explicit pre-match and in-play data classification | Medium | Open |
| TD-034 | Missing API quota metrics in the pipeline execution summary | Low | Open |

### TD-030 - Dataset-Level Atomic Persistence

**Source:** TP-01

Individual JSON files are written atomically.

However, a complete pipeline execution persists multiple
related files independently. A failure during complete
dataset persistence may leave files from different
execution generations.

Detected partial collections are stored separately and
do not overwrite existing complete datasets.

This protection does not provide transactional guarantees
for the entire complete dataset.

Potential future improvements include versioned dataset
directories, staged dataset publication, or transactional
database persistence.

**Release disposition:** Accepted as deferred for v0.3.0.

### TD-031 - Empty API Response Classification

**Source:** TP-04

The current pipeline assesses required source availability
and recorded collection failures.

A valid empty response is not always distinguished from
missing or incomplete required source data.

For example, the SportsDB match collector converts an
absent, null, or empty events value into an empty list.

Future improvements should distinguish valid empty
responses, unavailable data, malformed responses, and
incomplete collection results.

This item is related to TD-002 and TD-015.

**Release disposition:** Accepted as deferred for v0.3.0.

### TD-032 - Cross-Provider Team Alias Resolution

**Source:** LAT-F01

The live API acceptance test collected ten SportsDB
matches and 134 Odds API events.

Six SportsDB matches were successfully matched to
corresponding Odds API events.

Four SportsDB matches remained unmatched.

Diagnostic investigation identified probable corresponding
events in the raw Odds API dataset with alternative
team names.

Observed naming differences included:

| SportsDB | Odds API |
|---|---|
| Racing de Santander | Real Racing Club de Santander |
| Volos | Volos FC |
| Telstar | SC Telstar |
| Antwerp | Royal Antwerp |
| Oud-Heverlee Leuven | Leuven |

The proposed improvement is deterministic team alias
resolution integrated with the existing normalization
and event matching workflow.

Alias scope, canonical naming, collision prevention,
and matching regression tests require further design
and verification.

The observed SportsDB matching ratio was 60%.

A potential improvement to 100% applies only to the
investigated dataset and remains unverified.

**Target milestone:** v0.3.1.

**Release disposition:** Accepted as deferred for v0.3.0.

### TD-033 - Pre-Match and In-Play Data Classification

**Source:** LAT-F02

The live validation investigation identified odds
updates occurring after the reported event start time.

This suggests that the collected dataset may include
in-play or recently completed event data.

The actual event status was not independently verified.

Future development should investigate provider event
status information and establish explicit classification
rules before introducing statistical or AI-assisted
analysis.

**Release disposition:** Open for future investigation.

### TD-034 - API Quota Observability

**Source:** LAT-F03

The Odds API collector implements quota monitoring
and quota exhaustion protection.

However, the application execution summary does not
report API credits consumed or remaining.

Actual credit consumption during the v0.3.0 live
acceptance execution was not independently verified.

Future observability improvements should expose
available quota metrics without requiring additional
paid API requests or exposing API credentials.

**Release disposition:** Open for future improvement.

## Technical Debt Summary

### Historical Items

| Status | v0.2.0 | v0.3.0 |
|---|---:|---:|
| Resolved | 0 | 19 |
| In Progress | 0 | 4 |
| Open | 29 | 6 |
| Deferred | 0 | 0 |
| Total | 29 | 29 |

Historical technical debt resolution rate: 65.52%.

### Current Register

| Status | Items |
|---|---:|
| Resolved | 19 |
| In Progress | 4 |
| Open | 8 |
| Deferred | 3 |
| Total | 34 |

Outstanding technical debt items: 15.

The outstanding item count decreased from 29 to 15,
including the five additional findings introduced
during v0.3.0 development.

This represents a net reduction of 48.28% in the
number of outstanding technical debt items.

Item counts do not measure implementation effort,
technical risk, or architectural complexity.

### Outstanding Items by Priority

| Priority | In Progress | Open | Deferred | Total |
|---|---:|---:|---:|---:|
| High | 3 | 0 | 2 | 5 |
| Medium | 1 | 5 | 1 | 7 |
| Low | 0 | 3 | 0 | 3 |
| Total | 4 | 8 | 3 | 15 |

## Resolution Strategy

Technical debt is addressed incrementally as part
of the project development roadmap.

Resolution priorities depend on the impact of each
item on upcoming development milestones.

The next targeted improvement is cross-provider
team alias resolution under TD-032.

Data completeness, provider response validation,
and collection timestamp improvements should be
reviewed before relying on collected datasets for
statistical or AI-assisted analysis.

Dataset-level persistence guarantees should be
reviewed before introducing stronger operational
data integrity requirements.

Structured logging, automated dependency management,
security scanning, and CI/CD should be addressed
as the project progresses toward production-oriented
architecture.

Each resolved item should retain implementation
and verification evidence.

## Release Assessments

### v0.2.0 - Sports Data Ingestion

The initial Final Code Review recorded:

- Four passing automated unit tests.
- Successful live SportsDB API integration.
- Observed HTTP 429 recovery.
- Successful documented data integrity checks.
- No reported dependency conflicts.
- Twenty-nine open technical debt items.

The release was suitable for development and
continued incremental implementation.

### v0.3.0 - Reliable Sports Data Pipeline

The release preparation assessment recorded:

- 805 passing automated tests.
- 98.64% overall statement and branch coverage.
- 100% application entry point coverage.
- 100% pipeline model coverage.
- 100% pipeline orchestrator coverage.
- Six passing pipeline integration scenarios.
- Successful dual-provider live API execution.
- Successful recovery from a failed SportsDB request.
- Successful normalization, cleaning, validation,
  event matching, and dataset persistence.
- Nineteen resolved historical technical debt items.
- Fifteen outstanding technical debt items.

The live execution identified team naming differences
that limit cross-provider matching coverage.

The engineering release decision accepted these
limitations and deferred team alias resolution to
v0.3.1.

Dataset-level atomic persistence and empty API
response classification were also accepted as
deferred improvements.

The application remains a development and portfolio
project rather than a production-ready system.

## Change History

| Version | Changes |
|---|---|
| v0.2.0 | Initial register containing TD-001 through TD-029 |
| v0.3.0 | Historical item reassessment, resolution evidence, additional items TD-030 through TD-034, and updated release assessment |
