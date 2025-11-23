import requests
from bs4 import BeautifulSoup
import pandas as pd
import os

URL = "https://www.screener.in/market/"
OUTPUT_FILE = "data/market.csv"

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

def parse_table_bs(html):
    """Parse the industries table from HTML"""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", class_="striped")
    
    if not table:
        raise ValueError("Table not found in HTML")
    
    rows = table.find_all("tr")
    data = []
    
    # Find header row (first row with th elements)
    header_row = None
    for row in rows:
        if row.find("th"):
            header_row = row
            break
    
    if not header_row:
        raise ValueError("Header row not found")
    
    # Extract headers
    headers = [th.get_text(strip=True) for th in header_row.find_all(['td', 'th'])]
    headers.append("Industry Link")
    
    # Process data rows
    for row in rows:
        # Skip header rows (rows with th elements)
        if row.find("th"):
            continue
        
        cols = row.find_all('td')
        if not cols or len(cols) < 2:
            continue
        
        # Only process rows with digits in first cell (S.No.)
        first_cell = cols[0].get_text(strip=True)
        if first_cell.replace('.', '').isdigit():
            # Extract industry link
            industry_td = cols[1]
            industry_link = ""
            a_tag = industry_td.find("a")
            if a_tag and a_tag.has_attr("href"):
                href = a_tag["href"]
                if href.startswith("/"):
                    industry_link = "https://www.screener.in" + href
                else:
                    industry_link = href
            
            # Extract all cell data
            row_data = []
            for col in cols:
                # Get text, handling nested spans properly
                # This preserves the main text and any percentage signs
                text = col.get_text(separator="", strip=True)
                row_data.append(text)
            
            row_data.append(industry_link)
            data.append(row_data)
    
    df = pd.DataFrame(data, columns=headers)
    return df

def main():
    """Main function to scrape and save industries data"""
    print(f"Fetching industries overview from {URL}...")
    
    # Create data directory if it doesn't exist
    os.makedirs("data", exist_ok=True)
    
    # Fetch and parse the page
    html = fetch_page(URL)
    print("Page fetched successfully. Parsing table...")
    
    df = parse_table_bs(html)
    print(f"Found {len(df)} industries")
    
    # Print preview for confirmation
    print("\nPreview of first 5 industries:")
    print(df[['S.No.', 'Industry', 'No. of Companies', 'Industry Link']].head())
    
    # Save to CSV
    df.to_csv(OUTPUT_FILE, index=False)
    print(f"\nData saved to {OUTPUT_FILE}")
    print(f"Total industries: {len(df)}")

if __name__ == "__main__":
    main()
