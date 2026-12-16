
# Sports Intelligence

![Version](https://img.shields.io/badge/version-0.3.0-blue)
![Python](https://img.shields.io/badge/Python-3.12-blue)
![Tests](https://img.shields.io/badge/tests-805%20passed-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-98.64%25-brightgreen)
![Status](https://img.shields.io/badge/status-in%20development-orange)

## Project Overview

Sports Intelligence is a modular Python application focused on
automated sports data collection, processing, integration, and
future AI-assisted analysis.

The long-term objective is to build an end-to-end sports data
platform combining automated data ingestion, data engineering,
analytics, and AI-powered reporting.

The project is developed incrementally, with an emphasis on
software architecture, reliability, data quality, maintainability,
and automated testing.

## Current Version

**v0.3.0 - Reliable Sports Data Pipeline**

This version delivers an end-to-end data engineering pipeline
integrating two independent sports data providers:

- TheSportsDB - sports leagues and upcoming matches.
- The Odds API - sporting events and bookmaker odds.

The application collects, normalizes, cleans, validates, matches,
and persists sports data through a dedicated pipeline orchestrator.

AI-assisted analysis is planned for future development milestones.

## Engineering Highlights

| Metric | Result |
|---|---:|
| Integrated external APIs | 2 |
| Configured football leagues | 10 |
| Passing automated tests | 805 |
| Overall statement and branch coverage | 98.64% |
| Pipeline integration test scenarios | 6 |
| Pipeline orchestrator coverage | 100% |
| Pipeline models coverage | 100% |
| Application entry point coverage | 100% |
| Live API acceptance test | Passed with known limitations |

Coverage and test counts represent the v0.3.0 development
validation baseline.

## Implemented Features

### Data Ingestion

- REST API integration with TheSportsDB and The Odds API.
- Automated sports league discovery.
- Collection of upcoming matches and bookmaker odds.
- Explicit cross-provider league mapping.
- Centralized HTTP and provider configuration.
- Environment-based API key configuration.

### Data Processing

- Provider-specific data normalization.
- Transformation of nested odds data into tabular records.
- Standardized data types and UTC timestamps.
- Missing-value handling and duplicate detection.
- Record-level data validation.
- Market-level odds validation.
- Cross-provider event matching.
- Diagnostic datasets for rejected and unmatched records.

### Reliability

- Configurable HTTP timeout and retry handling.
- Provider-specific rate limit handling.
- API quota exhaustion detection and protection.
- League-level and sport-level failure handling.
- Dedicated pipeline execution status models.
- Separate persistence of complete and partial collections.
- Atomic writes for individual JSON files.
- Execution summary and diagnostic reporting.
- Explicit application exit codes.

### Software Quality

- Automated unit and integration tests.
- Mocked external API dependencies.
- Isolated temporary storage in pipeline integration tests.
- Statement and branch coverage measurement.
- Version-controlled dependencies.
- Documented technical debt and known limitations.

## System Architecture

```mermaid
flowchart TD
    A["Application Entry Point: main.py"] --> B["Pipeline Orchestrator"]

    C["Configuration and League Mapping"] -.-> B
    D["Pipeline Execution Models"] -.-> B

    B --> E["SportsDB Collector"]
    B --> F["Odds Collector"]

    E <--> G["TheSportsDB API"]
    F <--> H["The Odds API"]

    R["Retry and Quota Protection"] -.-> E
    R -.-> F

    E --> I{"Collection Assessment"}
    F --> I

    I -->|SUCCESS| J["Data Normalization"]
    J --> K["Data Cleaning"]
    K --> L["Data Validation"]
    L --> M["Cross-provider Event Matching"]
    M --> N["Complete Dataset Storage"]

    I -->|PARTIAL| O["Isolated Partial Dataset Storage"]
    I -->|FAILED| P["Failure Diagnostics"]

    J -.->|Processing failure| P
    K -.->|Processing failure| P
    L -.->|Processing failure| P
    M -.->|Processing failure| P
    N -.->|Storage failure| P
    O -.->|Storage failure| P

    N --> Q["Execution Summary: Exit 0"]
    O --> S["Execution Summary: Exit 2"]
    P --> T["Execution Summary: Exit 1"]
```

The diagram represents a simplified logical execution flow.
Collection from the two providers is coordinated sequentially
by the current orchestrator.

### Architectural Responsibilities

| Component | Responsibility |
|---|---|
| Application | Entry point, execution summary, process exit code |
| Pipeline | Execution orchestration, collection assessment, processing coordination |
| Collectors | External API communication, retry handling, quota protection |
| Processing | Normalization, cleaning, validation, event matching |
| Storage | JSON serialization, atomic file persistence, diagnostic output |
| Configuration | HTTP settings, provider settings, league mapping |
| Tests | Automated verification of individual components and integrated workflows |

The architecture separates execution coordination from data
collection, processing, and persistence responsibilities.

## Pipeline Execution

The application performs the following operations:

1. Initialize the external data collectors.
2. Discover and select configured sports leagues.
3. Collect matches from TheSportsDB.
4. Collect corresponding events and odds from The Odds API.
5. Assess collection completeness and recorded failures.
6. Normalize data from both providers.
7. Clean and validate the normalized datasets.
8. Match events across providers.
9. Persist processed datasets and diagnostics.
10. Report execution metrics and return an exit code.

Processing is performed when the collection is classified as
successful. Partial collections are persisted separately
without executing the complete processing workflow.

### Execution Status

| Status | Exit Code | Description |
|---|---:|---|
| SUCCESS | 0 | Collection and processing completed without a recorded execution failure |
| FAILED | 1 | Required data is unavailable or an execution failure occurred |
| PARTIAL | 2 | Data from both providers is available, but collection diagnostics indicate incompleteness |

A successful execution does not guarantee that all source
records are valid, that all events can be matched, or that
the providers cover every real-world sporting event.

Rejected and unmatched records are retained in diagnostic
datasets for further investigation.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Application development |
| pandas | Tabular data processing and transformation |
| NumPy | Numerical data processing dependency |
| Requests | HTTP communication |
| REST API | External data integration |
| python-dotenv | Environment configuration |
| JSON | Local data persistence |
| pathlib | File system operations |
| unittest | Automated unit and integration testing |
| unittest.mock | Dependency mocking |
| Coverage.py | Statement and branch coverage measurement |
| Git | Version control |
| GitHub | Source code hosting |
| VS Code | Development environment |

## Repository Structure

```text
sports_intelligence/
├── collectors/
│   ├── exceptions.py
│   ├── odds_collector.py
│   ├── retry.py
│   └── sportsdb_collector.py
├── config/
│   ├── league_mapping.py
│   └── settings.py
├── pipeline/
│   ├── models.py
│   └── orchestrator.py
├── processing/
│   ├── data_cleaning.py
│   ├── data_quality.py
│   ├── event_matcher.py
│   ├── odds_normalizer.py
│   ├── sportsdb_normalizer.py
│   ├── team_normalizer.py
│   └── type_conversion.py
├── storage/
│   ├── json_serializer.py
│   ├── json_storage.py
│   └── processing_storage.py
├── tests/
├── docs/
│   └── TECHNICAL_DEBT.md
├── .coveragerc
├── .env.example
├── .gitignore
├── main.py
├── README.md
├── CHANGELOG.md
├── requirements.txt
└── requirements-dev.txt
```

The structure highlights the active application components.
Package initialization files and legacy collector modules
are omitted for readability.

SofaScore-related modules are retained from earlier
development stages and are not part of the current pipeline.

The runtime `data/` directory is created automatically and
is excluded from version control.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/marcin-narbuntowicz/sports_intelligence.git
cd sports_intelligence
```

### 2. Create a virtual environment

Python 3.12 is the development baseline.

```bash
python3.12 -m venv .venv
```

### 3. Activate the virtual environment

macOS / Linux:

```bash
source .venv/bin/activate
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

Application dependencies:

```bash
python -m pip install -r requirements.txt
```

For development and coverage measurement:

```bash
python -m pip install -r requirements-dev.txt
```

### 5. Configure API access

Create a local `.env` file using the provided template.

macOS / Linux:

```bash
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Configure the `ODDS_API_KEY` environment variable in
the local `.env` file using a valid The Odds API key.

Never commit actual API credentials to version control.
Local environment files are excluded through `.gitignore`.

### 6. Verify dependencies

```bash
python -m pip check
```

## Usage

Run the application from the project root directory:

```bash
python main.py
```

Running the application performs real external API requests
and may consume API quota.

The execution summary reports:

- Pipeline execution status.
- Number of collected SportsDB matches.
- Number of collected Odds API events.
- Number of matched events.
- Execution duration.
- Missing or failed league identifiers, when applicable.
- Failed or skipped odds sports, when applicable.
- Execution error information, when applicable.

## Data Output

### Complete Collection

A successful pipeline execution persists raw, normalized,
cleaned, validated, and matched datasets.

```text
data/
├── leagues.json
├── matches.json
├── odds.json
├── normalized/
│   ├── matches.json
│   └── odds.json
├── cleaned/
│   ├── matches.json
│   └── odds.json
├── validated/
│   ├── matches.json
│   └── odds.json
├── matched/
│   └── event_mapping.json
├── diagnostics/
│   ├── cleaning_rejected_matches.json
│   ├── cleaning_rejected_odds.json
│   ├── validation_rejected_matches.json
│   ├── validation_rejected_odds.json
│   ├── unmatched_matches.json
│   ├── unmatched_odds.json
│   ├── ambiguous_matches.json
│   ├── ambiguous_odds.json
│   ├── inconsistent_matches.json
│   └── inconsistent_odds.json
└── metadata/
    └── processing_stats.json
```

The complete output consists of 21 JSON files.

Processing statistics include cleaning, validation, and
event matching metrics.

### Partial Collection

Partial collections are stored separately:

```text
data/
└── partial/
    ├── leagues.json
    ├── matches.json
    ├── odds.json
    └── collection_stats.json
```

This separation protects previously persisted complete
datasets from being overwritten by a detected partial
collection.

Generated datasets are stored locally and are not committed
to the repository.

## Error Handling and Reliability

### HTTP Request Handling

HTTP communication is controlled through centralized
configuration and provider-specific retry mechanisms.

| Parameter | Default Value |
|---|---:|
| Maximum request attempts | 3 |
| HTTP timeout | 30 seconds |
| Request delay | 2 seconds |
| Default retry delay | 60 seconds |

The application handles supported transient HTTP failures
and rate limit responses.

### API Quota Protection

The Odds API collector monitors available quota information
and distinguishes quota exhaustion from retryable failures.

When quota exhaustion is detected, the orchestrator stops
further odds collection requests and records skipped sports.

### Atomic File Persistence

Individual JSON files are written using atomic replacement
to reduce the risk of corrupted files during persistence.

Atomicity applies to individual files, not to the entire
multi-file dataset.

### Data Quality Protection

Invalid records and incomplete odds markets are excluded
from validated datasets and retained for diagnostic analysis.

The event matcher records unmatched, ambiguous, and
inconsistent events rather than forcing uncertain matches.

## Testing

The project uses Python's built-in unittest framework.

Run all automated tests:

```bash
python -m unittest discover -s tests -v
```

Measure statement and branch coverage:

```bash
coverage run --branch -m unittest discover -s tests -q
coverage report -m
```

Generate an optional HTML coverage report:

```bash
coverage html
```

### Pipeline Integration Tests

Run the dedicated pipeline integration suite:

```bash
python -m unittest tests.test_pipeline_integration -v
```

| Scenario | Expected Result |
|---|---|
| Successful complete pipeline execution | SUCCESS |
| Partial collection after a league failure | PARTIAL |
| Missing required source data | FAILED |
| API quota exhaustion during collection | PARTIAL |
| Preservation of previous complete data | PARTIAL |
| Required data rejected during validation | FAILED |

Pipeline integration tests use mocked collector responses,
real processing components, and isolated temporary JSON
storage.

The integration suite does not require live API requests.

### Automated Validation Results

| Metric | Result |
|---|---:|
| Total automated tests | 805 |
| Passed tests | 805 |
| Failed tests | 0 |
| Overall statement and branch coverage | 98.64% |
| Application entry point coverage | 100% |
| Pipeline models coverage | 100% |
| Pipeline orchestrator coverage | 100% |

These metrics describe the v0.3.0 development validation
baseline and do not guarantee the absence of defects.

## Live API Validation

A complete pipeline execution using both external APIs
was performed on 16 December 2026.

| Metric | Observed Result |
|---|---:|
| Execution status | SUCCESS |
| Application exit code | 0 |
| Collected SportsDB matches | 10 |
| Collected Odds API events | 134 |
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

The execution successfully recovered from a failed SportsDB
request following a reported 120-second retry delay.

Data validation rejected seven invalid odds outcomes and
their associated incomplete markets, resulting in 21
rejected records.

All six matched events showed consistent team names,
league mappings, and timestamps between the two providers.

Investigation of the four unmatched SportsDB events
identified probable corresponding events in the raw odds
dataset with alternative team names.

Improved team alias resolution is planned for v0.3.1.

These results represent a specific live development run.
They do not establish independent schedule accuracy,
general matching accuracy, or guaranteed future API
availability.

Actual API credit consumption was not independently verified.

## Known Limitations

- Data availability depends on external API providers.
- Provider quotas and rate limits may restrict collection.
- Real-world schedule completeness is not independently verified.
- Team alias resolution requires further improvement.
- Valid empty API responses are not fully distinguished from
  missing required source data.
- Atomic persistence is limited to individual JSON files.
- Structured logging and execution observability are limited.
- Database persistence is not yet implemented.
- Automated scheduling and CI/CD are not yet implemented.
- AI-assisted analysis is not yet implemented.

The application is intended for development and portfolio
demonstration rather than production deployment.

For additional technical limitations and planned improvements,
see the [Technical Debt Register](docs/TECHNICAL_DEBT.md).

## Development Roadmap

| Version | Milestone | Status |
|---|---|---|
| v0.1 | Sports league discovery | Completed |
| v0.2 | Match collection and JSON storage | Completed |
| v0.3 | Reliable sports data pipeline and odds integration | Completed |
| v0.3.1 | Team alias resolution and matching improvement | Planned |
| v0.4 | Player injury data collection | Planned |
| v0.5 | Statistical analysis | Planned |
| v0.6 | AI-assisted analysis and reporting | Planned |
| v0.7 | Automated report delivery | Planned |
| v0.8 | SQL database integration | Planned |
| v0.9 | REST API with FastAPI | Planned |
| v1.0 | Docker, CI/CD and production-oriented architecture | Planned |
| v2.0 | Machine learning and predictive analytics | Planned |

## Version History

See [CHANGELOG.md](CHANGELOG.md) for version history,
implemented features, and release validation results.

## Project Status

Active development.

Sports Intelligence is a hands-on engineering portfolio
project covering data engineering, external API integration,
software architecture, reliability engineering, automated
testing, and future AI engineering capabilities.
