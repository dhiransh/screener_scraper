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
from io import StringIO
from datetime import datetime

# Configuration
BASE_URL = "https://www.screener.in"
OUTPUT_BASE_DIR = "data/companies"
INDUSTRIES_DIR = "data/industries"  # Directory containing industry CSV files
WAIT_TIME = 3  # Wait time for page loads
IMPLICIT_WAIT = 10  # Implicit wait for elements
DOWNLOAD_LOG_FILE = "data/download_log.json"  # Log file to track downloads

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

def load_download_log():
    """Load the download log from JSON file"""
    if os.path.exists(DOWNLOAD_LOG_FILE):
        try:
            with open(DOWNLOAD_LOG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"  Warning: Could not load download log: {e}")
            return {}
    return {}

def save_download_log(log_data):
    """Save the download log to JSON file"""
    try:
        # Ensure directory exists
        os.makedirs(os.path.dirname(DOWNLOAD_LOG_FILE), exist_ok=True)
        with open(DOWNLOAD_LOG_FILE, 'w', encoding='utf-8') as f:
            json.dump(log_data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"  Warning: Could not save download log: {e}")

def is_file_downloaded(filepath, url=None):
    """Check if a file has already been downloaded
    
    Args:
        filepath: Path to the file
        url: Optional URL to check in log
    
    Returns:
        tuple: (is_downloaded: bool, log_entry: dict or None)
    """
    # Check if file exists on disk
    abs_filepath = os.path.abspath(filepath)
    if os.path.exists(abs_filepath) and os.path.getsize(abs_filepath) > 0:
        return True, None
    
    # Check in download log
    log = load_download_log()
    
    # Check by filepath (normalized)
    normalized_path = os.path.normpath(abs_filepath).replace('\\', '/')
    for entry in log.values():
        if entry.get('filepath', '').replace('\\', '/') == normalized_path:
            return True, entry
    
    # Check by URL if provided
    if url:
        for entry in log.values():
            if entry.get('url') == url:
                return True, entry
    
    return False, None

def log_download(filepath, url, file_type='unknown', company_name=None):
    """Log a successful download"""
    log = load_download_log()
    
    abs_filepath = os.path.abspath(filepath)
    normalized_path = os.path.normpath(abs_filepath).replace('\\', '/')
    
    # Use normalized path as key
    log[normalized_path] = {
        'filepath': normalized_path,
        'url': url,
        'file_type': file_type,
        'company_name': company_name,
        'downloaded_at': datetime.now().isoformat(),
        'file_size': os.path.getsize(abs_filepath) if os.path.exists(abs_filepath) else 0
    }
    
    save_download_log(log)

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
                        industry_name_display = industry_name.replace('_', ' ')
                        industry_name_sanitized = sanitize_filename(industry_name)
                        return industry_name_sanitized, csv_file
        
        except Exception as e:
            # Skip files that can't be read
            continue
    
    return None, None

def sanitize_filename(name, max_length=200, base_path=None):
    """Sanitize filename by removing/replacing invalid characters
    
    Args:
        name: The filename to sanitize
        max_length: Maximum length for the filename (default 200)
        base_path: Optional base path to calculate available length for Windows path limits
    """
    if not name:
        return "unnamed"
    
    # Remove invalid characters
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    # Remove leading/trailing spaces and dots
    name = name.strip('. ')
    # Replace multiple underscores/spaces with single underscore
    name = re.sub(r'[\s_]+', '_', name)
    
    # On Windows, limit total path length to 260 characters
    # Reserve space for the base path and file extension
    if base_path and os.name == 'nt':  # Windows
        # Calculate available length (260 - base_path - extension - buffer)
        # Reserve ~10 chars for extension and buffer
        available_length = 260 - len(os.path.abspath(base_path)) - 10
        if available_length < 50:  # Minimum reasonable filename length
            available_length = 50
        max_length = min(max_length, available_length)
    
    # Truncate if too long
    if len(name) > max_length:
        name = name[:max_length]
    # Remove trailing underscores
    name = name.rstrip('_')
    
    return name if name else "unnamed"

