"""
FastAPI Web Scraping Service

A comprehensive web scraping API that crawls websites and extracts content, links,
and metadata. Built on top of Crawl4AI for robust website crawling.
"""
import asyncio
import time
from datetime import datetime
from typing import List, Dict, Any, Optional, Set
from urllib.parse import urlparse, urljoin, urldefrag
import re
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl, Field, validator
import uvicorn

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode, MemoryAdaptiveDispatcher
from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator
from crawl4ai.content_filter_strategy import PruningContentFilter

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events."""
    # Startup
    global global_crawler
    browser_config = BrowserConfig(
        headless=True,
        verbose=False
    )
    global_crawler = AsyncWebCrawler(config=browser_config)
    await global_crawler.start()
    
    yield
    
    # Shutdown
    if global_crawler:
        await global_crawler.close()

# Initialize FastAPI app with lifespan
app = FastAPI(
    title="Web Scraping API",
    description="A comprehensive web scraping service that crawls websites and extracts content, links, and metadata",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global crawler instance (initialized on startup)
global_crawler: Optional[AsyncWebCrawler] = None


# Pydantic models for API
class ScrapeRequest(BaseModel):
    """Request model for web scraping"""
    url: HttpUrl = Field(..., description="The URL or domain to scrape")
    max_depth: int = Field(default=2, ge=1, le=5, description="Maximum crawling depth (1-5)")
    max_pages: int = Field(default=50, ge=1, le=200, description="Maximum number of pages to crawl")
    max_concurrent: int = Field(default=10, ge=1, le=20, description="Maximum concurrent requests")
    include_social_media: bool = Field(default=True, description="Whether to extract social media links")
    include_external_links: bool = Field(default=True, description="Whether to include external links")
    follow_internal_links: bool = Field(default=True, description="Whether to follow and crawl internal links")
    chunk_size: int = Field(default=5000, ge=1000, le=10000, description="Size of content chunks in characters")
    extract_metadata: bool = Field(default=True, description="Whether to extract additional metadata")
    # Markdown generation controls
    markdown_ignore_links: bool = Field(default=False, description="Ignore links in generated markdown")
    markdown_skip_internal_links: bool = Field(default=True, description="Drop internal anchor links")
    markdown_ignore_images: bool = Field(default=True, description="Remove image references from markdown")
    markdown_body_width: int = Field(default=0, ge=0, description="Line wrap width; 0 disables wrapping")
    # Content pruning/filtering controls
    content_filter_threshold: float = Field(default=0.5, ge=0.0, le=1.0, description="Pruning threshold for low-density content")
    content_filter_threshold_type: str = Field(default="fixed", description="Pruning threshold type (e.g., fixed)")
    content_filter_min_word_threshold: int = Field(default=50, ge=0, description="Discard blocks shorter than this many words")
    # HTML cleanup / page gating
    excluded_tags: List[str] = Field(default_factory=lambda: ["nav", "footer", "header"], description="HTML tags to strip from pages")
    word_count_threshold: int = Field(default=10, ge=0, description="Skip pages with too little content")
    # Result formatting preference
    prefer_fit_markdown: bool = Field(default=True, description="If available, return fit_markdown instead of raw")
    # Page load / rendering behavior
    magic: bool = Field(default=True, description="Enable Crawl4AI magic mode for robust extraction")
    remove_overlay_elements: bool = Field(default=True, description="Remove overlays/popups from the page before extraction")
    wait_for: Optional[str] = Field(default="css:main, article, #content", description="Selector or condition to wait for before scraping")
    page_timeout: int = Field(default=60000, ge=0, description="Page load timeout in milliseconds")
    delay_before_return_html: float = Field(default=2.0, ge=0.0, description="Additional delay (seconds) after load before returning HTML")
    
    @validator('url')
    def validate_url(cls, v):
        """Validate and normalize URL"""
        url_str = str(v)
        if not url_str.startswith(('http://', 'https://')):
            url_str = 'https://' + url_str
        return url_str


class LinkInfo(BaseModel):
    """Information about a discovered link"""
    url: str
    text: str
    link_type: str  # 'internal', 'external', 'social_media', 'blog', 'download', etc.
    domain: str
    is_crawled: bool = False


class PageContent(BaseModel):
    """Content of a crawled page"""
    url: str
    title: str = ""  # Default to empty string instead of None
    markdown_content: str = ""  # Default to empty string
    word_count: int
    char_count: int
    headers: List[str] = []
    metadata: Dict[str, Any] = {}


class ScrapeMetrics(BaseModel):
    """Performance and execution metrics"""
    total_time_seconds: float
    pages_crawled: int
    pages_failed: int
    links_discovered: int
    unique_domains: int
    start_time: datetime
    end_time: datetime
    crawl_depth_reached: int


class ScrapeResponse(BaseModel):
    """Complete response from scraping operation"""
    success: bool
    message: str
    metrics: ScrapeMetrics
    discovered_links: List[LinkInfo]
    page_contents: List[PageContent]
    social_media_handles: Dict[str, List[Dict[str, str]]] = {}
    blog_links: List[str] = []
    errors: List[str] = []


# Utility functions
def normalize_url(url: str) -> str:
    """
    Normalize URL by removing fragment, trailing slash, and converting to lowercase.
    This ensures consistent URL comparison throughout the application.
    """
    # Remove fragment and normalize
    clean_url = urldefrag(url)[0]
    # Remove trailing slash except for root paths
    if clean_url.endswith('/') and clean_url.count('/') > 2:
        clean_url = clean_url.rstrip('/')
    return clean_url.lower()


def smart_chunk_markdown(text: str, chunk_size: int = 5000) -> List[str]:
    """Split text into chunks, respecting code blocks and paragraphs."""
    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        # Calculate end position
        end = start + chunk_size

        # If we're at the end of the text, just take what's left
        if end >= text_length:
            chunks.append(text[start:].strip())
            break

        # Try to find a code block boundary first (```)
        chunk = text[start:end]
        code_block = chunk.rfind('```')
        if code_block != -1 and code_block > chunk_size * 0.3:
            end = start + code_block

        # If no code block, try to break at a paragraph
        elif '\n\n' in chunk:
            # Find the last paragraph break
            last_break = chunk.rfind('\n\n')
            if last_break > chunk_size * 0.3:  # Only break if we're past 30% of chunk_size
                end = start + last_break

        # If no paragraph break, try to break at a sentence
        elif '. ' in chunk:
            # Find the last sentence break
            last_period = chunk.rfind('. ')
            if last_period > chunk_size * 0.3:  # Only break if we're past 30% of chunk_size
                end = start + last_period + 1

        # Extract chunk and clean it up
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        # Move start position for next chunk
        start = end

    return chunks


def extract_section_info(chunk: str) -> Dict[str, Any]:
    """Extract headers and stats from a chunk."""
    headers = re.findall(r'^(#+)\s+(.+)$', chunk, re.MULTILINE)
    header_list = [h[1] for h in headers] if headers else []

    return {
        "headers": header_list,
        "char_count": len(chunk),
        "word_count": len(chunk.split())
    }


def extract_social_media_links(links: List[Dict[str, str]]) -> Dict[str, List[Dict[str, str]]]:
    """Extract social media links with complete URLs and usernames."""
    social_media_patterns = {
        'twitter': [r'(https?://)?(twitter\.com/[^/\?\s]+)', r'(https?://)?(x\.com/[^/\?\s]+)'],
        'x': [r'(https?://)?(x\.com/[^/\?\s]+)'],
        'facebook': [r'(https?://)?(facebook\.com/[^/\?\s]+)', r'(https?://)?(fb\.com/[^/\?\s]+)'],
        'instagram': [r'(https?://)?(instagram\.com/[^/\?\s]+)'],
        'linkedin': [r'(https?://)?(linkedin\.com/in/[^/\?\s]+)', r'(https?://)?(linkedin\.com/company/[^/\?\s]+)'],
        'github': [r'(https?://)?(github\.com/[^/\?\s]+)'],
        'youtube': [r'(https?://)?(youtube\.com/[^/\?\s]+)', r'(https?://)?(youtu\.be/[^/\?\s]+)'],
        'tiktok': [r'(https?://)?(tiktok\.com/@?[^/\?\s]+)'],
        'discord': [r'(https?://)?(discord\.gg/[^/\?\s]+)', r'(https?://)?(discord\.com/invite/[^/\?\s]+)'],
        'reddit': [r'(https?://)?(reddit\.com/r/[^/\?\s]+)', r'(https?://)?(reddit\.com/u/[^/\?\s]+)'],
        'telegram': [r'(https?://)?(t\.me/[^/\?\s]+)', r'(https?://)?(telegram\.me/[^/\?\s]+)']
    }
    
    social_handles = {}
    seen_urls = set()
    
    for link in links:
        original_url = link.get('href', '').strip()
        if not original_url or original_url in seen_urls:
            continue
            
        # Normalize URL for checking
        url = original_url.lower()
        
        for platform, patterns in social_media_patterns.items():
            for pattern in patterns:
                match = re.search(pattern, url, re.IGNORECASE)
                if match:
                    # Get the matched URL part (without protocol if it was optional)
                    matched_url = match.group(2) if match.group(1) is None else match.group(0)
                    
                    # Ensure URL has protocol
                    if not matched_url.startswith(('http://', 'https://')):
                        full_url = 'https://' + matched_url
                    else:
                        full_url = matched_url
                    
                    # Extract username from the URL
                    username_patterns = {
                        'twitter': r'(?:twitter\.com|x\.com)/(@?[^/\?\s]+)',
                        'facebook': r'facebook\.com/([^/\?\s]+)',
                        'instagram': r'instagram\.com/([^/\?\s]+)',
                        'linkedin': r'linkedin\.com/(?:in|company)/([^/\?\s]+)',
                        'github': r'github\.com/([^/\?\s]+)',
                        'youtube': r'youtube\.com/([^/\?\s]+)',
                        'tiktok': r'tiktok\.com/@?([^/\?\s]+)',
                        'discord': r'discord\.(?:gg|com/invite)/([^/\?\s]+)',
                        'reddit': r'reddit\.com/[ru]/([^/\?\s]+)',
                        'telegram': r't(?:elegram)?\.me/([^/\?\s]+)'
                    }
                    
                    username = "unknown"
                    if platform in username_patterns:
                        username_match = re.search(username_patterns[platform], full_url, re.IGNORECASE)
                        if username_match:
                            username = username_match.group(1).replace('@', '')
                    
                    if platform not in social_handles:
                        social_handles[platform] = []
                    
                    # Create entry with both URL and username
                    social_entry = {
                        'url': full_url,
                        'username': username
                    }
                    
                    # Check if this exact entry already exists
                    if not any(entry['url'] == full_url for entry in social_handles[platform]):
                        social_handles[platform].append(social_entry)
                        seen_urls.add(original_url)
                    
                    break  # Found a match for this platform, no need to check other patterns
    
    return social_handles


def classify_link(url: str, base_domain: str) -> str:
    """Classify a link by its type."""
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    path = parsed.path.lower()
    
    # Social media platforms
    social_platforms = ['twitter.com', 'x.com', 'facebook.com', 'fb.com', 'instagram.com',
                       'linkedin.com', 'github.com', 'youtube.com', 'youtu.be', 
                       'tiktok.com', 'discord.gg', 'discord.com', 'reddit.com',
                       't.me', 'telegram.me']
    
    if any(platform in domain for platform in social_platforms):
        return 'social_media'
    
    # Blog indicators
    blog_indicators = ['blog', 'news', 'post', 'article', 'press']
    if any(indicator in path for indicator in blog_indicators):
        return 'blog'
    
    # Download links
    download_extensions = ['.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', 
                          '.zip', '.rar', '.tar', '.gz', '.exe', '.dmg', '.pkg']
    if any(path.endswith(ext) for ext in download_extensions):
        return 'download'
    
    # Internal vs external
    if domain == base_domain or domain.endswith('.' + base_domain):
        return 'internal'
    else:
        return 'external'


def extract_all_links(html_links: Dict[str, List[Dict]], base_url: str) -> List[LinkInfo]:
    """Extract and classify all links from crawl results."""
    base_domain = urlparse(base_url).netloc.lower()
    all_links = []
    seen_urls = set()
    
    # Process internal links
    for link in html_links.get('internal', []):
        url = link.get('href', '')
        text = link.get('text', '').strip()
        
        if url and url not in seen_urls:
            seen_urls.add(url)
            link_type = classify_link(url, base_domain)
            all_links.append(LinkInfo(
                url=url,
                text=text,
                link_type=link_type,
                domain=urlparse(url).netloc
            ))
    
    # Process external links
    for link in html_links.get('external', []):
        url = link.get('href', '')
        text = link.get('text', '').strip()
        
        if url and url not in seen_urls:
            seen_urls.add(url)
            link_type = classify_link(url, base_domain)
            all_links.append(LinkInfo(
                url=url,
                text=text,
                link_type=link_type,
                domain=urlparse(url).netloc
            ))
    
    return all_links


def _get_markdown_text(markdown_obj: Any, prefer_fit: bool = True) -> str:
    """Return a normalized markdown string, preferring fit_markdown when available."""
    if markdown_obj is None:
        return ""
    # Prefer structured object's fit_markdown
    if prefer_fit and hasattr(markdown_obj, "fit_markdown"):
        text = getattr(markdown_obj, "fit_markdown")
        if isinstance(text, str):
            return text
    # If it's already a string
    if isinstance(markdown_obj, str):
        return markdown_obj
    # Fallback to common attribute name
    if hasattr(markdown_obj, "markdown") and isinstance(getattr(markdown_obj, "markdown"), str):
        return getattr(markdown_obj, "markdown")
    # Last resort stringify
    return str(markdown_obj)


async def crawl_single_page(
    crawler: AsyncWebCrawler,
    url: str,
    run_config: Optional[CrawlerRunConfig] = None,
    prefer_fit_markdown: bool = True,
) -> Dict[str, Any]:
    """Crawl a single page and return its content and links."""
    try:
        if run_config is None:
            run_config = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, stream=False)
        # Enforce an explicit asyncio-level timeout using page_timeout (ms) when available
        timeout_sec = None
        if hasattr(run_config, "page_timeout") and run_config.page_timeout:
            # Convert ms -> sec and add a small buffer
            timeout_sec = max(run_config.page_timeout / 1000.0, 1.0)

        try:
            if timeout_sec:
                result = await asyncio.wait_for(crawler.arun(url=url, config=run_config), timeout=timeout_sec)
            else:
                result = await crawler.arun(url=url, config=run_config)
        except asyncio.TimeoutError:
            return {
                'url': url,
                'title': '',
                'markdown': '',
                'links': {},
                'success': False,
                'error': f"Skipped (page load exceeded {timeout_sec:.1f}s timeout)"
            }
        
        if result.success and result.markdown:
            return {
                'url': url,
                'title': result.metadata.get('title', '') if result.metadata else '',
                'markdown': _get_markdown_text(result.markdown, prefer_fit_markdown),
                'links': result.links or {},
                'success': True,
                'error': None
            }
        else:
            # Provide more specific error messages
            error_msg = result.error_message or 'Unknown error'
            if 'ERR_NAME_NOT_RESOLVED' in error_msg:
                error_msg = f"DNS resolution failed for {url}. Please check the URL and network connectivity."
            elif 'ERR_CONNECTION_REFUSED' in error_msg:
                error_msg = f"Connection refused to {url}. The server may be down or unreachable."
            elif 'ERR_INTERNET_DISCONNECTED' in error_msg:
                error_msg = f"Internet connection lost while accessing {url}."
            
            return {
                'url': url,
                'title': '',
                'markdown': '',
                'links': {},
                'success': False,
                'error': error_msg
            }
    except Exception as e:
        error_msg = str(e)
        # Handle common network errors
        if 'ERR_NAME_NOT_RESOLVED' in error_msg:
            error_msg = f"DNS resolution failed for {url}. Please check the URL and network connectivity."
        elif 'timeout' in error_msg.lower():
            error_msg = f"Timeout while accessing {url}. The server may be slow or unreachable."
        
        return {
            'url': url,
            'title': '',
            'markdown': '',
            'links': {},
            'success': False,
            'error': error_msg
        }


async def crawl_multiple_pages(
    crawler: AsyncWebCrawler,
    urls: List[str],
    max_concurrent: int = 10,
    run_config: Optional[CrawlerRunConfig] = None,
    prefer_fit_markdown: bool = True,
) -> List[Dict[str, Any]]:
    """Crawl multiple pages in parallel."""
    try:
        crawl_config = run_config or CrawlerRunConfig(cache_mode=CacheMode.BYPASS, stream=False)
        dispatcher = MemoryAdaptiveDispatcher(
            memory_threshold_percent=70.0,
            check_interval=1.0,
            max_session_permit=max_concurrent
        )

        results = await crawler.arun_many(urls=urls, config=crawl_config, dispatcher=dispatcher)
        
        processed_results = []
        for result in results:
            processed_results.append({
                'url': result.url,
                'title': result.metadata.get('title', '') if result.metadata else '',
                'markdown': _get_markdown_text(result.markdown, prefer_fit_markdown) if result.success else '',
                'links': result.links if result.success else {},
                'success': result.success,
                'error': result.error_message if not result.success else None
            })
        
        return processed_results
    except Exception as e:
        return [{'url': url, 'title': '', 'markdown': '', 'links': {}, 'success': False, 'error': str(e)} for url in urls]


async def crawl_recursive_internal_links(
    crawler: AsyncWebCrawler,
    start_urls: List[str],
    max_depth: int = 3,
    max_pages: int = 50,
    max_concurrent: int = 10,
    run_config: Optional[CrawlerRunConfig] = None,
    prefer_fit_markdown: bool = True,
) -> List[Dict[str, Any]]:
    """Recursively crawl internal and subdomain links from start URLs up to a maximum depth."""
    run_config = run_config or CrawlerRunConfig(cache_mode=CacheMode.BYPASS, stream=False)
    dispatcher = MemoryAdaptiveDispatcher(
        memory_threshold_percent=70.0,
        check_interval=1.0,
        max_session_permit=max_concurrent
    )

    visited = set()
    results_dict = {}  # Use dict to store results by URL to prevent duplicates
    pages_crawled = 0

    if not start_urls:
        return []

    # Determine the base domain from the first start URL to define crawl boundary
    first_url_netloc = urlparse(start_urls[0]).netloc.lower()
    if first_url_netloc.startswith('www.'):
        base_domain = first_url_netloc[4:]
    else:
        base_domain = first_url_netloc

    current_urls = set([normalize_url(u) for u in start_urls])

    for depth in range(max_depth):
        if pages_crawled >= max_pages:
            break

        urls_to_crawl = []
        for url in current_urls:
            norm_url = normalize_url(url)
            if norm_url not in visited:
                urls_to_crawl.append(norm_url)

        remaining_pages = max_pages - pages_crawled
        urls_to_crawl = urls_to_crawl[:remaining_pages]

        if not urls_to_crawl:
            break

        for url in urls_to_crawl:
            visited.add(url)

        results = await crawler.arun_many(urls=urls_to_crawl, config=run_config, dispatcher=dispatcher)
        next_level_urls = set()

        for result in results:
            norm_url = normalize_url(result.url)

            if norm_url not in results_dict:
                pages_crawled += 1
                result_data = {
                    'url': norm_url,
                    'title': result.metadata.get('title', '') if result.metadata else '',
                    'markdown': _get_markdown_text(result.markdown, prefer_fit_markdown) if result.success else '',
                    'links': result.links if result.success else {},
                    'success': result.success,
                    'error': result.error_message if not result.success else None,
                    'depth': depth
                }
                results_dict[norm_url] = result_data

            if (norm_url in results_dict and
                results_dict[norm_url]['success'] and
                results_dict[norm_url]['links'] and
                pages_crawled < max_pages):
                
                # Consider all links, not just internal, to handle subdomains correctly
                all_page_links = (results_dict[norm_url]['links'].get("internal", []) +
                                  results_dict[norm_url]['links'].get("external", []))

                for link in all_page_links:
                    href = link.get("href")
                    if not href:
                        continue
                    
                    # urljoin handles both absolute and relative links
                    next_url_absolute = urljoin(result.url, href)
                    next_url = normalize_url(next_url_absolute)
                    
                    try:
                        link_domain = urlparse(next_url).netloc.lower()
                    except Exception:
                        continue # Skip malformed URLs

                    # Check if the link is within the same base domain (including subdomains)
                    if (link_domain == base_domain or link_domain.endswith('.' + base_domain)):
                        if (next_url not in visited and
                            next_url not in next_level_urls and
                            len(next_level_urls) + pages_crawled < max_pages):
                            next_level_urls.add(next_url)

        current_urls = next_level_urls

        if pages_crawled >= max_pages:
            break

    return list(results_dict.values())


# API endpoints
@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "message": "Web Scraping API",
        "version": "1.0.0",
        "endpoints": {
            "docs": "/docs",
            "redoc": "/redoc",
            "scrape": "/scrape",
            "health": "/health"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "crawler_status": "ready" if global_crawler else "not_initialized"
    }


@app.post("/scrape", response_model=ScrapeResponse)
async def scrape_website(request: ScrapeRequest, background_tasks: BackgroundTasks):
    """
    Scrape a website and return comprehensive content and link information.
    
    This endpoint crawls the specified website, following internal links up to the
    specified depth, and returns all content, discovered links, social media handles,
    and performance metrics.
    """
    if not global_crawler:
        raise HTTPException(status_code=500, detail="Crawler not initialized")
    
    start_time = datetime.now()
    errors = []
    
    try:
        # Build Markdown generator and run configuration from request params
        md_generator = DefaultMarkdownGenerator(
            content_filter=PruningContentFilter(
                threshold=request.content_filter_threshold,
                threshold_type=request.content_filter_threshold_type,
                min_word_threshold=request.content_filter_min_word_threshold,
            ),
            options={
                "ignore_links": request.markdown_ignore_links,
                "skip_internal_links": request.markdown_skip_internal_links,
                "ignore_images": request.markdown_ignore_images,
                "body_width": request.markdown_body_width,
            },
        )

        run_config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            stream=False,
            markdown_generator=md_generator,
            excluded_tags=request.excluded_tags,
            exclude_external_links=not request.include_external_links,
            exclude_social_media_links=not request.include_social_media,
            word_count_threshold=request.word_count_threshold,
            # New advanced loading controls
            magic=request.magic,
            remove_overlay_elements=request.remove_overlay_elements,
            wait_for=request.wait_for,
            page_timeout=request.page_timeout,
            delay_before_return_html=request.delay_before_return_html,
        )

        # Start with the initial URL, normalized
        start_urls = [normalize_url(str(request.url))]
        
        # Perform the crawling based on request parameters
        if request.follow_internal_links and request.max_depth > 1:
            crawl_results = await crawl_recursive_internal_links(
                global_crawler,
                start_urls,
                max_depth=request.max_depth,
                max_pages=request.max_pages,
                max_concurrent=request.max_concurrent,
                run_config=run_config,
                prefer_fit_markdown=request.prefer_fit_markdown,
            )
        else:
            # Just crawl the single page or specified pages
            crawl_results = await crawl_multiple_pages(
                global_crawler, 
                start_urls, 
                max_concurrent=request.max_concurrent,
                run_config=run_config,
                prefer_fit_markdown=request.prefer_fit_markdown,
            )
        
        end_time = datetime.now()
        
        # Process results (now guaranteed to be unique from crawling functions)
        all_links = []
        page_contents = []
        social_handles = {}
        blog_links = []
        pages_crawled = 0
        pages_failed = 0
        unique_domains = set()
        max_depth_reached = 0
        
        for result in crawl_results:
            if result['success']:
                pages_crawled += 1
                max_depth_reached = max(max_depth_reached, result.get('depth', 0))
                
                # Extract and classify links
                if result['links']:
                    page_links = extract_all_links(result['links'], str(request.url))
                    all_links.extend(page_links)
                    
                    # Extract social media handles
                    if request.include_social_media:
                        page_social = extract_social_media_links(
                            result['links'].get('internal', []) + result['links'].get('external', [])
                        )
                        for platform, handles in page_social.items():
                            if platform not in social_handles:
                                social_handles[platform] = []
                            # Merge new handles with existing ones, avoiding duplicates
                            existing_urls = {entry['url'] for entry in social_handles[platform]}
                            for handle in handles:
                                if handle['url'] not in existing_urls:
                                    social_handles[platform].append(handle)
                    
                    # Extract blog links
                    for link in page_links:
                        if link.link_type == 'blog' and link.url not in blog_links:
                            blog_links.append(link.url)
                        unique_domains.add(link.domain)
                
                # Process full page content (no chunking)
                if result['markdown']:
                    content_info = extract_section_info(result['markdown'])
                    page_content = PageContent(
                        url=result['url'],
                        title=result['title'] or "",
                        markdown_content=result['markdown'] or "",
                        word_count=content_info['word_count'],
                        char_count=content_info['char_count'],
                        headers=content_info['headers'],
                        metadata={
                            'depth': result.get('depth', 0),
                            'crawl_timestamp': start_time.isoformat()
                        } if request.extract_metadata else {}
                    )
                    page_contents.append(page_content)
            else:
                pages_failed += 1
                if result['error']:
                    errors.append(f"Failed to crawl {result['url']}: {result['error']}")
        
        # Remove duplicate links using normalized URLs
        unique_links = {}
        for link in all_links:
            normalized_url = normalize_url(link.url)
            if normalized_url not in unique_links:
                # Update the link URL to use normalized version
                link.url = normalized_url
                unique_links[normalized_url] = link
        all_links = list(unique_links.values())

        # Mark which discovered links were crawled
        crawled_url_set = {normalize_url(pc.url) for pc in page_contents}
        for link in all_links:
            if normalize_url(link.url) in crawled_url_set:
                link.is_crawled = True
        
        # Create metrics
        total_time = (end_time - start_time).total_seconds()
        metrics = ScrapeMetrics(
            total_time_seconds=total_time,
            pages_crawled=pages_crawled,
            pages_failed=pages_failed,
            links_discovered=len(all_links),
            unique_domains=len(unique_domains),
            start_time=start_time,
            end_time=end_time,
            crawl_depth_reached=max_depth_reached
        )
        
        # Final validation: ensure no duplicate URLs in page_contents and normalize URLs
        seen_content_urls = set()
        filtered_page_contents = []
        url_chunk_counts = {}  # Track chunks per URL for debugging
        
        for content in page_contents:
            normalized_content_url = normalize_url(content.url)
            content.url = normalized_content_url  # Update to normalized URL
            
            # Track chunk counts per URL
            if normalized_content_url not in url_chunk_counts:
                url_chunk_counts[normalized_content_url] = 0
            url_chunk_counts[normalized_content_url] += 1
            
            # Keep all chunks from the same URL, but track unique URLs
            filtered_page_contents.append(content)
            seen_content_urls.add(normalized_content_url)
        
        page_contents = filtered_page_contents
        unique_content_urls = seen_content_urls
        
        # Add debugging info to error messages if there are issues
        if len(crawl_results) > len(unique_content_urls):
            errors.append(f"DEBUG: Found {len(crawl_results)} crawl results but only {len(unique_content_urls)} unique URLs")
            duplicate_urls = [result['url'] for result in crawl_results]
            url_counts = {}
            for url in duplicate_urls:
                normalized = normalize_url(url)
                url_counts[normalized] = url_counts.get(normalized, 0) + 1
            duplicates = [url for url, count in url_counts.items() if count > 1]
            if duplicates:
                errors.append(f"DEBUG: Duplicate URLs in crawl results: {duplicates}")
        
        return ScrapeResponse(
            success=True,
            message=f"Successfully crawled {pages_crawled} unique pages ({len(unique_content_urls)} unique URLs) in {total_time:.2f} seconds",
            metrics=metrics,
            discovered_links=all_links,
            page_contents=page_contents,
            social_media_handles=social_handles,
            blog_links=list(set(blog_links)),
            errors=errors
        )
        
    except Exception as e:
        end_time = datetime.now()
        total_time = (end_time - start_time).total_seconds()
        
        return ScrapeResponse(
            success=False,
            message=f"Scraping failed: {str(e)}",
            metrics=ScrapeMetrics(
                total_time_seconds=total_time,
                pages_crawled=0,
                pages_failed=1,
                links_discovered=0,
                unique_domains=0,
                start_time=start_time,
                end_time=end_time,
                crawl_depth_reached=0
            ),
            discovered_links=[],
            page_contents=[],
            social_media_handles={},
            blog_links=[],
            errors=[str(e)]
        )


if __name__ == "__main__":
    uvicorn.run(
        "main:app", 
        host="0.0.0.0", 
        port=8000, 
        reload=True,
        log_level="info"
    )