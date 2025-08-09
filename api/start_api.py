#!/usr/bin/env python3
"""
Startup script for the Web Scraping API
"""
import uvicorn
import sys
from pathlib import Path

# Add the api directory to Python path
api_dir = Path(__file__).parent
sys.path.insert(0, str(api_dir))

def start_server():
    """Start the FastAPI server with optimal configuration."""
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=9000,
        reload=True,
        log_level="info",
        access_log=True,
        reload_dirs=[str(api_dir)]
    )

if __name__ == "__main__":
    start_server()