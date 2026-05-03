# OpenFlux Startup Guide

## Prerequisites
1. Python 3.11+ with venv activated
2. All dependencies installed: `pip install -e .`
3. `.env` file configured with API keys

## Starting the Application

### 1. Start Dagster (Pipeline Engine)
```bash
dagster dev
```
- Runs on: http://localhost:3000
- This must be running for strategy mining to work

### 2. Start FastAPI (API Server)
```bash
uvicorn app.main:app --reload --port 8000
```
- Runs on: http://localhost:8000
- Swagger docs: http://localhost:8000/docs

## Testing

### Test API
```bash
curl -X POST "http://localhost:8000/api/chats/1/message?text=btc%20usd%20for%202%20hr"
```

If you do not have a chat yet, create one first:

```bash
curl -X POST "http://localhost:8000/api/chats/?title=New%20Chat"
```

### Expected Response
```json
{
  "message_id": 42,
  "role": "assistant",
  "content": "✅ **Mining Started!**\nRun ID: `abc123`\nSymbol: `BTC/USDT`\n\nView progress at: http://localhost:3001",
  "strategy_id": 1,
  "action": "RUN_STRATEGY"
}
```

## Common Issues

### 1. "Dagster job not found"
- **Solution:** Start Dagster with `dagster dev`

### 2. "Cannot connect to Dagster"
- **Solution:** Ensure Dagster is running on port 3000
- Check `.env`: `DAGSTER_HOST=localhost` and `DAGSTER_PORT=3000`

### 3. DNS/Connection errors
- **Solution:** Already handled with ThreadedResolver patch in main.py

### 4. LLM not responding correctly
- **Solution:** Check OpenRouter API key in `.env`
- Verify `OPENROUTER_API_KEY` and `OPENROUTER_MODEL` are set

## Architecture

```
User Request → FastAPI → OpenRouter LLM → Dagster Job → Strategy Results
                 ↓
              Database (SQLModel)
```

## Ports
- **3000**: Dagster UI
- **8000**: FastAPI API Server
