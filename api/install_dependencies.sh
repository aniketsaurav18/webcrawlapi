#!/bin/bash

# Installation script for Web Scraping API dependencies

echo "🚀 Installing Web Scraping API dependencies..."

# Check if Python 3.12+ is available
python_version=$(python3 --version 2>&1 | cut -d' ' -f2 | cut -d'.' -f1,2)
required_version="3.12"

if [ "$(printf '%s\n' "$required_version" "$python_version" | sort -V | head -n1)" != "$required_version" ]; then
    echo "❌ Python 3.12+ is required. Current version: $python_version"
    exit 1
fi

echo "✅ Python version check passed: $python_version"

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "🔄 Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "⬆️ Upgrading pip..."
pip install --upgrade pip

# Install dependencies
echo "📥 Installing dependencies..."
pip install -r requirements.txt

echo "✅ Dependencies installed successfully!"
echo ""
echo "To start the API server:"
echo "1. Activate the virtual environment: source venv/bin/activate"
echo "2. Run the server: python start_api.py"
echo "3. Open http://localhost:8000/docs in your browser"
echo ""
echo "To test the API:"
echo "pip install httpx && python test_api.py"