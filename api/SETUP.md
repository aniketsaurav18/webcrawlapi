# Web Scraping API Setup Guide

## Option 1: Using UV (Recommended)

Since you're using `uv`, here's the setup:

1. **Install dependencies using uv:**
```bash
cd api
uv pip install -r requirements.txt
```

2. **Install Playwright browsers:**
```bash
uv run playwright install chromium
```

3. **Start the API server:**
```bash
uv run python start_api.py
```

4. **Test the API:**
```bash
# Simple test (no extra dependencies)
uv run python simple_test.py

# Or visit the docs
open http://localhost:8000/docs
```

## Option 2: Using Docker (Current Issue Fixed)

The Dockerfile has been updated to properly install Playwright browsers:

1. **Build and run with Docker Compose:**
```bash
docker-compose up --build
```

2. **Test the API:**
```bash
# API will be available on port 9000
python simple_test.py
# Or visit http://localhost:9000/docs
```

## Key Changes Made

### Dockerfile Updates:
- Added proper Playwright system dependencies
- Added `playwright install chromium` and `playwright install-deps chromium`
- Set `PLAYWRIGHT_BROWSERS_PATH` environment variable
- Added all required system libraries for Chromium

### Requirements Updates:
- Added `playwright>=1.40.0` to requirements.txt

## API Usage

### Quick Test:
```bash
curl -X POST "http://localhost:8000/scrape" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com", "max_depth": 1}'
```

### Available Endpoints:
- `GET /` - API information
- `GET /health` - Health check
- `POST /scrape` - Main scraping endpoint
- `GET /docs` - Interactive API documentation
- `GET /redoc` - Alternative API documentation

## Troubleshooting

If you encounter the Playwright browser error again:
1. Make sure you're using the updated Dockerfile
2. Rebuild the container: `docker-compose up --build --force-recreate`
3. Check that the playwright installation completed successfully during build

For local development with uv:
1. Make sure playwright browsers are installed: `uv run playwright install chromium`
2. If issues persist, try: `uv run playwright install-deps`