def setup_driver():
    """Setup and return Selenium WebDriver with headless Chrome"""
    options = webdriver.ChromeOptions()
    
    # Use headless mode (runs in background)
    options.add_argument('--headless')
    
    # Basic options for stability
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument(f'user-agent={HEADERS["User-Agent"]}')
    options.add_argument('--disable-blink-features=AutomationControlled')
    
    # Window size for headless mode
    options.add_argument('--window-size=1920,1080')
    
    try:
        # Use system ChromeDriver (must be in PATH)
        driver = webdriver.Chrome(options=options)
        driver.implicitly_wait(IMPLICIT_WAIT)
        
        print("  ✓ ChromeDriver initialized (headless mode)")
        return driver
    except Exception as e:
        print(f"✗ Error setting up ChromeDriver: {e}")
        print("\nTroubleshooting:")
        print("1. Make sure ChromeDriver is installed and in PATH")
        print("2. Install with: conda install -c conda-forge chromedriver")
        print("3. Or download from: https://chromedriver.chromium.org/")
        raise

def click_show_more_buttons_in_documents(driver):
    """Click 'show more' buttons ONLY in the documents section"""
    try:
        # Wait for page to load
        time.sleep(2)
        
        # Scroll to documents section
        try:
            documents_section = driver.find_element(By.ID, 'documents')
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", documents_section)
            time.sleep(1)
        except NoSuchElementException:
            print("  Documents section not found, skipping show more buttons")
            return
        
        clicked_count = 0
        max_iterations = 5  # Prevent infinite loops
        
        for iteration in range(max_iterations):
            buttons_found = False
            
            # Find show more buttons ONLY within documents section
            try:
                # Strategy 1: CSS selectors within documents section
                selectors = [
                    "#documents button.show-more-button",
                    "#documents .show-more-button",
                    "#documents button[aria-label='show more']",
                    "#documents button[aria-label*='show more']",
                    "#documents .a.show-more-button",
                    "#documents button.a.show-more-button",
                ]
                
                for selector in selectors:
                    try:
                        buttons = driver.find_elements(By.CSS_SELECTOR, selector)
                        for button in buttons:
                            try:
                                # Check if button is visible and clickable
                                if button.is_displayed() and button.is_enabled():
                                    # Scroll to button
                                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
                                    time.sleep(0.3)
                                    
                                    # Click using JavaScript (more reliable)
                                    driver.execute_script("arguments[0].click();", button)
                                    clicked_count += 1
                                    buttons_found = True
                                    time.sleep(0.5)  # Wait for content to expand
                            except Exception:
                                continue
                    except Exception:
                        continue
                
                # Strategy 2: XPath within documents section
                try:
                    xpath_buttons = driver.find_elements(By.XPATH, 
                        "//section[@id='documents']//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'show more')]")
                    for button in xpath_buttons:
                        try:
                            if button.is_displayed() and button.is_enabled():
                                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
                                time.sleep(0.3)
                                driver.execute_script("arguments[0].click();", button)
                                clicked_count += 1
                                buttons_found = True
                                time.sleep(0.5)
                        except Exception:
                            continue
                except Exception:
                    pass
                
            except Exception as e:
                print(f"  Warning finding buttons: {e}")
                break
            
            # If no buttons found in this iteration, break
            if not buttons_found:
                break
        
        if clicked_count > 0:
            print(f"  Clicked {clicked_count} 'show more' buttons in documents section")
        time.sleep(1)  # Final wait for content to load
        
    except Exception as e:
        print(f"  Warning: Could not click show more buttons in documents section: {e}")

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
            # Try to parse with pandas using StringIO to avoid FutureWarning
            df = pd.read_html(StringIO(str(table)))[0]
            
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
        # Ensure directory exists
        dir_path = os.path.dirname(filepath)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)
        df.to_csv(filepath, index=False, encoding='utf-8')
        return True
    except Exception as e:
        print(f"    Error saving CSV: {e}")
        return False

