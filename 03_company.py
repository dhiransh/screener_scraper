"""
Company page scraper with JavaScript support
Handles show-more buttons, extracts tables, downloads PDFs and HTML pages
"""
import os
import time
import re
import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from bs4 import BeautifulSoup
import pandas as pd
from urllib.parse import urljoin, urlparse
import json

# Configuration
BASE_URL = "https://www.screener.in"
OUTPUT_BASE_DIR = "data/companies"
INDUSTRIES_DIR = "data/industries"  # Directory containing industry CSV files
WAIT_TIME = 3  # Wait time for page loads
IMPLICIT_WAIT = 10  # Implicit wait for elements

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

def find_industry_for_company(company_url):
    """Find which industry CSV file contains the given company URL
    
    Args:
        company_url: Company URL to search for
    
    Returns:
        tuple: (industry_name, csv_filename) or (None, None) if not found
        industry_name is sanitized for folder naming (e.g., 'Pharmaceuticals')
    """
    if not os.path.exists(INDUSTRIES_DIR):
        return None, None
    
    # Normalize the URL for comparison (remove trailing slashes, convert to lowercase)
    normalized_url = company_url.rstrip('/').lower()
    
    # Search through all CSV files
    csv_files = [f for f in os.listdir(INDUSTRIES_DIR) if f.endswith('.csv')]
    
    for csv_file in csv_files:
        csv_path = os.path.join(INDUSTRIES_DIR, csv_file)
        try:
            df = pd.read_csv(csv_path)
            
            # Check if 'Company Link' column exists
            if 'Company Link' not in df.columns:
                continue
            
            # Check if the URL is in this CSV
            for link in df['Company Link'].dropna():
                if pd.notna(link) and isinstance(link, str):
                    normalized_link = link.rstrip('/').lower()
                    if normalized_url == normalized_link:
                        # Found the industry! Extract industry name from CSV filename
                        industry_name = csv_file.replace('.csv', '')
                        # Replace underscores with spaces for readability, then sanitize
                        industry_name_sanitized = sanitize_filename(industry_name)
                        return industry_name_sanitized, csv_file
        
        except Exception as e:
            # Skip files that can't be read
            continue
    
    return None, None

def sanitize_filename(name):
    """Sanitize filename by removing/replacing invalid characters"""
    # Remove invalid characters
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    # Remove leading/trailing spaces and dots
    name = name.strip('. ')
    # Replace multiple underscores with single
    name = re.sub(r'_+', '_', name)
    return name

def setup_driver():
    """Setup and return Selenium WebDriver"""
    options = webdriver.ChromeOptions()
    options.add_argument('--headless')  # Run in background
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument(f'user-agent={HEADERS["User-Agent"]}')
    options.add_argument('--disable-blink-features=AutomationControlled')
    
    try:
        driver = webdriver.Chrome(options=options)
        driver.implicitly_wait(IMPLICIT_WAIT)
        return driver
    except Exception as e:
        print(f"Error setting up Chrome driver: {e}")
        print("Make sure ChromeDriver is installed and in PATH")
        raise

def click_show_more_buttons(driver):
    """Click all 'show more' buttons on the page"""
    try:
        # Wait for page to load
        time.sleep(2)
        
        # Find all show more buttons
        show_more_selectors = [
            "button.show-more-button",
            ".show-more-button",
            "button[aria-label='show more']",
            ".a.show-more-button",
            "button.a.show-more-button"
        ]
        
        clicked_count = 0
        for selector in show_more_selectors:
            try:
                buttons = driver.find_elements(By.CSS_SELECTOR, selector)
                for button in buttons:
                    try:
                        # Scroll to button
                        driver.execute_script("arguments[0].scrollIntoView(true);", button)
                        time.sleep(0.5)
                        
                        # Try clicking with JavaScript if normal click fails
                        if button.is_displayed():
                            driver.execute_script("arguments[0].click();", button)
                            clicked_count += 1
                            time.sleep(1)  # Wait for content to expand
                    except Exception as e:
                        continue
            except Exception:
                continue
        
        print(f"  Clicked {clicked_count} 'show more' buttons")
        time.sleep(2)  # Wait for all content to load
        
    except Exception as e:
        print(f"  Warning: Could not click all show more buttons: {e}")

def extract_tables_from_section(soup, section_id, section_name):
    """Extract all tables from a specific section"""
    tables = []
    
    # Find the section
    section = soup.find('section', id=section_id)
    if not section:
        return tables
    
    # Find all tables in the section
    section_tables = section.find_all('table')
    
    for idx, table in enumerate(section_tables):
        try:
            # Try to parse with pandas
            df = pd.read_html(str(table))[0]
            
            # Create filename
            if len(section_tables) > 1:
                table_name = f"{section_name}_table_{idx + 1}"
            else:
                table_name = section_name
            
            tables.append({
                'name': table_name,
                'dataframe': df,
                'html': str(table)
            })
        except Exception as e:
            print(f"    Warning: Could not parse table in {section_name}: {e}")
            continue
    
    return tables

def save_table_as_csv(df, filepath):
    """Save DataFrame as CSV"""
    try:
        df.to_csv(filepath, index=False, encoding='utf-8')
        return True
    except Exception as e:
        print(f"    Error saving CSV: {e}")
        return False

