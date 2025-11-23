"""
Interactive menu-driven scraper for Screener.in company pages
"""
import os
import sys
import time
import pandas as pd
from company_scraper import scrape_company_page

# Configuration
INPUT_DIR = "data/industries"
OUTPUT_BASE_DIR = "data/companies"
DELAY_BETWEEN_COMPANIES = 5  # Seconds to wait between companies

def clear_screen():
    """Clear the terminal screen"""
    os.system('cls' if os.name == 'nt' else 'clear')

def display_menu():
    """Display the main menu"""
    print("\n" + "=" * 60)
    print("  Screener.in Company Scraper")
    print("=" * 60)
    print("\n  [1] Scrape Single Company")
    print("  [2] Scrape Entire Industry CSV")
    print("  [0] Exit")
    print("\n" + "=" * 60)

def get_user_choice(prompt="Enter your choice: ", valid_choices=None):
    """Get user input with validation"""
    while True:
        try:
            choice = input(prompt).strip()
            if valid_choices and choice not in valid_choices:
                print(f"Invalid choice. Please enter one of: {', '.join(valid_choices)}")
                continue
            return choice
        except KeyboardInterrupt:
            print("\n\nOperation cancelled by user.")
            sys.exit(0)
        except EOFError:
            print("\n\nOperation cancelled.")
            sys.exit(0)

def scrape_single_company():
    """Handle single company scraping"""
    print("\n" + "-" * 60)
    print("  Scrape Single Company")
    print("-" * 60)
    
    # Get company URL
    print("\nEnter the Screener.in company URL")
    print("Example: https://www.screener.in/company/BAJAJ-AUTO/consolidated/")
    
    url = get_user_choice("\nCompany URL: ").strip()
    
    if not url:
        print("✗ No URL provided. Returning to menu.")
        return
    
    if not url.startswith('http'):
        print("✗ Invalid URL. Please provide a full URL starting with http:// or https://")
        return
    
    # Get company name
    print("\nEnter the company name (for folder naming)")
    print("Example: Bajaj Auto")
    
    company_name = get_user_choice("\nCompany Name: ").strip()
    
    if not company_name:
        print("✗ No company name provided. Returning to menu.")
        return
    
    # Confirm before proceeding
    print(f"\nURL: {url}")
    print(f"Company Name: {company_name}")
    confirm = get_user_choice("\nProceed with scraping? (y/n): ", ['y', 'n', 'Y', 'N', 'yes', 'no', 'YES', 'NO'])
    
    if confirm.lower() in ['n', 'no']:
        print("Operation cancelled.")
        return
    
    # Scrape the company
    try:
        scrape_company_page(url, company_name=company_name)
        print("\n✓ Single company scraping completed!")
    except Exception as e:
        print(f"\n✗ Error scraping company: {e}")
        import traceback
        traceback.print_exc()
    
    input("\nPress Enter to return to menu...")

def list_industry_files():
    """List all industry CSV files and return them as a list"""
    if not os.path.exists(INPUT_DIR):
        print(f"\n✗ Directory '{INPUT_DIR}' does not exist.")
        print("Please run 02_industry.py first to generate industry CSV files.")
        return []
    
    csv_files = [f for f in os.listdir(INPUT_DIR) if f.endswith('.csv')]
    csv_files.sort()  # Sort alphabetically
    
    if not csv_files:
        print(f"\n✗ No CSV files found in '{INPUT_DIR}'.")
        print("Please run 02_industry.py first to generate industry CSV files.")
        return []
    
    return csv_files

def display_industry_selection(csv_files):
    """Display industry files and get user selection"""
    print("\n" + "-" * 60)
    print("  Available Industry CSV Files")
    print("-" * 60)
    print()
    
    for idx, csv_file in enumerate(csv_files, 1):
        # Get company count for display
        try:
            filepath = os.path.join(INPUT_DIR, csv_file)
            df = pd.read_csv(filepath)
            company_count = len(df) if 'Company Link' in df.columns else 0
            print(f"  [{idx:3d}] {csv_file:<50} ({company_count} companies)")
        except Exception:
            print(f"  [{idx:3d}] {csv_file:<50}")
    
    print()
    print(f"  [  0] Cancel")
    print("-" * 60)
    
    max_choice = len(csv_files)
    choice = get_user_choice(f"\nSelect industry file (0-{max_choice}): ")
    
    try:
        choice_num = int(choice)
        if choice_num == 0:
            return None
        if 1 <= choice_num <= max_choice:
            return csv_files[choice_num - 1]
        else:
            print(f"✗ Invalid selection. Please choose between 0 and {max_choice}.")
            return None
    except ValueError:
        print("✗ Invalid input. Please enter a number.")
        return None