def download_file(url, filepath, headers=None, file_type='unknown', company_name=None, skip_if_exists=True):
    """Download a file from URL with duplicate checking
    
    Args:
        url: URL to download from
        filepath: Local filepath to save to
        headers: Optional request headers
        file_type: Type of file (for logging)
        company_name: Company name (for logging)
        skip_if_exists: If True, skip if file already downloaded
    
    Returns:
        tuple: (success: bool, skipped: bool)
    """
    try:
        if headers is None:
            headers = HEADERS
        
        # Check if file already downloaded
        if skip_if_exists:
            is_downloaded, log_entry = is_file_downloaded(filepath, url)
            if is_downloaded:
                if log_entry:
                    downloaded_at = log_entry.get('downloaded_at', 'unknown')
                    print(f"      ⊘ Skipped (already downloaded on {downloaded_at[:10]}): {os.path.basename(filepath)}")
                else:
                    print(f"      ⊘ Skipped (file exists): {os.path.basename(filepath)}")
                return True, True
        
        # Ensure directory exists
        dir_path = os.path.dirname(filepath)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)
        
        # Check if path is too long for Windows (260 char limit)
        if os.name == 'nt':  # Windows
            abs_path = os.path.abspath(filepath)
            if len(abs_path) > 260:
                # Try to shorten the filename further
                dir_path = os.path.dirname(filepath)
                filename = os.path.basename(filepath)
                # Calculate how much we need to shorten
                excess = len(abs_path) - 260
                if len(filename) > excess + 10:  # Keep at least 10 chars
                    # Truncate filename
                    name_part, ext = os.path.splitext(filename)
                    max_name_len = len(name_part) - excess - 5  # Buffer
                    if max_name_len < 10:
                        max_name_len = 10
                    shortened_name = name_part[:max_name_len] + ext
                    filepath = os.path.join(dir_path, shortened_name)
                    print(f"      ⚠ Path too long, shortened filename to: {shortened_name}")
                else:
                    raise OSError(f"Path too long even after truncation: {len(abs_path)} chars")
        
        response = requests.get(url, headers=headers, timeout=30, stream=True)
        response.raise_for_status()
        
        with open(filepath, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        
        # Log successful download
        log_download(filepath, url, file_type, company_name)
        
        return True, False
    except Exception as e:
        print(f"      ✗ Error downloading: {os.path.basename(filepath)} - {e}")
        return False, False

def extract_documents(soup, company_name, output_dir):
    """Extract and download documents (PDFs, HTML links) from documents section"""
    documents_section = soup.find('section', id='documents')
    if not documents_section:
        print("  No documents section found")
        return
    
    # Create documents directory
    docs_dir = os.path.join(output_dir, 'documents')
    os.makedirs(docs_dir, exist_ok=True)
    
    # Organize by document type
    annual_reports_dir = os.path.join(docs_dir, 'annual_reports')
    credit_ratings_dir = os.path.join(docs_dir, 'credit_ratings')
    concalls_dir = os.path.join(docs_dir, 'concalls')
    announcements_dir = os.path.join(docs_dir, 'announcements')
    
    os.makedirs(annual_reports_dir, exist_ok=True)
    os.makedirs(credit_ratings_dir, exist_ok=True)
    os.makedirs(concalls_dir, exist_ok=True)
    os.makedirs(announcements_dir, exist_ok=True)
    
    pdf_count = 0
    html_count = 0
    other_count = 0
    skipped_count = 0
    
    # Extract documents by subsection
    subsections = [
        ('announcements', announcements_dir, 'Announcements'),
        ('annual-reports', annual_reports_dir, 'Annual reports'),
        ('credit-ratings', credit_ratings_dir, 'Credit ratings'),
        ('concalls', concalls_dir, 'Concalls'),
    ]
    
    for subsection_class, target_dir, section_name in subsections:
        # Find subsection by class name
        subsection = documents_section.find('div', class_=lambda x: x and subsection_class.replace('-', '') in x.lower())
        if not subsection:
            # Try alternative: find by h3 text
            for h3 in documents_section.find_all('h3'):
                if section_name.lower() in h3.get_text(strip=True).lower():
                    subsection = h3.find_parent('div', class_='documents')
                    break
        
        if not subsection:
            continue
        
        print(f"    Processing {section_name}...")
        links = subsection.find_all('a', href=True)
        
        for link in links:
            href = link.get('href', '')
            if not href:
                continue
            
            # Get link text for naming - extract only the main title, not description
            # Get direct text content, excluding nested divs
            link_text = ""
            for child in link.children:
                if isinstance(child, str):
                    link_text += child.strip() + " "
                elif child.name not in ['div', 'span']:
                    # Include text from non-div/span children
                    child_text = child.get_text(strip=True)
                    if child_text:
                        link_text += child_text + " "
            
            link_text = link_text.strip()
            
            # If no direct text found, fall back to full text but split by newline
            if not link_text:
                full_text = link.get_text(strip=True)
                # Split by newline and take first line (usually the title)
                lines = full_text.split('\n')
                link_text = lines[0].strip() if lines else full_text.strip()
            
            # Clean up: remove common suffixes/descriptions
            # Remove anything after common separators
            for sep in [' - ', ' – ', ' — ']:
                if sep in link_text:
                    link_text = link_text.split(sep)[0].strip()
            
            # Try to get additional context from nested divs (but only for metadata)
            date_text = None
            source_text = None
            div = link.find('div', class_='ink-600')
            if div:
                div_text = div.get_text(strip=True)
                # Check if it's a date or source info
                if any(x in div_text.lower() for x in ['from', 'bse', 'nse', 'fitch', 'crisil']):
                    source_text = div_text
                elif re.match(r'\d+[dwmy]', div_text.lower()) or 'nov' in div_text.lower() or 'aug' in div_text.lower():
                    date_text = div_text
            
            # Get parent li for additional context (for concalls)
            parent_li = link.find_parent('li')
            if parent_li and 'concall' in section_name.lower():
                # For concalls, get the date from the first div
                date_div = parent_li.find('div', class_='ink-600', style=lambda x: x and 'width' in str(x))
                if date_div:
                    date_text = date_div.get_text(strip=True)
            
            # Make absolute URL
            if href.startswith('/'):
                full_url = urljoin(BASE_URL, href)
            elif href.startswith('http'):
                full_url = href
            else:
                continue
            
            # Determine file type
            is_pdf = (href.endswith('.pdf') or 
                     '.pdf' in href.lower() or
                     'pdf' in link_text.lower() or
                     'AnnPdfOpen' in href)
            
            is_audio = (href.endswith(('.mp3', '.wav', '.m4a')) or
                       'recording' in href.lower() or
                       'audio' in href.lower())
            
            is_video = ('youtube.com' in href or 'youtu.be' in href or
                       href.endswith(('.mp4', '.avi', '.mov')))
            
            # Build filename - use main title, add date if available, keep it short
            if not link_text or len(link_text.strip()) < 2:
                link_text = f"{section_name}_{pdf_count + html_count + other_count + 1}"
            
            # Add date prefix for concalls
            if date_text and 'concall' in section_name.lower():
                filename_base = f"{date_text}_{link_text}"
            else:
                filename_base = link_text
            
            # Sanitize and truncate filename, considering full path length for Windows
            # Use target_dir as base_path to calculate available length
            filename = sanitize_filename(filename_base, max_length=150, base_path=target_dir)
            
            # Download based on file type
            if is_pdf:
                if not filename.endswith('.pdf'):
                    filename += '.pdf'
                filepath = os.path.join(target_dir, filename)
                
                success, skipped = download_file(full_url, filepath, file_type='pdf', company_name=company_name)
                if success:
                    if skipped:
                        skipped_count += 1
                    else:
                        pdf_count += 1
                        print(f"      ✓ PDF: {filename}")
            
            elif is_audio:
                if not filename.endswith('.mp3'):
                    filename += '.mp3'
                filepath = os.path.join(target_dir, filename)
                
                success, skipped = download_file(full_url, filepath, file_type='audio', company_name=company_name)
                if success:
                    if skipped:
                        skipped_count += 1
                    else:
                        other_count += 1
                        print(f"      ✓ Audio: {filename}")
            
            elif is_video:
                # Save video URL as text file
                filename += '_video_url.txt'
                filepath = os.path.join(target_dir, filename)
                
                try:
                    # Check if already downloaded
                    is_downloaded, log_entry = is_file_downloaded(filepath, full_url)
                    if is_downloaded:
                        if log_entry:
                            downloaded_at = log_entry.get('downloaded_at', 'unknown')
                            print(f"      ⊘ Skipped (already downloaded on {downloaded_at[:10]}): {filename}")
                        else:
                            print(f"      ⊘ Skipped (file exists): {filename}")
                        skipped_count += 1
                    else:
                        # Ensure directory exists
                        dir_path = os.path.dirname(filepath)
                        if dir_path:
                            os.makedirs(dir_path, exist_ok=True)
                        
                        # Check if path is too long for Windows (260 char limit)
                        if os.name == 'nt':  # Windows
                            abs_path = os.path.abspath(filepath)
                            if len(abs_path) > 260:
                                # Try to shorten the filename further
                                dir_path = os.path.dirname(filepath)
                                filename_only = os.path.basename(filepath)
                                # Calculate how much we need to shorten
                                excess = len(abs_path) - 260
                                if len(filename_only) > excess + 10:  # Keep at least 10 chars
                                    # Truncate filename
                                    name_part, ext = os.path.splitext(filename_only)
                                    max_name_len = len(name_part) - excess - 5  # Buffer
                                    if max_name_len < 10:
                                        max_name_len = 10
                                    shortened_name = name_part[:max_name_len] + ext
                                    filepath = os.path.join(dir_path, shortened_name)
                                    filename = shortened_name
                                    print(f"      ⚠ Path too long, shortened filename to: {shortened_name}")
                                else:
                                    raise OSError(f"Path too long even after truncation: {len(abs_path)} chars")
                        
                        with open(filepath, 'w', encoding='utf-8') as f:
                            f.write(full_url)
                        log_download(filepath, full_url, 'video_url', company_name)
                        other_count += 1
                        print(f"      ✓ Video URL: {filename}")
                except Exception as e:
                    print(f"      ✗ Error saving video URL {filename}: {e}")
            
            elif href.startswith('http') and not href.endswith(('.pdf', '.mp3', '.mp4')):
                # HTML page or other web content
                if not filename.endswith('.html'):
                    filename += '.html'
                filepath = os.path.join(target_dir, filename)
                
                try:
                    # Check if already downloaded
                    is_downloaded, log_entry = is_file_downloaded(filepath, full_url)
                    if is_downloaded:
                        if log_entry:
                            downloaded_at = log_entry.get('downloaded_at', 'unknown')
                            print(f"      ⊘ Skipped (already downloaded on {downloaded_at[:10]}): {filename}")
                        else:
                            print(f"      ⊘ Skipped (file exists): {filename}")
                        skipped_count += 1
                    else:
                        # Ensure directory exists
                        dir_path = os.path.dirname(filepath)
                        if dir_path:
                            os.makedirs(dir_path, exist_ok=True)
                        
                        # Check if path is too long for Windows (260 char limit)
                        if os.name == 'nt':  # Windows
                            abs_path = os.path.abspath(filepath)
                            if len(abs_path) > 260:
                                # Try to shorten the filename further
                                dir_path = os.path.dirname(filepath)
                                filename_only = os.path.basename(filepath)
                                # Calculate how much we need to shorten
                                excess = len(abs_path) - 260
                                if len(filename_only) > excess + 10:  # Keep at least 10 chars
                                    # Truncate filename
                                    name_part, ext = os.path.splitext(filename_only)
                                    max_name_len = len(name_part) - excess - 5  # Buffer
                                    if max_name_len < 10:
                                        max_name_len = 10
                                    shortened_name = name_part[:max_name_len] + ext
                                    filepath = os.path.join(dir_path, shortened_name)
                                    filename = shortened_name
                                    print(f"      ⚠ Path too long, shortened filename to: {shortened_name}")
                                else:
                                    raise OSError(f"Path too long even after truncation: {len(abs_path)} chars")
                        
                        response = requests.get(full_url, headers=HEADERS, timeout=30)
                        response.raise_for_status()
                        with open(filepath, 'w', encoding='utf-8') as f:
                            f.write(response.text)
                        log_download(filepath, full_url, 'html', company_name)
                        html_count += 1
                        print(f"      ✓ HTML: {filename}")
                except Exception as e:
                    print(f"      ✗ Error downloading {filename}: {e}")
    
    # Print summary with skipped count
    total_downloaded = pdf_count + html_count + other_count
    if skipped_count > 0:
        print(f"  Downloaded {total_downloaded} new files ({pdf_count} PDFs, {html_count} HTML, {other_count} other), skipped {skipped_count} existing files")
    else:
        print(f"  Downloaded {total_downloaded} files ({pdf_count} PDFs, {html_count} HTML files, {other_count} other files)")

def scrape_company_page(url, output_dir=None, company_name=None):
    """Main function to scrape a company page
    
    Args:
        url: The company page URL to scrape
        output_dir: Optional output directory path. If None, will be created from company_name
        company_name: Optional company name for directory naming. If None, will be extracted from URL
    """
    print(f"\nScraping company page: {url}")
    
    # Use provided company name or extract from URL
    if company_name is None:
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
        
        # Click show more buttons ONLY in documents section
        print("  Expanding documents section (clicking 'show more' buttons)...")
        click_show_more_buttons_in_documents(driver)
        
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
        print("  ✓ Browser closed")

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

