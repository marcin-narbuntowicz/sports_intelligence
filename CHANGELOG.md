
# Changelog

All notable changes to the Sports Intelligence project
are documented in this file.

The format is inspired by Keep a Changelog, and the project
uses Semantic Versioning for development releases.

## [Unreleased]

### Planned

- Improve cross-provider team alias resolution in v0.3.1.
- Expand event matching coverage while preserving
  deterministic matching and diagnostic reporting.

## [0.3.0] - 2026-12-16

### Reliable Sports Data Pipeline

This release introduces an end-to-end sports data engineering
pipeline integrating TheSportsDB and The Odds API.

### Added

#### Data Collection

- The Odds API integration.
- Collection of sporting events and bookmaker odds.
- Explicit mapping between ten configured SportsDB leagues
  and corresponding Odds API sport keys.
- Environment-based Odds API key configuration.
- Centralized provider and HTTP configuration.
- Dedicated collector exception hierarchy.
- Provider-specific retry mechanisms.
- API quota monitoring and exhaustion handling.

#### Data Processing

- SportsDB match normalization.
- Odds data normalization into tabular records.
- Standardized data types and UTC timestamps.
- Team name normalization.
- Data cleaning and duplicate detection.
- Record-level data validation.
- Market-level odds validation.
- Cross-provider event matching.
- Diagnostic datasets for rejected, unmatched, ambiguous,
  and inconsistent records.
- Processing statistics and metadata.

#### Pipeline Architecture

- Dedicated pipeline execution models.
- Centralized pipeline orchestrator.
- Explicit collection assessment.
- SUCCESS, FAILED, and PARTIAL execution statuses.
- Dedicated application exit codes.
- League-level and sport-level failure diagnostics.
- Execution duration and collection metrics.
- Protection against unnecessary odds requests following
  detected API quota exhaustion.

#### Storage

- JSON serialization for processed datasets.
- Atomic persistence of individual JSON files.
- Project-relative storage configuration.
- Separate raw, normalized, cleaned, validated, and
  matched datasets.
- Dedicated diagnostic and metadata directories.
- Isolated storage for partial collections.
- Protection of existing complete datasets during
  detected partial collection.

#### Automated Testing

- Dedicated collector and retry tests.
- API quota protection tests.
- Data normalization, cleaning, and validation tests.
- Cross-provider event matching tests.
- JSON serialization and storage tests.
- Pipeline model and orchestration tests.
- Application entry point and exit code tests.
- Six end-to-end pipeline integration scenarios.
- Statement and branch coverage measurement.
- Separate development dependency configuration.

### Changed

- Replaced the original application-level collection workflow
  with a dedicated pipeline orchestrator.
- Simplified main.py to application execution, summary
  reporting, and process exit code handling.
- Extended the application from single-provider ingestion
  to dual-provider data engineering.
- Replaced the legacy partial match output convention with
  a dedicated partial dataset directory.
- Expanded the repository architecture and configuration.
- Updated project documentation and development roadmap.
- Updated the Technical Debt Register.

### Fixed

- Added handling for supported transient HTTP failures.
- Improved recovery from retryable collection errors.
- Prevented unnecessary requests after detected Odds API
  quota exhaustion.
- Prevented detected partial collections from overwriting
  previously persisted complete datasets.
- Improved protection against corrupted individual JSON
  files through atomic replacement.
- Added explicit handling of missing required source data
  and pipeline processing failures.

### Automated Validation

| Metric | Result |
|---|---:|
| Automated tests | 805 |
| Passed tests | 805 |
| Failed tests | 0 |
| Overall statement and branch coverage | 98.64% |
| Pipeline integration scenarios | 6 |
| Application entry point coverage | 100% |
| Pipeline models coverage | 100% |
| Pipeline orchestrator coverage | 100% |

### Live API Validation

A complete execution using both external APIs was performed
on 16 December 2026.

| Metric | Result |
|---|---:|
| Execution status | SUCCESS |
| Exit code | 0 |
| SportsDB matches | 10 |
| Odds API events | 134 |
| Normalized odds records | 7,503 |
| Validated odds records | 7,482 |
| Rejected odds records | 21 |
| Matched events | 6 |
| Unmatched SportsDB events | 4 |
| Unmatched Odds API events | 128 |
| Ambiguous events | 0 |
| Inconsistent events | 0 |
| Persisted JSON files | 21 |
| Execution duration | 168.59 seconds |

The application recovered from a failed SportsDB request
following a reported 120-second retry delay.

Data validation rejected seven invalid odds outcomes
with a decimal price of 1.0 and their associated
incomplete markets, resulting in 21 rejected records.

All six matched events showed consistent team names,
league mappings, and timestamps between providers.

Investigation of the four unmatched SportsDB events
identified probable corresponding events in the raw
Odds API dataset with alternative team names.

Live acceptance was completed with known limitations.

### Known Limitations

- Team alias resolution requires further improvement.
- Improved alias resolution is deferred to v0.3.1.
- Atomic persistence applies to individual JSON files,
  not to the complete multi-file dataset.
- Valid empty API responses are not fully distinguished
  from missing required source data.
- Actual API credit consumption during the live execution
  was not independently verified.
- External provider schedule accuracy and completeness
  were not independently verified.
- Structured logging and execution observability remain
  limited.
- The application is not intended for production deployment.

## [0.2.0]

### Sports Data Ingestion

This release established the initial automated sports
data ingestion workflow using TheSportsDB.

### Added

- Sports league discovery.
- Upcoming match collection.
- Centralized HTTP configuration.
- HTTP 429 retry handling.
- JSON data persistence.
- Partial match collection handling.
- Initial automated unit tests.
- Project README and development roadmap.
- Initial Technical Debt Register.

### Validation

- Four automated unit tests passed.
- Live SportsDB API integration was validated.
- Ten configured leagues and ten matches were collected
  during the documented validation run.
- HTTP 429 recovery was observed.
- No dependency conflicts were reported.

### Known Limitations

The initial release had limited automated testing,
data processing, validation, and persistence protection.

The v0.2.0 Final Code Review identified 29 technical
debt items for incremental resolution.

## [0.1.0]

### Initial Development Milestone

- Initial sports league discovery.
- Initial project structure and Python development setup.
- Foundation for subsequent automated data ingestion.

This entry describes the initial development milestone
rather than a separately verified Git release tag.
