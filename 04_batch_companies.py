"""
Batch processor to scrape multiple company pages from industry CSV files
"""
import pandas as pd
import os
import time
import sys

# Import the scrape function
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from company_scraper import scrape_company_page

INPUT_DIR = "data/industries"
OUTPUT_BASE_DIR = "data/companies"
DELAY_BETWEEN_COMPANIES = 5  # Seconds to wait between companies

def get_all_company_links():
    """Get all company links from industry CSV files"""
    company_links = []
    
    if not os.path.exists(INPUT_DIR):
        print(f"Input directory {INPUT_DIR} does not exist")
        return company_links
    
    csv_files = [f for f in os.listdir(INPUT_DIR) if f.endswith('.csv')]
    print(f"Found {len(csv_files)} industry CSV files")
    
    for csv_file in csv_files:
        filepath = os.path.join(INPUT_DIR, csv_file)
        try:
            df = pd.read_csv(filepath)
            
            # Check if 'Company Link' column exists
            if 'Company Link' in df.columns:
                links = df['Company Link'].dropna().unique()
                company_links.extend(links.tolist())
                print(f"  {csv_file}: {len(links)} companies")
        except Exception as e:
            print(f"  Error reading {csv_file}: {e}")
            continue
    
    # Remove duplicates
    company_links = list(set(company_links))
    print(f"\nTotal unique companies: {len(company_links)}")
    
    return company_links

def main():
    """Main function to batch process companies"""
    print("=" * 60)
    print("Batch Company Scraper")
    print("=" * 60)
    
    # Get all company links
    company_links = get_all_company_links()
    
    if not company_links:
        print("No company links found. Make sure industry CSV files exist.")
        return
    
    # Process each company
    total = len(company_links)
    successful = 0
    failed = 0
    
    for idx, link in enumerate(company_links, 1):
        print(f"\n[{idx}/{total}] Processing: {link}")
        
        try:
            scrape_company_page(link)
            successful += 1
        except Exception as e:
            print(f"  ✗ Failed: {e}")
            failed += 1
        
        # Wait between requests (except for last one)
        if idx < total:
            print(f"  Waiting {DELAY_BETWEEN_COMPANIES} seconds before next company...")
            time.sleep(DELAY_BETWEEN_COMPANIES)
    
    print("\n" + "=" * 60)
    print(f"Batch processing complete!")
    print(f"  Successful: {successful}")
    print(f"  Failed: {failed}")
    print(f"  Total: {total}")
    print("=" * 60)

if __name__ == "__main__":
    main()

