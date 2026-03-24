import re
import os
import time
import json
import logging
import concurrent.futures
from typing import List, Optional, Callable
import requests
from bs4 import BeautifulSoup
from googlesearch import search as gsearch

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

def extract_search_terms(search_string: str) -> str:
    """
    Function Name: extract_search_terms
    Description: 
        Takes the user's free-form description of a legal case and utilizes a 
        large language model (Google Gemini) to extract the key search terms, 
        specifically the case name and the court name. It then formats these 
        terms into a Google Search query specifically targeted at the 
        indiankanoon.org domain.
    Inputs:
        - search_string (str): The raw text provided by the user, describing the case.
    Outputs:
        - str: A Google Search query string formatted like "site:indiankanoon.org [Case Name] [Court Name]".
    """
    try:
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        
        prompt = f"""
Extract only the case name and the court name from the following string.
Return ONLY a JSON object with keys "case_name" and "court_name".

String:
{search_string}
"""
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                 response_mime_type="application/json",
            )
        )
        parsed = json.loads(response.text)
        case_name = parsed.get("case_name", "")
        court_name = parsed.get("court_name", "")
        
        query = f'site:indiankanoon.org/doc/ {case_name} {court_name}'.strip()
        logger.info(f"Formed Google Search Query: {query}")
        return query
    except Exception as e:
        logger.error(f"Error extracting search terms: {e}")
        lines = search_string.split('\n')
        fallback = f"site:indiankanoon.org/doc/ {lines[0]}"
        return fallback

def perform_google_search(query: str, num_results: int = 10, start: int = 0) -> List[str]:
    """
    Function Name: perform_google_search
    Description:
        Executes a Google Search using SerpApi to reliably find 
        links matching the generated query without getting blocked.
    Inputs:
        - query (str): The search query to execute on Google.
        - num_results (int): The maximum number of search results to retrieve (default is 10).
        - start (int): The offset for search results pagination (default is 0).
    Outputs:
        - List[str]: A list of URL strings returned from the first page of Google Search results.
    """
    urls = []
    try:
        logger.info(f"Searching google via SerpApi for: {query} (offset: {start})")
        api_key = os.getenv("SERPAPI_KEY")
        if not api_key:
            logger.error("SERPAPI_KEY environment variable not found.")
            from dotenv import load_dotenv
            load_dotenv()
            api_key = os.getenv("SERPAPI_KEY")
            
        params = {
            "engine": "google",
            "q": query,
            "num": num_results,
            "start": start,
            "api_key": api_key,
            "hl": "en"
        }
        res = requests.get("https://serpapi.com/search", params=params, timeout=15)
        res.raise_for_status()
        
        data = res.json()
        for result in data.get("organic_results", []):
            link = result.get("link")
            if link:
                urls.append(link)
                
    except Exception as e:
        logger.error(f"Google Search error: {e}")
        
    return urls

def filter_kanoon_links(urls: List[str]) -> List[str]:
    """
    Function Name: filter_kanoon_links
    Description:
        Filters a list of URLs, retaining only those that match the exact structure 
        of an Indian Kanoon document page. If a URL contains the 'future.' or 'www.' 
        subdomain, it automatically normalizes it to the standard root domain.
    Inputs:
        - urls (List[str]): A list of URL strings to be filtered.
    Outputs:
        - List[str]: A filtered and deduplicated list of normalized URL strings.
    """
    pattern = re.compile(r"^https://(www\.|future\.)?indiankanoon\.org/doc/\d+/?$")
    filtered = []
    
    for url in urls:
        if pattern.match(url):
            # Normalize 'future.' or 'www.' out of the domain
            normalized_url = url.replace("future.indiankanoon.org", "indiankanoon.org")
            normalized_url = normalized_url.replace("www.indiankanoon.org", "indiankanoon.org")
            filtered.append(normalized_url)
            
    # Deduplicate in case normalizations result in matching roots
    unique_filtered = list(dict.fromkeys(filtered))
    
    logger.info(f"Filtered to {len(unique_filtered)} Kanoon URLs: {unique_filtered}")
    return unique_filtered

