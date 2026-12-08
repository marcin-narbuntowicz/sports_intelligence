
# Technical Debt Register

## Overview

This document tracks known technical limitations,
architectural improvements, and testing gaps identified
during the v0.2.0 Final Code Review.

Technical debt is managed incrementally to balance
software quality with the delivery of new functionality.

## Priority Classification

| Priority | Description |
|---|---|
| High | Significant impact on reliability, data quality, or testing |
| Medium | Important improvement for maintainability or scalability |
| Low | Optimization or non-critical improvement |

## Status Classification

| Status | Description |
|---|---|
| Open | Identified but not yet addressed |
| In Progress | Implementation in progress |
| Resolved | Implemented and verified |
| Deferred | Intentionally postponed |

## Technical Debt Register

### 1. SportsDB Collector

| ID | Description | Priority | Status |
|---|---|---|---|
| TD-001 | Missing unit tests for the HTTP retry mechanism | High | Open |
| TD-002 | Missing API response schema validation | High | Open |
| TD-003 | Missing retry handling for HTTP 5xx and connection errors | Medium | Open |
| TD-004 | Missing HTTP-date support for the Retry-After header | Low | Open |
| TD-005 | Print statements instead of structured logging | Medium | Open |
| TD-006 | Missing HTTP connection reuse through requests.Session | Low | Open |
| TD-007 | Missing type hints and docstrings | Medium | Open |

### 2. Application Orchestration

| ID | Description | Priority | Status |
|---|---|---|---|
| TD-008 | Missing league record validation | High | Open |
| TD-009 | Missing protection against overwriting data when no leagues are returned | High | Open |
| TD-010 | Missing match deduplication | Medium | Open |
| TD-011 | Missing explicit handling of league discovery failures | Medium | Open |
| TD-012 | Missing collection timestamps | Medium | Open |
| TD-013 | Missing dedicated exit codes for partial collection | Medium | Open |
| TD-014 | Unnecessary request delay after the final league | Low | Open |
| TD-015 | Missing automated dataset completeness validation | High | Open |

### 3. Storage Layer

| ID | Description | Priority | Status |
|---|---|---|---|
| TD-016 | Missing atomic JSON file writes | High | Open |
| TD-017 | File paths depend on the current working directory | Medium | Open |
| TD-018 | Missing dedicated storage unit tests | Medium | Open |
| TD-019 | Missing storage type hints and docstrings | Low | Open |
| TD-020 | Missing filename validation | Low | Open |

### 4. Automated Testing

| ID | Description | Priority | Status |
|---|---|---|---|
| TD-021 | Missing automated code coverage measurement | Medium | Open |
| TD-022 | Missing empty league dataset test | High | Open |
| TD-023 | Missing complete collection failure test | Medium | Open |
| TD-024 | Missing verification of collector call arguments | Medium | Open |
| TD-025 | Missing test for collection continuation after a league failure | High | Open |
| TD-026 | Missing automated test execution in CI/CD | Medium | Open |

### 5. Dependency Management

| ID | Description | Priority | Status |
|---|---|---|---|
| TD-027 | Missing automated dependency vulnerability scanning | Medium | Open |
| TD-028 | Missing automated dependency update management | Low | Open |
| TD-029 | Missing clean environment installation test | Medium | Open |

## Technical Debt Summary

| Category | Total | High | Medium | Low |
|---|---:|---:|---:|---:|
| SportsDB Collector | 7 | 2 | 3 | 2 |
| Application Orchestration | 8 | 3 | 4 | 1 |
| Storage Layer | 5 | 1 | 2 | 2 |
| Automated Testing | 6 | 2 | 4 | 0 |
| Dependency Management | 3 | 0 | 2 | 1 |
| **Total** | **29** | **8** | **15** | **6** |

## Resolution Strategy

Technical debt will be addressed incrementally
throughout future development milestones.

High-priority reliability and data quality improvements
should be addressed before unattended or scheduled
data collection is introduced.

Testing improvements should accompany the development
of new collectors and storage mechanisms.

Dependency management and CI/CD improvements should
support the transition toward a production-oriented
architecture.

Each resolved item should be verified through appropriate
automated tests or documented validation procedures.

## Release Assessment

### v0.2.0

- All four existing unit tests passed.
- Live API integration was successfully validated.
- HTTP 429 recovery was observed during integration testing.
- Data integrity validation passed for the collected dataset.
- No dependency conflicts were reported.
- 29 technical debt items remain open.

The current implementation is considered suitable for
a development release, but not for production deployment.

## Change History

| Version | Description |
|---|---|
| v0.2.0 | Initial technical debt register created during Final Code Review |
