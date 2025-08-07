# Web Scraping API

A comprehensive FastAPI-based web scraping service that crawls websites and extracts content, links, and metadata using Crawl4AI.

## Features

- **Comprehensive Web Crawling**: Crawl single pages or entire websites with configurable depth
- **Link Discovery**: Extract and classify all types of links (internal, external, social media, blog, download)
- **Social Media Detection**: Automatically detect and extract social media handles
- **Content Processing**: Convert web content to markdown with intelligent chunking
- **Performance Metrics**: Detailed timing and crawling statistics
- **Concurrent Processing**: Parallel crawling with configurable concurrency limits
- **Raw Data Output**: No AI processing - returns pure scraped data

## Installation

### Local Development

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Start the API server:
```bash
python start_api.py
```

The API will be available at `http://localhost:8000`

### Docker Development (Recommended)

For development with hot reload and isolated environment:

1. **Quick Start (Simple Bind Mount)**:
```bash
./start_dev.sh
```
This uses `docker-compose.simple.yml` with bind mount for hot reload.

2. **Advanced (Docker Compose Watch)**:
```bash
./start_dev.sh --watch
```
This uses `docker-compose.dev.yml` with Docker Compose watch feature.

3. **Production**:
```bash
docker compose up --build
```
This uses the standard `docker-compose.yml` for production deployment.

The API will be available at `http://localhost:9000` (mapped from container port 8000)

#### Development Features:
- ✅ **Hot Reload**: Code changes automatically restart the server
- ✅ **Volume Mount**: API folder mounted for real-time development
- ✅ **Debug Mode**: Enhanced logging and error reporting
- ✅ **Isolated Environment**: Consistent development environment across machines

## API Documentation

- **Interactive Docs**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## API Endpoints

### POST /scrape

Scrape a website with comprehensive options.

**Request Body:**
```json
{
  "url": "https://example.com",
  "max_depth": 2,
  "max_pages": 50,
  "max_concurrent": 10,
  "include_social_media": true,
  "include_external_links": true,
  "follow_internal_links": true,
  "chunk_size": 5000,
  "extract_metadata": true
}
```

**Response:**
```json
{
  "success": true,
  "message": "Successfully crawled 25 pages in 45.2 seconds",
  "metrics": {
    "total_time_seconds": 45.2,
    "pages_crawled": 25,
    "pages_failed": 0,
    "links_discovered": 156,
    "unique_domains": 12,
    "start_time": "2024-01-15T10:30:00",
    "end_time": "2024-01-15T10:30:45",
    "crawl_depth_reached": 2
  },
  "discovered_links": [...],
  "page_contents": [...],
  "social_media_handles": {
    "twitter": [
      {
        "url": "https://twitter.com/example",
        "username": "example"
      }
    ],
    "github": [
      {
        "url": "https://github.com/example-org",
        "username": "example-org"
      }
    ]
  },
  "blog_links": [...],
  "errors": []
}
```

### GET /health

Health check endpoint.

### GET /

API information and available endpoints.

## Configuration

The API supports the following parameters:

- `url`: Target URL or domain to scrape
- `max_depth`: Maximum crawling depth (1-5)
- `max_pages`: Maximum number of pages to crawl (1-200)
- `max_concurrent`: Maximum concurrent requests (1-20)
- `include_social_media`: Whether to extract social media links
- `include_external_links`: Whether to include external links
- `follow_internal_links`: Whether to follow and crawl internal links
- `chunk_size`: Size of content chunks in characters (1000-10000)
- `extract_metadata`: Whether to extract additional metadata

## Response Data

The API returns comprehensive data including:

1. **Discovered Links**: All links found with classification (internal, external, social media, blog, download)
2. **Page Contents**: Markdown content organized into intelligent chunks
3. **Social Media Handles**: Extracted handles for major platforms
4. **Blog Links**: Specific blog and news article links
5. **Performance Metrics**: Detailed timing and crawling statistics
6. **Error Information**: Any errors encountered during crawling

## Usage Examples

### Basic Website Scraping
```bash
curl -X POST "http://localhost:8000/scrape" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com", "max_depth": 1}'
```

### Deep Crawling with Social Media Extraction
```bash
curl -X POST "http://localhost:8000/scrape" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://company.com",
    "max_depth": 3,
    "max_pages": 100,
    "include_social_media": true,
    "follow_internal_links": true
  }'
```

## Deployment

The API can be deployed using Docker:

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["python", "start_api.py"]
```

## Notes

- The API is designed for third-party integration
- No AI processing is performed - returns raw scraped data
- Concurrent crawling is memory-adaptive
- Supports major social media platforms
- Handles various link types and file downloads
- Provides comprehensive error handling and metrics