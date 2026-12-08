
# Sports Intelligence

![Version](https://img.shields.io/badge/version-0.2.0-blue)
![Python](https://img.shields.io/badge/Python-3.12-blue)
![Tests](https://img.shields.io/badge/tests-4%20passed-brightgreen)
![Status](https://img.shields.io/badge/status-in%20development-orange)

## Project Overview

Sports Intelligence is a Python-based project focused on sports
data collection, processing, and AI-assisted analysis.

The long-term objective is to build an end-to-end sports data
platform combining automated data ingestion, data processing,
analytics, and AI-powered reporting.

The project is being developed incrementally, with an emphasis
on modular architecture, reliability, maintainability, and
automated testing.

## Current Version

**v0.2.0 - Sports Data Ingestion**

The current version provides a working data ingestion pipeline
integrated with TheSportsDB API.

## Implemented Features

- Automated sports league discovery
- Automated collection of upcoming sporting events
- REST API integration with TheSportsDB
- Centralized HTTP configuration
- HTTP request timeout handling
- Retry mechanism for HTTP 429 responses
- Retry-After header handling for numeric delays
- League-level exception handling
- Partial data collection support
- Separate storage for successful and partial collections
- JSON data persistence
- Collection summary reporting
- Automated unit tests
- Manual data integrity validation
- Dependency version management

## System Architecture

```mermaid
flowchart TD
    A[TheSportsDB API] --> B[SportsDB Collector]
    C[Configuration] --> B
    C --> D[Application Orchestrator]
    B --> D
    D --> E[League Collection]
    D --> F[Match Collection]
    E --> G[JSON Storage]
    F --> H{Any Failed Leagues?}
    H -->|No| I[Complete Collection]
    H -->|Yes| J[Partial Collection]
    I --> G
    J --> G
    G --> K[Local JSON Files]
    D --> L[Collection Summary]
```

The application is divided into three main layers:

| Layer | Responsibility |
|---|---|
| Collectors | External API communication and data ingestion |
| Application | Data collection orchestration and error handling |
| Storage | Local JSON data persistence |

Configuration is maintained separately from application logic.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Application development |
| Requests | HTTP communication |
| REST API | External data integration |
| JSON | Local data storage |
| unittest | Automated unit testing |
| unittest.mock | Dependency mocking |
| pathlib | File system operations |
| Git | Version control |
| GitHub | Source code hosting |
| VS Code | Development environment |

## Repository Structure

```text
sports_intelligence/
├── collectors/
│   ├── __init__.py
│   ├── base_collector.py
│   ├── matches_collector.py
│   ├── sofascore_collector.py
│   └── sportsdb_collector.py
├── config/
│   ├── __init__.py
│   └── settings.py
├── storage/
│   ├── __init__.py
│   └── json_storage.py
├── tests/
│   ├── __init__.py
│   └── test_main.py
├── data/
│   └── Generated JSON files
├── .gitignore
├── main.py
├── README.md
└── requirements.txt
```

The `data/` directory is created automatically at runtime.
Generated JSON files are excluded from version control.

The SofaScore-related modules are retained from earlier
development stages and are not part of the current
TheSportsDB data ingestion pipeline.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/marcin-narbuntowicz/sports_intelligence.git
cd sports_intelligence
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
```

### 3. Activate the virtual environment

macOS / Linux:

```bash
source .venv/bin/activate
```

Windows:

```powershell
.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 5. Verify dependencies

```bash
python -m pip check
```

## Usage

Run the application from the project root directory:

```bash
python main.py
```

The application will:

1. Retrieve available leagues from TheSportsDB.
2. Save the league dataset.
3. Retrieve upcoming matches for each league.
4. Handle supported API errors and rate limits.
5. Aggregate collected match data.
6. Display a collection summary.
7. Save the resulting dataset.

## Data Output

| File | Description |
|---|---|
| `data/leagues.json` | Retrieved sports leagues |
| `data/matches.json` | Match collection with no recorded league-level failures |
| `data/matches_partial.json` | Match collection containing recorded league-level failures |

Generated datasets are stored locally and are not committed
to the repository.

## Error Handling and Reliability

### Rate Limit Handling

The application handles HTTP 429 (Too Many Requests)
responses using a configurable retry mechanism.

| Parameter | Default Value |
|---|---|
| Maximum request attempts | 3 |
| Default retry delay | 60 seconds |
| HTTP timeout | 30 seconds |
| Delay between league requests | 2 seconds |

If the API provides a numeric Retry-After header, its value
is used instead of the default retry delay.

### Partial Data Collection

If an HTTP request fails for an individual league, the
application records the failure and continues collecting
data from the remaining leagues.

Collections containing recorded failures are saved to
`matches_partial.json` instead of overwriting `matches.json`.

This mechanism protects the previous successful collection
from detected league-level request failures.

## Testing

The project uses Python's built-in unittest framework.

Run all automated tests:

```bash
python -m unittest discover -s tests -v
```

### Current Test Scenarios

| Test | Description |
|---|---|
| Successful collection | Aggregation of matches from multiple leagues |
| Partial collection | Handling a simulated connection failure |
| Complete collection storage | Selection of the successful collection filename |
| Partial collection storage | Selection of the partial collection filename |

Unit tests use mocked dependencies and do not require
external API access or actual JSON file writes.

## Validation Results

The v0.2.0 development validation produced the following
results:

| Metric | Result |
|---|---|
| Collected leagues | 10 |
| Successful league requests | 10 |
| Failed league requests | 0 |
| Collected matches | 10 |
| Unique match IDs | 10 |
| Duplicate matches | 0 |
| Unknown league IDs | 0 |
| Automated unit tests | 4/4 passed |
| Dependency conflicts | 0 |

HTTP 429 recovery was also observed during live API testing.

These results represent a specific development test run,
not guaranteed API coverage or future collection results.

## Known Limitations

- Data availability depends on TheSportsDB API access.
- The current implementation uses a public demonstration API key.
- API rate limits may increase collection time.
- Dataset completeness against actual sports schedules
  is not independently verified.
- Automated schema validation is not yet implemented.
- Match deduplication is not yet implemented.
- JSON writes are not atomic.
- Dedicated collector and storage unit tests are not yet implemented.
- Structured logging is not yet implemented.
- Database persistence is not yet implemented.
- Automated scheduling and CI/CD are not yet implemented.

The project is currently intended for development and
learning purposes rather than production deployment.

For a detailed list of known technical limitations and
planned improvements, see the
[Technical Debt Register](docs/TECHNICAL_DEBT.md).

## Development Roadmap

| Version | Milestone | Status |
|---|---|---|
| v0.1 | Sports league discovery | Completed |
| v0.2 | Match collection and JSON storage | Completed |
| v0.3 | Betting odds collection | Planned |
| v0.4 | Player injury data collection | Planned |
| v0.5 | Statistical analysis | Planned |
| v0.6 | AI-assisted analysis and reporting | Planned |
| v0.7 | Automated report delivery | Planned |
| v0.8 | SQL database integration | Planned |
| v0.9 | REST API with FastAPI | Planned |
| v1.0 | Docker, CI/CD and production-oriented architecture | Planned |
| v2.0 | Machine learning and predictive analytics | Planned |

## Project Status

Active development.

The project is being developed as a hands-on engineering
portfolio covering data engineering, API integration,
software architecture, automated testing, and future
AI engineering capabilities.
