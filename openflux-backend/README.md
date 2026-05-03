# OpenFlux Backend

Chat-based crypto strategy mining and backtesting powered by FastAPI and Dagster.

## Project Structure

```
.
├── app/                         # FastAPI app (routers, services, models)
├── openflux_pipeline/           # Dagster assets + pipeline definitions
├── pipeline_config.yaml         # Master pipeline config template
├── pyproject.toml               # Python package configuration
├── project.md                   # System design + architecture reference
├── API_REFERENCE.md             # REST API reference
├── COMPLETE_PIPELINE_REFERENCE.md
├── data/                        # Data directory (gitignored)
│   ├── raw/                     # Raw OHLCV + funding data (parquet)
│   └── processed/               # Pipeline outputs (parquet/json)
└── openflux.db                  # SQLite metadata DB (auto-created)
```

## Installation

```bash
# Install in development mode
pip install -e ".[dev]"

# Or just install
pip install -e .
```

## Running the Backend

### 1) Dagster (Pipeline Engine)

```bash
dagster dev
```

Open http://localhost:3000

### 2) FastAPI (API Server)

```bash
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs

## Configuration

- Pipeline defaults live in `pipeline_config.yaml` and are used as the base template
- Runtime overrides are applied via the LLM intent parser (symbol/timeframe/etc.)
- `.env` should include `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, and Dagster host settings

## References

- API details: [API_REFERENCE.md](API_REFERENCE.md)
- Full pipeline spec: [COMPLETE_PIPELINE_REFERENCE.md](COMPLETE_PIPELINE_REFERENCE.md)
- System architecture: [project.md](project.md)
