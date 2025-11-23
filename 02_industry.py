import requests
from bs4 import BeautifulSoup
import pandas as pd
import os
import time

INPUT_CSV = "data/market.csv"
OUTPUT_DIR = "data/industries"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}

def fetch_page(url):
    """Fetch page with responsible scraping practices"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        return resp.text
    except requests.exceptions.RequestException as e:
        print(f"Error fetching page: {e}")
        raise

def parse_company_table(html):
    """Parse the companies table from HTML and extract company links"""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", class_="data-table")
    
    if not table:
        return None
    
    rows = table.find_all("tr")
    data = []
    
    # Find header row (first row with th elements)
    header_row = None
    for row in rows:
        if row.find("th"):
            header_row = row
            break
    
    if not header_row:
        return None
    
    # Extract headers
    headers = [th.get_text(strip=True) for th in header_row.find_all(['td', 'th'])]
    headers.append("Company Link")
    
    # Process data rows
    for row in rows:
        # Skip header rows
        if row.find("th"):
            continue
        
        cols = row.find_all('td')
        if not cols or len(cols) < 2:
            continue
        
        # Extract company link from the Name column (usually second column)
        company_link = ""
        for col in cols:
            a_tag = col.find("a")
            if a_tag and a_tag.has_attr("href") and "/company/" in a_tag["href"]:
                href = a_tag["href"]
                if href.startswith("/"):
                    company_link = "https://www.screener.in" + href
                else:
                    company_link = href
                break
        
        # Extract all cell data
        row_data = []
        for col in cols:
            # Get text, handling nested spans properly
            text = col.get_text(separator="", strip=True)
            row_data.append(text)
        
        row_data.append(company_link)
        data.append(row_data)
    
    if not data:
        return None
    
    df = pd.DataFrame(data, columns=headers)
    return df

def sanitize_filename(name):
    """Sanitize filename by removing/replacing invalid characters"""
    return "".join(c if c.isalnum() or c in "_-" else "_" for c in name)

def main():
    """Main function to scrape companies for each industry"""
    # Create output directory if it doesn't exist
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # Read industries from market.csv
    print(f"Reading industries from {INPUT_CSV}...")
    industries = pd.read_csv(INPUT_CSV)
    total = len(industries)
    print(f"Found {total} industries to process\n")
    
    for i, row in industries.iterrows():
        industry = row['Industry']
        link = row['Industry Link']
        
        # Validate link
        if pd.isna(link) or not isinstance(link, str) or not link.startswith("https"):
            print(f"[{i+1}/{total}] Skipping {industry}: No valid link")
            continue
        
        print(f"[{i+1}/{total}] Scraping companies for: {industry}")
        try:
            html = fetch_page(link)
            df_companies = parse_company_table(html)
            
            if df_companies is not None and len(df_companies) > 0:
                safe_name = sanitize_filename(industry)
                filename = os.path.join(OUTPUT_DIR, f"{safe_name}.csv")
                df_companies.to_csv(filename, index=False)
                print(f"  ✓ Saved {len(df_companies)} companies to {filename}")
            else:
                print(f"  ✗ No company table found for {industry}")
                
        except Exception as e:
            print(f"  ✗ Failed to process {industry}: {e}")
        
        # Polite crawling - wait between requests
        time.sleep(2)
    
    print(f"\nCompleted processing {total} industries")

if __name__ == "__main__":
    main()
