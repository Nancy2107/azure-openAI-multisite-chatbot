import asyncio
from playwright.async_api import async_playwright
from googlesearch import search
from openai import AzureOpenAI
import os
from dotenv import load_dotenv
import time
import re
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import requests

load_dotenv()

# Target domains for site-specific searches
ALLOWED_DOMAINS = {
    "NYC ACS": "nyc.gov",
    "Child Welfare": "childwelfare.gov", 
    "ACF": "acf.hhs.gov",
    "NY Courts": "nycourts.gov"
}

class EnhancedContentExtractor:
    def __init__(self):
        self.client = AzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
        )
        self.deployment_name = os.getenv("AZURE_GPT_DEPLOYMENT_NAME", "gpt-35-turbo")

    def clean_text(self, text):
        """Clean and normalize text content"""
        if not text:
            return ""
        
        # Remove extra whitespace and newlines
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'\n+', '\n', text)
        
        # Remove common navigation elements
        skip_phrases = [
            "skip to main content", "skip to content", "menu", "navigation",
            "breadcrumb", "footer", "header", "sidebar", "advertisement",
            "cookie", "privacy policy", "terms of service"
        ]
        
        for phrase in skip_phrases:
            text = re.sub(re.escape(phrase), '', text, flags=re.IGNORECASE)
        
        return text.strip()

    def extract_with_requests_bs4(self, url, max_paragraphs=6):
        """Fallback method using requests and BeautifulSoup"""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style", "nav", "header", "footer"]):
                script.decompose()
            
            # Try different content selectors
            content_selectors = [
                'main', 'article', '.content', '.main-content', 
                '#content', '.entry-content', '[role="main"]'
            ]
            
            content_div = None
            for selector in content_selectors:
                content_div = soup.select_one(selector)
                if content_div:
                    break
            
            if not content_div:
                content_div = soup.find('body')
            
            if content_div:
                # Extract paragraphs
                paragraphs = []
                for p in content_div.find_all(['p', 'div', 'li']):
                    text = self.clean_text(p.get_text())
                    if len(text) > 50 and not any(skip in text.lower() for skip in ['skip to', 'menu', 'navigation']):
                        paragraphs.append(text)
                        if len(paragraphs) >= max_paragraphs:
                            break
                
                if paragraphs:
                    return '\n\n'.join(paragraphs[:max_paragraphs])
            
            return "No readable content found with BeautifulSoup"
            
        except Exception as e:
            print(f"BeautifulSoup extraction error for {url}: {e}")
            return f"Error with BeautifulSoup extraction: {str(e)}"

    async def extract_with_playwright_async(self, url, max_paragraphs=6):
        """Async Playwright content extraction"""
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                
                # Set user agent and timeout
                await page.set_extra_http_headers({
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
                })
                
                try:
                    await page.goto(url, wait_until='domcontentloaded', timeout=20000)
                    await page.wait_for_timeout(3000)
                except Exception as e:
                    await browser.close()
                    return f"Page load error: {str(e)}"
                
                # Enhanced content selectors
                content_selectors = [
                    'main p, main div, main li',
                    'article p, article div, article li',
                    '.content p, .content div, .content li',
                    '.main-content p, .main-content div, .main-content li',
                    '[role="main"] p, [role="main"] div, [role="main"] li',
                    '.entry-content p, .entry-content div, .entry-content li',
                    '#content p, #content div, #content li',
                    'p, div.text, li'  # fallback
                ]
                
                paragraphs = []
                for selector in content_selectors:
                    try:
                        elements = await page.locator(selector).all()
                        for element in elements:
                            try:
                                text = await element.inner_text()
                                text = self.clean_text(text)
                                
                                if (len(text) > 50 and 
                                    not text.lower().startswith(('skip to', 'menu', 'navigation', 'breadcrumb')) and
                                    not re.match(r'^\s*[\d\W]+\s*$', text)):  # Skip number-only or symbol-only text
                                    paragraphs.append(text)
                                    
                                if len(paragraphs) >= max_paragraphs:
                                    break
                            except:
                                continue
                        
                        if paragraphs:
                            break
                    except:
                        continue
                
                await browser.close()
                
                if paragraphs:
                    return '\n\n'.join(paragraphs[:max_paragraphs])
                else:
                    return "No readable content found with Playwright"
                    
        except Exception as e:
            print(f"Playwright async error for {url}: {e}")
            return f"Playwright error: {str(e)}"

    def extract_content_hybrid(self, url, max_paragraphs=6):
        """Hybrid approach: Try Playwright first, fallback to requests+BeautifulSoup"""
        print(f"Extracting content from: {url}")
        
        # Try async Playwright first
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            playwright_result = loop.run_until_complete(
                self.extract_with_playwright_async(url, max_paragraphs)
            )
            loop.close()
            
            if (playwright_result and 
                not playwright_result.startswith("Error") and 
                not playwright_result.startswith("No readable") and
                len(playwright_result) > 100):
                print(f"✓ Playwright extraction successful for {url}")
                return playwright_result
        except Exception as e:
            print(f"Playwright failed for {url}: {e}")
        
        # Fallback to requests + BeautifulSoup
        print(f"Trying BeautifulSoup fallback for {url}")
        bs4_result = self.extract_with_requests_bs4(url, max_paragraphs)
        
        if (bs4_result and 
            not bs4_result.startswith("Error") and 
            not bs4_result.startswith("No readable") and
            len(bs4_result) > 100):
            print(f"✓ BeautifulSoup extraction successful for {url}")
            return bs4_result
        
        print(f"✗ Both extraction methods failed for {url}")
        return "Unable to extract meaningful content from this source"
    
    def create_consolidated_summary(self, combined_content, query):
        """Create a consolidated summary from all sources"""
        if not combined_content or len(combined_content.strip()) < 50:
            return "No sufficient content found to create a summary."
    
        try:
            # More focused prompt for consolidation
            prompt = f"""Based on information from multiple official sources, provide a comprehensive, consolidated answer to: "{query}"
    
    All Source Content:
    {combined_content[:4000]}  # Limit to avoid token limits
    
    Instructions:
    1. Combine information from all sources into ONE cohesive paragraph
    2. Remove duplicate information and focus on the most important details
    3. Include specific steps, requirements, or procedures if mentioned
    4. Mention contact information or important resources
    5. Make it flow naturally as a single comprehensive answer
    6. Keep it informative but concise (aim for 150-300 words)
    
    Consolidated Answer:"""
    
            response = self.client.chat.completions.create(
                model=self.deployment_name,
                messages=[
                    {"role": "system", "content": "You are an expert at consolidating information from multiple official sources into clear, comprehensive answers. Focus on creating a single, well-structured response that combines all relevant information."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,  # Lower temperature for more consistent consolidation
                max_tokens=500
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"Consolidated summarization error: {e}")
            # Fallback: Just combine the content manually
            return f"Based on multiple official sources: {combined_content[:500]}..."
    
    def summarize_with_openai(self, text, query):
        """Enhanced summarization with better prompting"""
        if not text or len(text.strip()) < 50:
            return "No sufficient content to summarize."

        try:
            # Create a more specific prompt
            prompt = f"""Based on the following content, provide a comprehensive and informative answer to the question: "{query}"

Content:
{text[:3000]}  # Limit content to avoid token limits

Instructions:
1. Provide specific, detailed information related to the question
2. Include relevant procedures, requirements, or steps if mentioned
3. Mention contact information, websites, or resources if available
4. Keep the response informative but concise
5. If the content doesn't fully answer the question, mention what information is available

Answer:"""

            response = self.client.chat.completions.create(
                model=self.deployment_name,
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that provides detailed, accurate information based on official sources. Focus on being comprehensive and specific."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2,
                max_tokens=400
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            print(f"Summarization error: {e}")
            return f"Content found but summarization failed: {str(e)}"

    def search_domain_specific(self, query, domain, max_results=3):
        """Enhanced domain-specific search"""
        try:
            # Try multiple search variations
            search_queries = [
                f"{query} site:{domain}",
                f'"{query}" site:{domain}',
                f"{query} filetype:pdf site:{domain}",  # Also search PDFs
            ]
            
            all_results = []
            for search_query in search_queries:
                try:
                    results = list(search(search_query, num_results=max_results))
                    all_results.extend(results)
                    if len(all_results) >= max_results:
                        break
                except Exception as e:
                    print(f"Search error for query '{search_query}': {e}")
                    continue
            
            # Remove duplicates while preserving order
            unique_results = []
            seen = set()
            for result in all_results:
                if result not in seen:
                    unique_results.append(result)
                    seen.add(result)
            
            return unique_results[:max_results]
            
        except Exception as e:
            print(f"Error searching {domain}: {e}")
            return []

    def search_and_extract_enhanced(self, query):
        """Enhanced search and extraction with better error handling"""
        results = {}
        
        print(f"Starting enhanced search for: {query}")
        
        for site_name, domain in ALLOWED_DOMAINS.items():
            print(f"\n--- Searching {site_name} ({domain}) ---")
            
            # Get search results for this domain
            urls = self.search_domain_specific(query, domain, max_results=3)
            
            if not urls:
                print(f"No URLs found for {site_name}")
                results[site_name] = {"status": "no_results", "content": "No search results found"}
                continue
            
            print(f"Found {len(urls)} URLs for {site_name}")
            
            # Try extracting from multiple URLs if the first one fails
           # Try extracting from multiple URLs if the first one fails

            best_content = None

            best_url = None

            for url in urls:

                try:

                    content = self.extract_content_hybrid(url)

                    if (content and 

                        not content.startswith("Error") and 

                        not content.startswith("Unable to extract") and

                        len(content) > 100):

                        # Summarize the content

                        summarized = self.summarize_with_openai(content, query)

                        if (summarized and 

                            not summarized.startswith("Error") and 

                            len(summarized) > 50):

                            # Store raw content - we'll summarize later in format_final_response
                            best_content = content  # Keep raw content
                            best_url = url
                            print(f"✓ Successfully extracted content from {url}")
                            break

                        else:

                            print(f"✗ Summarization failed for {url}")

                    else:

                        print(f"✗ Content extraction failed for {url}")

                except Exception as e:

                    print(f"✗ Error processing {url}: {e}")

                    continue

            if best_content and best_url:

                results[site_name] = {

                    "status": "success",

                    "url": best_url,

                    "content": best_content

                }

            else:

                results[site_name] = {

                    "status": "failed",

                    "content": "Unable to extract meaningful content from available sources"

                }
 
        

                        
            # Add delay between searches
            time.sleep(2)
        
        return results

def format_final_response(self, results, query):

    """Format the final response with consolidated summary and references"""

    successful_results = {k: v for k, v in results.items() if v["status"] == "success"}

    if not successful_results:

        return f"""I searched multiple official sources for information about "{query}" but couldn't extract detailed content from any of them. This might be due to:
 
• Website access restrictions

• Content requiring JavaScript to load

• PDF documents that need special handling

• Temporary website issues
 
**Suggested next steps:**

• Try visiting the official websites directly

• Contact the organizations directly for specific information

• Check if there are official phone numbers or contact forms available
 
**Official websites to try:**

• NYC ACS: nyc.gov/site/acs

• Child Welfare Information Gateway: childwelfare.gov

• Administration for Children & Families: acf.hhs.gov"""
 
    # Combine all content for consolidated summary

    all_content = []

    source_links = []

    for site_name, result in successful_results.items():

        all_content.append(f"From {site_name}: {result['content']}")

        source_links.append(f"• **{site_name}**: {result['url']}")

    # Create consolidated summary

    combined_content = "\n\n".join(all_content)

    consolidated_summary = self.create_consolidated_summary(combined_content, query)

    # Format final response

    response = f"**Answer about '{query}':**\n\n"

    response += f"{consolidated_summary}\n\n"

    response += "**Sources:**\n"

    response += "\n".join(source_links)

    response += "\n\n**For the most current information, please visit the official websites or contact the organizations directly.**"

    return response
 

# Main function to use in your existing code
def search_google_for_answer(question: str) -> str:
    """
    Enhanced main function that replaces your existing search function
    """
    try:
        extractor = EnhancedContentExtractor()
        results = extractor.search_and_extract_enhanced(question)
        final_response = extractor.format_final_response(results, question)
        
        print(f"\n=== Final Response ===")
        print(final_response)
        
        return final_response
        
    except Exception as e:
        print(f"Error in search_google_for_answer: {e}")
        return f"Sorry, I encountered an error while searching for information about '{question}'. Please try again or contact the relevant organizations directly."

# Test function
if __name__ == "__main__":
    test_query = "how can i become a foster parent?"
    print(f"Testing with query: {test_query}")
    result = search_google_for_answer(test_query)
    print(f"\nFinal result:\n{result}")