def scrape_industry_batch(industry_file):
    """Handle batch scraping for an industry CSV file"""
    print("\n" + "-" * 60)
    print(f"  Scraping Industry: {industry_file}")
    print("-" * 60)
    
    filepath = os.path.join(INPUT_DIR, industry_file)
    
    try:
        df = pd.read_csv(filepath)
        
        # Check for required columns
        if 'Company Link' not in df.columns:
            print(f"✗ Error: 'Company Link' column not found in {industry_file}")
            return
        
        if 'Name' not in df.columns:
            print(f"✗ Error: 'Name' column not found in {industry_file}")
            return
        
        # Filter rows with valid company links
        df_valid = df[df['Company Link'].notna() & (df['Company Link'] != '')].copy()
        
        if df_valid.empty:
            print(f"✗ No valid company links found in {industry_file}")
            return
        
        # Display summary
        total_companies = len(df_valid)
        print(f"\nFound {total_companies} companies in {industry_file}")
        print(f"Estimated time: ~{total_companies * (DELAY_BETWEEN_COMPANIES + 30) / 60:.1f} minutes")
        print(f"(Assuming ~30 seconds per company + {DELAY_BETWEEN_COMPANIES}s delay)")
        
        # Confirm before proceeding
        confirm = get_user_choice("\nProceed with batch scraping? (y/n): ", ['y', 'n', 'Y', 'N', 'yes', 'no', 'YES', 'NO'])
        
        if confirm.lower() in ['n', 'no']:
            print("Operation cancelled.")
            return
        
        # Ensure output directory exists
        os.makedirs(OUTPUT_BASE_DIR, exist_ok=True)
        
        # Process each company
        successful = 0
        failed = 0
        
        print("\n" + "=" * 60)
        print("  Starting Batch Processing")
        print("=" * 60)
        
        for idx, row in df_valid.iterrows():
            company_link = row['Company Link']
            company_name = row['Name'] if pd.notna(row['Name']) else None
            
            print(f"\n[{successful + failed + 1}/{total_companies}] Processing: {company_name or company_link}")
            
            try:
                scrape_company_page(company_link, company_name=company_name)
                successful += 1
                print(f"  ✓ Successfully scraped company {successful + failed}/{total_companies}")
            except Exception as e:
                print(f"  ✗ Failed: {e}")
                failed += 1
                import traceback
                traceback.print_exc()
            
            # Wait between requests (except for last one)
            if successful + failed < total_companies:
                print(f"  Waiting {DELAY_BETWEEN_COMPANIES} seconds before next company...")
                time.sleep(DELAY_BETWEEN_COMPANIES)
        
        # Summary
        print("\n" + "=" * 60)
        print("  Batch Processing Complete!")
        print("=" * 60)
        print(f"  Successful: {successful}")
        print(f"  Failed: {failed}")
        print(f"  Total: {total_companies}")
        print("=" * 60)
        
    except Exception as e:
        print(f"✗ Error processing {industry_file}: {e}")
        import traceback
        traceback.print_exc()
    
    input("\nPress Enter to return to menu...")

def scrape_industry_menu():
    """Handle industry CSV selection and batch scraping"""
    print("\n" + "-" * 60)
    print("  Scrape Entire Industry CSV")
    print("-" * 60)
    
    # List industry files
    csv_files = list_industry_files()
    
    if not csv_files:
        input("\nPress Enter to return to menu...")
        return
    
    # Get user selection
    selected_file = display_industry_selection(csv_files)
    
    if selected_file is None:
        print("Operation cancelled.")
        return
    
    # Process the selected industry
    scrape_industry_batch(selected_file)

def main():
    """Main interactive menu loop"""
    while True:
        clear_screen()
        display_menu()
        
        choice = get_user_choice("\nEnter your choice: ", ['0', '1', '2'])
        
        if choice == '0':
            print("\nExiting... Goodbye!")
            break
        elif choice == '1':
            clear_screen()
            scrape_single_company()
        elif choice == '2':
            clear_screen()
            scrape_industry_menu()
        else:
            print("Invalid choice. Please try again.")
            time.sleep(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nOperation cancelled by user. Goodbye!")
        sys.exit(0)

