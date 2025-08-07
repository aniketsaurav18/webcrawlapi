#!/usr/bin/env python3
"""
Simple test script for the Web Scraping API using only standard library
"""
import json
import urllib.request
import urllib.parse
import time
from urllib.error import URLError, HTTPError


def test_health(base_url="http://localhost:9000"):
    """Test the health endpoint"""
    try:
        print("🏥 Testing health endpoint...")
        with urllib.request.urlopen(f"{base_url}/health") as response:
            data = json.loads(response.read().decode())
            print(f"✅ Health check: {data['status']}")
            return True
    except Exception as e:
        print(f"❌ Health check failed: {e}")
        return False


def test_basic_scrape(base_url="http://localhost:9000"):
    """Test basic scraping"""
    try:
        print("🔍 Testing basic scrape...")
        
        # Prepare request data
        payload = {
            "url": "https://httpbin.org/html",
            "max_depth": 1,
            "max_pages": 1,
            "follow_internal_links": False
        }
        
        # Create request
        data = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(
            f"{base_url}/scrape",
            data=data,
            headers={'Content-Type': 'application/json'}
        )
        
        start_time = time.time()
        with urllib.request.urlopen(req, timeout=60) as response:
            result = json.loads(response.read().decode())
            end_time = time.time()
            
            if result['success']:
                print(f"✅ Basic scrape completed in {end_time - start_time:.2f}s")
                print(f"   Pages crawled: {result['metrics']['pages_crawled']}")
                print(f"   Links discovered: {result['metrics']['links_discovered']}")
                print(f"   Content chunks: {len(result['page_contents'])}")
                
                # Check for duplicate URLs in content
                content_urls = [content['url'] for content in result['page_contents']]
                unique_urls = set(content_urls)
                print(f"   Unique URLs in content: {len(unique_urls)}")
                if len(content_urls) != len(unique_urls):
                    print(f"   ⚠️  WARNING: Found {len(content_urls) - len(unique_urls)} duplicate URLs!")
                    duplicates = [url for url in content_urls if content_urls.count(url) > 1]
                    print(f"   Duplicate URLs: {set(duplicates)}")
                else:
                    print("   ✅ No duplicate URLs found")
                
                # Show social media handles if found
                if result['social_media_handles']:
                    print("   Social media found:")
                    for platform, handles in result['social_media_handles'].items():
                        for handle in handles:
                            print(f"     {platform}: {handle['url']} (@{handle['username']})")
                
                return True
            else:
                print(f"❌ Scrape failed: {result['message']}")
                return False
                
    except Exception as e:
        print(f"❌ Basic scrape error: {e}")
        return False


def main():
    """Run simple tests"""
    print("🚀 Simple Web Scraping API Test")
    print("=" * 40)
    
    base_url = "http://localhost:9000"
    
    # Test 1: Health check
    health_ok = test_health(base_url)
    
    if health_ok:
        # Test 2: Basic scrape
        scrape_ok = test_basic_scrape(base_url)
        
        if scrape_ok:
            print("\n🎉 All tests passed!")
        else:
            print("\n❌ Scrape test failed")
    else:
        print("\n❌ Health check failed - make sure the API is running")
    
    print("\nFor full API documentation, visit: http://localhost:9000/docs")


if __name__ == "__main__":
    main()