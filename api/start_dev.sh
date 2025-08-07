#!/bin/bash

# Start the development environment with hot reload
echo "🚀 Starting Web Scraper API in development mode..."
echo "📁 API folder is mounted for hot reload"
echo "🔄 Changes to Python files will automatically restart the server"
echo ""

# Check the first argument for watch mode preference
if [ "$1" = "--watch" ]; then
    echo "🎯 Using Docker Compose with watch mode"
    docker compose -f docker-compose.dev.yml up --build --watch
elif [ "$1" = "--simple" ]; then
    echo "📝 Using simple bind mount approach"
    docker compose -f docker-compose.simple.yml up --build
else
    # Default to simple approach which is more reliable
    echo "📝 Using simple bind mount approach (use --watch for experimental watch mode)"
    docker compose -f docker-compose.simple.yml up --build
fi