def download_file(url, filepath, headers=None):
    """Download a file from URL"""
    try:
        if headers is None:
            headers = HEADERS
        
        response = requests.get(url, headers=headers, timeout=30, stream=True)
        response.raise_for_status()
        
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        
        with open(filepath, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        
        return True
    except Exception as e:
        print(f"    Error downloading {url}: {e}")
        return False

def extract_documents(soup, company_name, output_dir):
    """Extract and download documents (PDFs, HTML links)"""
    documents_section = soup.find('section', id='documents')
    if not documents_section:
        return
    
    # Create documents directory
    docs_dir = os.path.join(output_dir, 'documents')
    os.makedirs(docs_dir, exist_ok=True)
    
    # Extract all links
    all_links = documents_section.find_all('a', href=True)
    
    pdf_count = 0
    html_count = 0
    
    for link in all_links:
        href = link.get('href', '')
        if not href:
            continue
        
        # Get link text for naming
        link_text = link.get_text(strip=True)
        if not link_text:
            # Try to get text from nested divs
            div = link.find('div', class_='ink-600')
            if div:
                link_text = div.get_text(strip=True)
        
        # Make absolute URL
        if href.startswith('/'):
            full_url = urljoin(BASE_URL, href)
        elif href.startswith('http'):
            full_url = href
        else:
            continue
        
        # Determine file type and save
        if href.endswith('.pdf') or 'pdf' in href.lower() or 'pdf' in link_text.lower():
            # PDF file
            filename = sanitize_filename(link_text or f"document_{pdf_count + 1}")
            if not filename.endswith('.pdf'):
                filename += '.pdf'
            filepath = os.path.join(docs_dir, filename)
            
            if download_file(full_url, filepath):
                pdf_count += 1
                print(f"    Downloaded PDF: {filename}")
        
        elif 'annual' in link_text.lower() or 'report' in link_text.lower():
            # Likely a PDF report
            filename = sanitize_filename(link_text or f"report_{pdf_count + 1}")
            if not filename.endswith('.pdf'):
                filename += '.pdf'
            filepath = os.path.join(docs_dir, filename)
            
            if download_file(full_url, filepath):
                pdf_count += 1
                print(f"    Downloaded PDF: {filename}")
        
        elif href.startswith('http') and not href.endswith('.pdf'):
            # HTML page - save as HTML
            filename = sanitize_filename(link_text or f"page_{html_count + 1}")
            if not filename.endswith('.html'):
                filename += '.html'
            filepath = os.path.join(docs_dir, filename)
            
            try:
                response = requests.get(full_url, headers=HEADERS, timeout=30)
                response.raise_for_status()
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(response.text)
                html_count += 1
                print(f"    Downloaded HTML: {filename}")
            except Exception as e:
                print(f"    Error downloading HTML {full_url}: {e}")
    
    print(f"  Downloaded {pdf_count} PDFs and {html_count} HTML files")

def scrape_company_page(url, output_dir=None):
    """Main function to scrape a company page"""
    print(f"\nScraping company page: {url}")
    
    # Extract company name from URL
    company_match = re.search(r'/company/([^/]+)', url)
    if company_match:
        company_name = company_match.group(1)
    else:
        company_name = "unknown"
    
    # Clean the company name for directory
    clean_company_name = sanitize_filename(company_name)
    
    # Find the industry for this company
    industry_folder_name, industry_csv = find_industry_for_company(url)
    
    # Setup output directory with industry structure
    if output_dir is None:
        if industry_folder_name:
            # Store in industry folder: data/companies/Industry/CompanyName/
            output_dir = os.path.join(OUTPUT_BASE_DIR, industry_folder_name, clean_company_name)
            print(f"  Found industry: {industry_folder_name} (from {industry_csv})")
        else:
            # Fallback: store in 'Unknown_Industry' folder if not found
            output_dir = os.path.join(OUTPUT_BASE_DIR, "Unknown_Industry", clean_company_name)
            print(f"  ⚠ Industry not found in CSV files, using 'Unknown_Industry' folder")
    os.makedirs(output_dir, exist_ok=True)
    
    print(f"Output directory: {output_dir}")
    
    # Setup driver
    driver = setup_driver()
    
    try:
        # Load page
        print("  Loading page...")
        driver.get(url)
        time.sleep(WAIT_TIME)
        
        # Click all show more buttons
        print("  Expanding all content...")
        click_show_more_buttons(driver)
        
        # Get page source after JavaScript execution
        html = driver.page_source
        soup = BeautifulSoup(html, 'html.parser')
        
        # Define sections to extract
        sections = [
            ('top', 'summary'),
            ('quarters', 'quarterly_results'),
            ('profit-loss', 'profit_loss'),
            ('balance-sheet', 'balance_sheet'),
            ('cash-flow', 'cash_flow'),
            ('ratios', 'ratios'),
            ('shareholding', 'shareholding'),
            ('peers', 'peers'),
        ]
        
        # Extract tables from each section
        total_tables = 0
        for section_id, section_name in sections:
            print(f"  Extracting tables from {section_name}...")
            tables = extract_tables_from_section(soup, section_id, section_name)
            
            for table_info in tables:
                filename = f"{table_info['name']}.csv"
                filepath = os.path.join(output_dir, filename)
                
                if save_table_as_csv(table_info['dataframe'], filepath):
                    total_tables += 1
                    print(f"    Saved: {filename} ({len(table_info['dataframe'])} rows)")
        
        # Extract documents
        print("  Extracting documents...")
        extract_documents(soup, company_name, output_dir)
        
        # Save full HTML page
        html_filepath = os.path.join(output_dir, 'full_page.html')
        with open(html_filepath, 'w', encoding='utf-8') as f:
            f.write(html)
        print(f"  Saved full page HTML: full_page.html")
        
        print(f"\n✓ Completed! Extracted {total_tables} tables")
        
    except Exception as e:
        print(f"✗ Error scraping page: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        driver.quit()

def main():
    """Main entry point"""
    import sys
    
    if len(sys.argv) > 1:
        url = sys.argv[1]
    else:
        # Default test URL
        url = "https://www.screener.in/company/BAJAJ-AUTO/consolidated/"
    
    scrape_company_page(url)

if __name__ == "__main__":
    main()

