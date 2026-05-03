# AI Agent Instructions for this Project

## CRITICAL: Always Use Virtual Environment

**BEFORE doing ANY Python work, you MUST activate the virtual environment. This includes running scripts and installing dependencies.**

```powershell
# For every work session:
cd D:\Projects\quant
.\venv\Scripts\Activate.ps1
```

## Project Structure

```
D:\Projects\quant\
├── config.yaml                    # Pipeline configuration (symbols, paths)
├── pyproject.toml                 # Package config
├── setup.py                       # Legacy setup
├── project.md                     # Detailed documentation
├── README.md                      # Quick start guide
│
├── venv/                          # Virtual environment (DO NOT COMMIT)
│
├── data/                          # Data directory
│   ├── raw/                       # Raw OHLCV CSVs
│   ├── processed/                 # Validated data
│   └── features/                  # Computed features
│
└── strategy_miner/                # Main Python package
    ├── __init__.py
    ├── definitions.py             # Dagster entry point
    ├── resources.py               # Config reader
    │
    ├── assets/                    # Dagster assets
    │   └── phase_1_data.py        # Data ingestion
    │
    └── utils/
        └── nepse_scraper/         # Scraper library
            ├── config.py
            ├── scraper.py
            └── symbols.py
```

## Running the Pipeline

```powershell
# Activate venv first!
.\venv\Scripts\Activate.ps1

# Start Dagster UI
dagster dev

# Open http://localhost:3000
```

## Installing Dependencies

```powershell
# Always in venv
pip install -e .

# Or with dev tools
pip install -e ".[dev]"
```