def scrape_judgment_text(url: str) -> str:
    """
    Function Name: scrape_judgment_text
    Description:
        Takes a valid Indian Kanoon document URL, fetches the HTML content, and extracts
        the main judgment text. It specifically targets the `<div class="judgments">` 
        element which reliably contains the court's text.
    Inputs:
        - url (str): The uniform resource locator of the Indian Kanoon judgment.
    Outputs:
        - str: The extracted text content from the judgment, truncated to 15,000 characters to save memory.
               If parsing fails, returns an empty string or the fallback page text.
    """
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) CitationFinderBot/1.0'}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        
        judgments_div = soup.select_one("div.judgments")
        if judgments_div:
            text = judgments_div.get_text(" ", strip=True)
            return text[:25000] # Provide enough text for accurate matching
        else:
            return soup.get_text(" ", strip=True)[:25000]
    except Exception as e:
        logger.error(f"Scrape error for {url}: {e}")
        return ""

def check_match(search_string: str, text: str, url: str, client: genai.Client) -> bool:
    """
    Function Name: check_match
    Description:
        Compares the user's original case description against the scraped text of a judgment.
        It uses an LLM to reliably determine if the text is a 100% accurate match to the case described.
    Inputs:
        - search_string (str): The original description and requirements provided by the user.
        - text (str): The raw text extracted from the scraped Indian Kanoon web page.
        - url (str): The URL of the page being verified (mostly for logging purposes).
        - client (genai.Client): An instantiated Google GenAI client used to request predictions.
    Outputs:
        - bool: Returns True if the LLM confidently determines the case is a 100% match, False otherwise.
    """
    if not text:
        return False
        
    try:
        prompt = f"""
You are an expert legal assistant. 
Does the provided judgment text belong to the EXACT case described in the search_string?
The match must be 100% certain based on parties, courts, or descriptions.

Search String describing the case:
{search_string}

Extracted Judgment Text (abridged):
{text[:12000]}

Return ONLY a JSON object with:
"is_match": true or false
"reason": brief explanation
"""
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                 response_mime_type="application/json",
            )
        )
        parsed = json.loads(response.text)
        is_match = bool(parsed.get("is_match", False))
        logger.info(f"Match check for {url}: {is_match} - {parsed.get('reason','')}")
        return is_match
    except Exception as e:
        logger.error(f"Error checking match for {url}: {e}")
        return False

def parallel_scrape_and_match(search_string: str, urls: List[str], yield_callback: Callable = None) -> Optional[str]:
    """
    Function Name: parallel_scrape_and_match
    Description:
        Takes a list of Indian Kanoon URLs, assigns a background thread to scrape and process
        each one concurrently, and feeds the resulting text to the LLM verification function. 
        It halts execution and cancels remaining threads the moment a 100% match is found.
    Inputs:
        - search_string (str): The original case description to match against.
        - urls (List[str]): A list of filtered indiankanoon.org URLs pointing to cases.
        - yield_callback (Callable): An optional callback function to stream logs in real-time.
    Outputs:
        - Optional[str]: The exact string URL of the matched case if found, or None if no case matched exactly.
    """
    if not urls:
        return None
        
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    found_url = None
    
    # We will use ThreadPoolExecutor to scrape and evaluate in parallel
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(10, len(urls))) as executor:
        # submit all scraping tasks mapping future to url
        future_to_url = {executor.submit(scrape_judgment_text, url): url for url in urls}
        
        for future in concurrent.futures.as_completed(future_to_url):
            url = future_to_url[future]
            try:
                # Retrieve the scraped text
                text = future.result()
                
                if yield_callback and text:
                    yield_callback(f'{{"type": "log", "message": "Scraped {url} ({len(text)} chars). Checking match..."}}')
                elif yield_callback and not text:
                    yield_callback(f'{{"type": "log", "message": "Failed to scrape {url}."}}')
                
                # Check match if text exists
                if text:
                    is_match = check_match(search_string, text, url, client)
                    if is_match:
                        if yield_callback:
                             yield_callback(f'{{"type": "log", "message": "✅ 100% MATCH FOUND at {url}"}}')
                        
                        found_url = url
                        # Attempt to cancel any futures that haven't commenced
                        for f in future_to_url:
                            f.cancel()
                        break
                    else:
                        if yield_callback:
                             yield_callback(f'{{"type": "log", "message": "❌ No match for: {url}"}}')
                             
            except Exception as exc:
                logger.error(f"Parallel Task generated an exception for {url}: {exc}")
                if yield_callback:
                    yield_callback(f'{{"type": "log", "message": "Error processing {url}: {exc}"}}')
                
    return found_url
