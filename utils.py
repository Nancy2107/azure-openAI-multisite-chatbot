from faq_data import faqs
from openai import AzureOpenAI
import os
from dotenv import load_dotenv
import requests
from bs4 import BeautifulSoup
from googlesearch import search
from playwright.sync_api import sync_playwright
import openai
import time

load_dotenv()

# Get the GPT model deployment name from environment
GPT_DEPLOYMENT_NAME = os.getenv("gpt-35-turbo", "gpt-35-turbo")

# Set Azure OpenAI config from environment
# openai.api_type = "azure"
# openai.api_base = os.getenv("AZURE_OPENAI_ENDPOINT")
# openai.api_version = os.getenv("AZURE_OPENAI_API_VERSION")
# openai.api_key = os.getenv("AZURE_OPENAI_API_KEY")

DEPLOYMENT_NAME = os.getenv("AZURE_GPT_DEPLOYMENT_NAME", "gpt-35-turbo")

# Target domains for multi-site search
ALLOWED_DOMAINS = {
    "NYC ACS": "nyc.gov",
    "Child Welfare": "childwelfare.gov", 
    "ACF": "acf.hhs.gov",
    "NY Courts": "nycourts.gov"
}

def get_best_faq_answer(user_question: str, client: AzureOpenAI) -> str:
    """
    Find the best FAQ answer using GPT-3.5-turbo for direct matching and response
    """
    # Create a context with all FAQ data
    faq_context = "\n".join([
        f"Q: {faq['question']}\nA: {faq['answer']}\n"
        for faq in faqs
    ])

    # Create a prompt for GPT to find the best matching FAQ
    prompt = f"""You are an ACS FAQ assistant. Based on the following FAQ database, answer the user's question.

If you find a closely related question in the FAQ database, provide the corresponding answer.
If no closely related question exists, respond with: "Sorry, I can only answer based on the official ACS FAQs. Do you want me to provide you an answer from the web?"

FAQ Database:
{faq_context}

User Question: {user_question}

Instructions:
- Only answer based on the provided FAQ database
- If the question closely matches an FAQ, provide the exact answer from the database
- If no close match exists, use the standard "Sorry" response
- Do not make up information not in the FAQ database

Answer:"""

    try:
        response = client.chat.completions.create(
            model=GPT_DEPLOYMENT_NAME,
            messages=[
                {"role": "system", "content": "You are a helpful ACS FAQ assistant. Only answer based on the provided FAQ database."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=500,
            temperature=0.1
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"Sorry, I encountered an error while processing your question. Please try again."

def summarize_with_openai(text, query):
    """
    Summarize content using Azure OpenAI
    """
    if not text or text.strip() == "":
        return "No relevant content to summarize."

    try:
        # Initialize client for the new API
        client = AzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
        )
        response = client.chat.completions.create(
            model=DEPLOYMENT_NAME,
            messages=[
                {"role": "system", "content": "You are a helpful assistant that summarizes content for questions. Keep responses concise and relevant."},
                {"role": "user", "content": f"Bas   ed on this content, provide a helpful answer to: '{query}'\n\nContent:\n{text}"}
            ],
            temperature=0.3,
            max_tokens=250
        )
        # return response['choices'][0]['message']['content'].strip()
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"Error during summarization: {e}"

def extract_content_with_playwright(url: str, max_paragraphs: int = 4) -> str:
    """
    Extract main content from a webpage using Playwright
    """
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            
            page.goto(url, timeout=15000)
            page.wait_for_timeout(2000)
            
            # Try different selectors to find main content
            content_selectors = [
                "main p",
                "article p", 
                ".content p",
                ".main-content p",
                "div[role='main'] p",
                "p"
            ]
            
            paragraphs = []
            for selector in content_selectors:
                try:
                    elements = page.locator(selector).all()
                    for element in elements:
                        text = element.inner_text().strip()
                        if len(text) > 50:
                            paragraphs.append(text)
                        if len(paragraphs) >= max_paragraphs:
                            break
                    if paragraphs:
                        break
                except:
                    continue
            
            browser.close()
            
            if paragraphs:
                return "\n\n".join(paragraphs[:max_paragraphs])
            else:
                return "No readable content found."
                
    except Exception as e:
        print(f"Error extracting from {url}: {e}")
        return "Error extracting content from the source."

def search_domain_specific(query: str, domain: str, max_results: int = 2) -> list:
    """
    Search Google for results from a specific domain
    """
    try:
        site_query = f"{query} site:{domain}"
        results = list(search(site_query, num_results=max_results))
        return results
    except Exception as e:
        print(f"Error searching {domain}: {e}")
        return []

def search_multiple_sites(query: str) -> str:
    """
    Search multiple trusted sites and return combined results
    """
    results = {}
    
    print(f"Searching multiple sites for: {query}")
    
    for site_name, domain in ALLOWED_DOMAINS.items():
        print(f"Searching {site_name} ({domain})...")
        
        # Get search results for this domain
        urls = search_domain_specific(query, domain, max_results=2)
        
        if not urls:
            results[site_name] = None
            continue
        
        # Extract content from the first result
        content = extract_content_with_playwright(urls[0])
        
        if content and content != "No readable content found.":
            try:
                summarized = summarize_with_openai(content, query)
                results[site_name] = {
                    "url": urls[0],
                    "content": summarized
                }
            except Exception as e:
                print(f"Summarization failed for {site_name}: {e}")
                results[site_name] = None
        else:
            results[site_name] = None
        
        # Add delay between searches
        time.sleep(1)
    
    # Format the final answer
    valid_results = {k: v for k, v in results.items() if v is not None}
    
    if not valid_results:
        return "No relevant information found from trusted sources."
    
    # Create formatted response
    response = "Here are relevant answers from official sources:\n\n"
    
    for i, (site_name, result) in enumerate(valid_results.items(), 1):
        response += f"**{i}. {site_name}**\n"
        response += f"🔗 {result['url']}\n"
        response += f"{result['content']}\n\n"
    
    return response

def search_google_for_answer(question: str) -> str:
    """
    Enhanced search function with multi-site capability
    """
    try:
        print(f"Starting enhanced search for: {question}")
        
        # First try multi-site search
        multi_site_result = search_multiple_sites(question)
        
        if multi_site_result and len(multi_site_result.strip()) > 100:
            return multi_site_result
        
        # Fallback to original single search method
        print("Multi-site search didn't yield sufficient results, trying fallback...")
        
        ALLOWED_SITES = ["nyc.gov", "childwelfare.gov", "acf.hhs.gov", "nycourts.gov"]
        site_query = " OR ".join([f"site:{site}" for site in ALLOWED_SITES])
        query = f"{question} {site_query}"

        search_results = list(search(query, num_results=4))
        if not search_results:
            return "No results found from trusted sources."

        result_text = "Here are relevant answers from official sources:\n\n"

        for i, link in enumerate(search_results, start=1):
            content = extract_content_with_playwright(link)
            if content.strip():
                summarized = summarize_with_openai(content, question)
                result_text += f"**{i}.** 🔗 {link}\n{summarized}\n\n"
            else:
                result_text += f"**{i}.** 🔗 {link}\nNo relevant content extracted.\n\n"

        return result_text or "No relevant information found on selected websites."

    except Exception as e:
        print(f"Error during enhanced search: {e}")
        return "Couldn't retrieve answer from web sources."

# Keep your existing functions
def generate_direct_answer(question: str) -> str:
    """
    Generate a direct answer when other methods fail
    """
    try:
        question_lower = question.lower()
        
        if any(keyword in question_lower for keyword in ['what is', 'what are', 'define', 'definition']):
            if 'acs' in question_lower:
                return """I couldn't find an exact match in the ACS FAQs. Based on the context, ACS could refer to:
 
**Possible meanings:**
• **Administration for Children's Services** - A government agency that provides child welfare services
• **American Chemical Society** - A professional organization for chemists
• **American Cancer Society** - A health organization focused on cancer research and support
• **Access Control System** - A security system for managing entry permissions
 
**For more specific information about ACS in your context, you can:**
• Contact your local ACS office directly
• Visit their official website
• Check their official documentation
• Ask a more specific question about the particular ACS service you're interested in
 
Would you like me to help you find contact information for a specific ACS organization?"""

            elif 'nyc' in question_lower and 'acs' in question_lower:
                return """I couldn't find an exact match in the ACS FAQs. For NYC ACS (Administration for Children's Services):
 
**NYC ACS Overview:**
• NYC ACS is the city agency responsible for child welfare services in New York City
• They provide child protective services, foster care, adoption services, and family support
• ACS works to ensure the safety and well-being of children and families
 
**Common Services:**
• Child protective investigations
• Foster care and adoption services
• Family support and prevention programs
• Emergency services for children in crisis
 
**For specific information:**
• Visit: nyc.gov/site/acs
• Call: 311 for general NYC services
• Emergency child abuse hotline: 1-800-342-3720
 
**Note:** This is general information. For specific questions about cases, services, or procedures, please contact NYC ACS directly through their official channels."""

        elif any(keyword in question_lower for keyword in ['how to', 'how do', 'process', 'procedure']):
            return f"""I couldn't find an exact match in the ACS FAQs for your question about "{question}".
 
**For process and procedure questions:**
• Contact ACS directly for the most accurate information
• Visit their official website for detailed guides
• Speak with a caseworker or representative
• Check their official documentation
 
**General steps for most ACS processes:**
1. Initial contact or application
2. Documentation review
3. Assessment or investigation (if applicable)
4. Service planning
5. Implementation and follow-up
 
**Important:** Procedures can vary by location and specific circumstances. Always verify information through official ACS channels."""

        else:
            return f"""I couldn't find an exact match in the ACS FAQs for your question: "{question}"
 
**To get accurate information:**
• Contact ACS directly through their official channels
• Visit their official website
• Speak with a caseworker or representative
• Check their current documentation and policies
 
**Alternative resources:**
• Local social services office
• Community organizations that work with ACS
• Legal aid societies (for legal questions)
• Professional associations related to your specific question
 
**Need immediate help?**
• For emergencies: Call 911
• For child abuse reports: Call the child abuse hotline
• For general questions: Contact your local ACS office
 
Would you like help finding contact information for your local ACS office?"""

    except Exception as e:
        return f"""I couldn't find an exact match in the ACS FAQs for your question: "{question}"
 
**For the most accurate information:**
• Contact ACS directly through their official website
• Call their main office or helpline
• Visit their local office in person
• Check their official documentation
 
**Emergency contacts:**
• For immediate child safety concerns: Call 911
• For non-emergency questions: Contact your local ACS office
 
I apologize that I couldn't provide a more specific answer. ACS policies and procedures can be complex and vary by location."""

def search_with_conversation_flow(question: str) -> dict:
    """
    Enhanced conversation flow with multiple fallback methods
    """
    try:
        # Try the enhanced search sequence
        result = search_google_for_answer(question)
        
        if result and len(result.strip()) > 50:
            return {"answer": result, "needs_confirmation": False}
        
        return {
            "answer": f"I couldn't find comprehensive information about '{question}' in the ACS FAQs or through web search. Would you like me to provide general guidance or contact information instead?",
            "needs_confirmation": True,
            "search_query": question
        }

    except Exception as e:
        return {"answer": f"Sorry, I encountered an error: {str(e)}", "needs_confirmation": False}