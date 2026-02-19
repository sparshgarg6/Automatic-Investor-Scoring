import pandas as pd
import openai
import json
import time
from datetime import datetime
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
import os
import re
from typing import Dict, List, Tuple
import base64
import random
import glob
import PyPDF2  # Add this import at the top
import sys
import csv
import requests
from perplexity import Perplexity

class UpdatedInvestorScoring:
    def __init__(self, sanitized_lists_dir):
        self.sanitized_lists_dir = sanitized_lists_dir
        
        # Load final scraped data for cross-referencing (if available)
        # self.final_scraped_df = pd.read_csv('/Users/sparshgarg/CursorProjects/Travogram/Final_Scraped.csv')
        # Create empty dataframe if file doesn't exist
        print("Loading historical records...")
        sys.stdout.flush()
        try:
            self.final_scraped_df = pd.read_csv('/Users/sparshgarg/CursorProjects/Travogram/Final_Scraped.csv')
        except:
            self.final_scraped_df = pd.DataFrame()
        print(f"Loaded {len(self.final_scraped_df)} historical records")
        sys.stdout.flush()
        
        print("Loading sanitized investor lists...")
        sys.stdout.flush()
        self.all_investors = self.load_sanitized_lists()
        print(f"Found {len(self.all_investors)} total investors to process")
        sys.stdout.flush()
        
        # API key setup (use environment variables - never commit keys)
        self.OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
        if not self.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY environment variable is not set. Set it before running.")
        openai.api_key = self.OPENAI_API_KEY
        self.client = openai.OpenAI(api_key=self.OPENAI_API_KEY)

        self.PERPLEXITY_API_KEY = os.getenv('PERPLEXITY_API_KEY')

        # Initialize Perplexity client
        if self.PERPLEXITY_API_KEY:
            try:
                self.perplexity_client = Perplexity(api_key=self.PERPLEXITY_API_KEY)
                print("✓ Perplexity client initialized")
            except Exception as e:
                print(f"⚠️  Perplexity API key invalid or error: {str(e)}")
                self.perplexity_client = None
        else:
            print("⚠️  Perplexity API key not set - search will be limited")
            self.perplexity_client = None
        
        # Cookie paths
        self.cookie_dir = '/Users/sparshgarg/CursorProjects/Travogram/cookies'
        os.makedirs(self.cookie_dir, exist_ok=True)
        self.google_cookies_path = os.path.join(self.cookie_dir, 'google_cookies.json')
        self.linkedin_cookies_path = os.path.join(self.cookie_dir, 'linkedin_cookies.json')
        
        # Role patterns for title analysis
        self.leadership_roles = {
            'managing_partner': r'managing\s+partner',
            'managing_director': r'managing\s+director',
            'founding_partner': r'founding\s+partner',
            'co_founder': r'co.?founder|founding\s+member',
            'partner': r'\bpartner\b',
            'director': r'\bdirector\b',
            'ceo': r'\bceo\b|\bchief\s+executive\s+officer',
            'investor': r'\binvestor\b|\bangel\s+investor'
        }

        # Comment out LinkedIn page holders
        self.linkedin_page = None
        self.website_page = None

        # Create all required directories
        self.base_dir = '/Users/sparshgarg/CursorProjects/Travogram/NFX_Lists'
        self.directories = {
            'investor_pdfs': os.path.join(self.base_dir, 'Investor_PDFs'),
            'investor_screenshots': os.path.join(self.base_dir, 'Investor_Screenshots'),
            'vc_pdfs': os.path.join(self.base_dir, 'VC_PDFs'),
            'vc_screenshots': os.path.join(self.base_dir, 'VC_Screenshots'),
            'scraped_results': os.path.join(self.base_dir, 'Scraped')
        }

        # Create all directories
        for dir_path in self.directories.values():
            os.makedirs(dir_path, exist_ok=True)
            print(f"Created directory: {dir_path}")

    def load_sanitized_lists(self) -> pd.DataFrame:
        """Load and combine all sanitized CSV files with proper column mapping"""
        all_dfs = []
        
            # Define column mappings from old to new format
        column_mapping = {
            'Serial Number': 'Serial_Number',
            'Name': 'Name',
            'List Source': 'List_Source',
            'Position': 'Position',
            'Firm': 'Firm',
            'About': 'About',
            'LinkedIn': 'LinkedIn',  # Keep LinkedIn URL
            'Location': 'Location',
            'Investment Range': 'Investment_Range',
            'Target Investment Sectors': 'Target_Investment_Sectors',
            'Signal Experience': 'Signal_Experience',
            'Signal Education': 'Signal_Education',
            'Signal Investments': 'Signal_Investments'
        }
        
        for file in os.listdir(self.sanitized_lists_dir):
            if file.endswith('.csv'):
                file_path = os.path.join(self.sanitized_lists_dir, file)
                try:
                    df = pd.read_csv(file_path)
                    df = df.rename(columns=column_mapping)
                    
                    # No historical score columns to convert - removed
                    
                    df['Source_List'] = file
                    all_dfs.append(df)
                    print(f"Loaded {len(df)} investors from {file}")
                    
                except Exception as e:
                    print(f"Error loading {file}: {str(e)}")
        
        if not all_dfs:
            raise ValueError("No valid CSV files found in directory")
        
        # Combine all dataframes
        combined_df = pd.concat(all_dfs, ignore_index=True)
        
        # Deduplicate based on both Name and LinkedIn URL
        # Keep the first occurrence if LinkedIn is missing
        combined_df['LinkedIn'] = combined_df['LinkedIn'].fillna('')
        deduped_df = combined_df.drop_duplicates(subset=['Name', 'LinkedIn'], keep='first')
        
        print(f"Removed {len(combined_df) - len(deduped_df)} duplicate entries")
        return deduped_df

    def extract_role_info(self, title: str) -> Dict[str, bool]:
        """Extract leadership roles from title"""
        title = str(title).lower()
        roles = {role: bool(re.search(pattern, title)) 
                for role, pattern in self.leadership_roles.items()}
        return roles

    def find_vc_website(self, firm_name: str, browser_context) -> str:
        """Search for VC firm website - simplified version with better error handling"""
        if pd.isna(firm_name) or firm_name.strip() == '':
            return ""
        
        page = None
        try:
            print(f"  Searching for website of: {firm_name}")
            page = browser_context.new_page()
            page.set_default_timeout(20000)  # Shorter timeout
            
            # Construct search query
            search_query = f"{firm_name} venture capital firm website"
            page.goto(f"https://www.bing.com/search?q={search_query}", wait_until='domcontentloaded')
            
            # Wait with timeout and fallbacks
            try:
                page.wait_for_selector("ol#b_results", state='visible', timeout=15000)
            except:
                # Try alternative selectors
                try:
                    page.wait_for_selector("main", timeout=5000)
                except:
                    pass
            
            time.sleep(1)  # Brief pause for page to render
            
            # Find first organic result with multiple selector attempts
            url = None
            selectors = ['li.b_algo a', 'a[href^="http"]', 'h2 a']
            
            for selector in selectors:
                try:
                    first_result = page.locator(selector).first
                    if first_result:
                        url = first_result.get_attribute('href')
                        if url and url.startswith('http'):
                            break
                except:
                    continue
            
            # Validate URL
            if url and url.startswith('http') and not any(x in url for x in [
                'bing.com', 'linkedin.com', 'crunchbase.com', 'bloomberg.com',
                'pitchbook.com', 'wikipedia.org'
            ]):
                print(f"  ✓ Found website: {url}")
                return url
            
            return ""
            
        except Exception as e:
            # Fail silently - just return empty string
            return ""
        
        finally:
            if page:
                try:
                    page.close()
                except:
                    pass

    def setup_pages(self, browser_context):
        """Create dedicated pages for LinkedIn and website scraping"""
        if not self.linkedin_page:
            self.linkedin_page = browser_context.new_page()
            self.linkedin_page.set_default_timeout(60000)
        
        if not self.website_page:
            self.website_page = browser_context.new_page()
            self.website_page.set_default_timeout(30000)

    def scrape_website_content(self, url: str, firm: str, browser_context) -> Tuple[str, List[Dict], List[str], str, str, str]:
        """Scrape website content and save as PDF"""
        if not url and firm:
            url = self.find_vc_website(firm, browser_context)
        
        if pd.isna(url) or not url.startswith('http'):
            return "", [], [], "", "", ""
        
        try:
            print(f"Scraping website: {url}")
            page = browser_context.new_page()
            page.set_default_timeout(30000)
            
            # Navigate and wait for load
            page.goto(url, wait_until='networkidle')
            page.wait_for_selector('body', state='visible')
            
            # Scroll to load everything
            total_height = page.evaluate("document.body.scrollHeight")
            view_height = page.evaluate("window.innerHeight")
            current_position = 0
            
            while current_position < total_height:
                page.evaluate(f"window.scrollTo(0, {current_position})")
                time.sleep(0.5)
                current_position += view_height
            
            # Get HTML content
            html_content = page.content()
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Extract text content
            for element in soup(['script', 'style', 'nav', 'header', 'footer']):
                element.decompose()
            web_content = soup.get_text(separator=' ', strip=True)
            
            # Extract portfolio companies
            portfolio = self.extract_portfolio_companies(soup)
            
            # Extract emails
            emails = self.extract_emails(soup)
            
            # Save PDF and screenshot
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_prefix = re.sub(r'[^a-zA-Z0-9]', '_', firm if firm else url.split('//')[-1])[:50]
            
            # Save PDF
            pdf_dir = self.directories['vc_pdfs']
            os.makedirs(pdf_dir, exist_ok=True)
            pdf_path = os.path.join(pdf_dir, f"website_{file_prefix}_{timestamp}.pdf")
            page.pdf(path=pdf_path)
            print(f"Saved website PDF: {pdf_path}")
            
            # Save screenshot
            screenshot_dir = self.directories['vc_screenshots']
            os.makedirs(screenshot_dir, exist_ok=True)
            screenshot_path = os.path.join(screenshot_dir, f"website_{file_prefix}_{timestamp}.png")
            page.screenshot(path=screenshot_path, full_page=True)
            print(f"Saved website screenshot: {screenshot_path}")
            
            # Run vision analysis on both
            vision_analysis = self.analyze_vision_content(screenshot_path, pdf_path)
            print("Completed vision analysis")
            
            return web_content, portfolio, emails, pdf_path, screenshot_path, vision_analysis
            
        except Exception as e:
            print(f"Error scraping website {url}: {str(e)}")
            return "", [], [], "", "", ""
        
        finally:
            page.close()

    def extract_emails(self, soup: BeautifulSoup) -> List[str]:
        """Extract email addresses more thoroughly"""
        emails = set()
        
        try:
            # Get all text content
            text = soup.get_text()
            
            # Basic email pattern
            email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
            
            # Find emails in text
            text_emails = re.findall(email_pattern, text)
            emails.update(text_emails)
            
            # Find emails in links
            for link in soup.find_all('a', href=True):
                href = link['href']
                if 'mailto:' in href:
                    email = href.split('mailto:')[-1].split('?')[0]
                    if re.match(email_pattern, email):
                        emails.add(email)
            
            # Find emails in contact forms
            contact_sections = soup.find_all(['div', 'section'], class_=lambda x: x and 
                ('contact' in x.lower() or 'email' in x.lower()))
            
            for section in contact_sections:
                section_emails = re.findall(email_pattern, section.get_text())
                emails.update(section_emails)
            
            return list(emails)
            
        except Exception as e:
            print(f"Error extracting emails: {str(e)}")
            return []

    def extract_portfolio_companies(self, soup: BeautifulSoup) -> List[Dict]:
        """Extract portfolio company information more aggressively"""
        portfolio = []
        
        try:
            # Get all text content
            text = soup.get_text()
            
            # Look for portfolio/investment sections
            portfolio_sections = soup.find_all(['div', 'section'], class_=lambda x: x and 
                any(term in x.lower() for term in ['portfolio', 'companies', 'investments']))
            
            # Also look for lists that might contain portfolio companies
            company_lists = soup.find_all(['ul', 'ol'], class_=lambda x: x and 
                any(term in x.lower() for term in ['portfolio', 'companies', 'investments']))
            
            # Process each section
            for section in portfolio_sections + company_lists:
                companies = section.find_all(['div', 'li', 'a'], class_=lambda x: x and 
                    ('company' in x.lower() or 'portfolio' in x.lower()))
                
                for company in companies:
                    name = company.get_text().strip()
                    url = company.get('href', '')
                    if name and len(name) > 2:  # Basic validation
                        portfolio.append({
                            'name': name,
                            'url': url
                        })
            
            # Look for patterns in text like "Portfolio: Company1, Company2"
            portfolio_matches = re.findall(r'portfolio:?\s*([^\.]+)', text, re.I)
            for match in portfolio_matches:
                companies = [c.strip() for c in match.split(',')]
                for company in companies:
                    if company and len(company) > 2:
                        portfolio.append({
                            'name': company,
                            'url': ''
                        })
            
            return list({p['name']: p for p in portfolio}.values())  # Deduplicate
            
        except Exception as e:
            print(f"Error extracting portfolio: {str(e)}")
            return []

    def encode_image(self, image_path):
        """Encode image to base64"""
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')

    def analyze_screenshot(self, screenshot_path: str) -> str:
        """Analyze website screenshot using OpenAI's vision API"""
        try:
            # Create base64 string
            with open(screenshot_path, "rb") as image_file:
                base64_image = base64.b64encode(image_file.read()).decode('utf-8')
            
            response = self.client.chat.completions.create(
                model="gpt-5-mini-2025-08-07",  # Using the correct model name
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": """Analyze this VC/investor website screenshot and extract:
                                1. Portfolio companies and their details (especially travel tech, social platforms, consumer apps)
                                2. Investment focus/thesis (travel tech, social platforms, marketplaces, consumer)
                                3. Investment stages they target
                                4. Contact information
                                5. Key team members
                                6. Any indication of accepting cold pitches"""
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ]
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            print(f"Error analyzing website screenshot: {str(e)}")
            return ""

    def analyze_website_content(self, content: str) -> Dict:
        """Analyze website content with cumulative scoring"""
        if not content:
            return {
                'travel_score': 0.0,
                'social_score': 0.0,
                'preseed_score': 0.0,
                'keywords': [],
                'accepts_cold_pitch': False
            }
        
        content = content.lower()
        scores = {'travel': 0, 'social': 0, 'preseed': 0}
        found_keywords = []
        
        # Travel tech keywords with weighted scoring (no cap)
        travel_keywords = {
            # Core focus areas (highest weights)
            'travel tech': 1.0,
            'travel technology': 1.0,
            'social travel': 1.0,
            'travel platform': 1.0,
            'travel marketplace': 0.9,
            'travel itinerary': 0.9,
            'travel planning': 0.9,
            'tourism tech': 0.8,
            'hospitality tech': 0.8,
            'travel discovery': 0.8,
            'travel sharing': 0.8,
            'local experiences': 0.8,
            'destination': 0.7,
            'trip planning': 0.7,
            'travel content': 0.7,
            
            # Travel industry terms
            'tourism': 0.6,
            'hospitality': 0.5,
            'travel': 0.5,
            'traveler': 0.4,
            'vacation': 0.3,
            'trip': 0.3,
            'itinerary': 0.4,
            'experiences': 0.4,
            'travel community': 0.6,
            'user-generated travel': 0.7
        }
        
        # Social/Platform keywords with weighted scoring
        social_keywords = {
            'social network': 0.8,
            'social platform': 0.8,
            'community': 0.7,
            'consumer social': 0.7,
            'user-generated content': 0.7,
            'social sharing': 0.6,
            'social commerce': 0.6,
            'platform': 0.5,
            'marketplace': 0.5,
            'sharing economy': 0.4,
            'social graph': 0.4,
            'content creator': 0.3,
            'influencer': 0.3,
            'mobile social': 0.4,
            'consumer app': 0.5,
            'B2C': 0.4,
            'remixable content': 0.6,
            'clone': 0.5  # For itinerary cloning feature
        }
        
        # Pre-seed indicators (max 1.0 point)
        preseed_keywords = {
            'pre-seed': 0.5,
            'preseed': 0.5,
            'first check': 0.4,
            'early stage': 0.3,
            'initial investment': 0.3,
            'first round': 0.3,
            'earliest stage': 0.3
        }
        
        # Calculate scores with context awareness and cumulative bonuses
        travel_term_count = 0
        social_term_count = 0
        platform_focus = False
        marketplace_focus = False
        community_focus = False
        
        for term, weight in travel_keywords.items():
            if term in content:
                # Base score
                scores['travel'] += weight
                travel_term_count += 1
                found_keywords.append(f"Travel: {term}")
                
                # Track focus areas
                if any(word in term for word in ['platform', 'marketplace', 'marketplace']):
                    platform_focus = True
                if any(word in term for word in ['community', 'social', 'sharing']):
                    community_focus = True
        
        # Bonus multipliers for multiple travel terms
        if travel_term_count > 3:
            scores['travel'] *= 1.2  # 20% bonus for diverse travel focus
        if travel_term_count > 5:
            scores['travel'] *= 1.3  # Additional 30% for strong travel focus
        
        # Bonus for platform/marketplace focus
        if platform_focus:
            scores['travel'] *= 1.3  # 30% bonus for platform focus
            found_keywords.append("Travel: Strong platform/marketplace alignment")
        
        # Social scoring with cumulative bonuses
        for term, weight in social_keywords.items():
            if term in content:
                scores['social'] += weight
                social_term_count += 1
                found_keywords.append(f"Social: {term}")
                
                if 'marketplace' in term:
                    marketplace_focus = True
                if 'community' in term or 'social' in term:
                    community_focus = True
        
        # Bonus for marketplace + community combination
        if marketplace_focus and community_focus:
            scores['social'] *= 1.3  # 30% bonus
            found_keywords.append("Social: Strong marketplace/community combination")
        
        # Pre-seed scoring with stage alignment bonus
        early_stage_count = 0
        for term, weight in preseed_keywords.items():
            if term in content:
                scores['preseed'] += weight
                early_stage_count += 1
                found_keywords.append(f"Stage: {term}")
        
        # Bonus for multiple early-stage indicators
        if early_stage_count > 1:
            scores['preseed'] *= 1.25  # 25% bonus for strong early-stage focus
        
        # Check for cold pitch acceptance
        cold_pitch_indicators = [
            'submit your pitch',
            'pitch us',
            'apply for funding',
            'submit your startup',
            'get in touch',
            'contact us'
        ]
        
        accepts_cold = any(indicator in content.lower() for indicator in cold_pitch_indicators)
        
        return {
            'travel_score': round(scores['travel'], 2),
            'social_score': round(scores['social'], 2),
            'preseed_score': round(scores['preseed'], 2),
            'keywords': found_keywords,
            'accepts_cold_pitch': accepts_cold
        }

    def parse_linkedin_pdf(self, pdf_path: str) -> Dict[str, str]:
        """Extract information from LinkedIn PDF with better section separation"""
        if not os.path.exists(pdf_path):
            return {
                'about': 'Error: PDF file not found',
                'experience': 'N/A'
            }
        
        try:
            with open(pdf_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                text = ''
                for page in reader.pages:
                    text += page.extract_text()
                
                # Split into sections
                sections = text.split('\n\n')
                
                about = 'N/A'
                experience_sections = []
                current_section = ''
                in_experience = False
                
                for section in sections:
                    section = section.strip()
                    
                    if 'About' in section:
                        about = section.replace('About', '').strip()
                        in_experience = False
                    elif 'Experience' in section:
                        in_experience = True
                        current_section = section
                    elif in_experience and section:
                        if any(x in section.lower() for x in ['education', 'skills', 'languages']):
                            in_experience = False
                        else:
                            experience_sections.append(section)
                
                experience = '\n\n'.join(experience_sections) if experience_sections else 'N/A'
                
                return {
                    'about': about,
                    'experience': experience
                }
                                
        except Exception as e:
            print(f"Error parsing PDF {pdf_path}: {str(e)}")
            return {
                'about': f"Error parsing PDF: {str(e)}",
                'experience': 'N/A'
            }

    def scrape_linkedin_profile(self, linkedin_url: str, browser_context) -> Dict[str, str]:
        """Download LinkedIn profile as PDF and extract information"""
        # Return default values since LinkedIn scraping is disabled
        return {
            'about': 'N/A',
            'experience': 'N/A',
            'pdf_path': ''
        }

    def login_to_linkedin(self, browser_context) -> bool:
        """Login to LinkedIn with cookie persistence"""
        try:
            # First try to load saved cookies
            try:
                if os.path.exists(self.linkedin_cookies_path):
                    with open(self.linkedin_cookies_path, 'r') as f:
                        cookies = json.load(f)
                    browser_context.add_cookies(cookies)
                    print("Loaded saved LinkedIn cookies")
                    
                    # Verify cookies work by visiting LinkedIn
                    page = browser_context.new_page()
                    page.goto("https://www.linkedin.com/feed")
                    time.sleep(3)
                    
                    # If we're on the feed page, cookies are valid
                    if page.url.startswith("https://www.linkedin.com/feed"):
                        print("Existing cookies are valid")
                        page.close()
                        return True
                    page.close()
            except Exception as e:
                print(f"Error loading cookies: {str(e)}")

            # If cookies don't exist or aren't valid, do manual login
            print("Attempting LinkedIn login...")
            page = browser_context.new_page()
            
            try:
                page.goto("https://www.linkedin.com/login")
                time.sleep(3)
                
                # Fill credentials from environment (never commit credentials)
                linkedin_email = os.getenv('LINKEDIN_EMAIL')
                linkedin_password = os.getenv('LINKEDIN_PASSWORD')
                if not linkedin_email or not linkedin_password:
                    print("LINKEDIN_EMAIL and LINKEDIN_PASSWORD not set - skipping LinkedIn login")
                    return False
                print("Entering LinkedIn credentials...")
                page.fill("#username", linkedin_email)
                page.fill("#password", linkedin_password)
                page.click("button[type='submit']")
                
                time.sleep(5)
                
                # Wait for successful login
                try:
                    page.wait_for_selector(".global-nav", timeout=30000)
                    print("LinkedIn login successful!")
                    
                    # Save the new cookies
                    cookies = browser_context.cookies()
                    with open(self.linkedin_cookies_path, 'w') as f:
                        json.dump(cookies, f)
                    print("Saved new LinkedIn cookies")
                    
                    return True
                    
                except Exception as e:
                    print(f"Login verification failed: {str(e)}")
                    
                    # Handle security verification
                    if "checkpoint" in page.url or "challenge" in page.url:
                        print("LinkedIn security verification required!")
                        input("Please complete the security verification in the browser and press Enter to continue...")
                        
                        if page.url.startswith("https://www.linkedin.com/feed"):
                            # Save cookies after manual verification
                            cookies = browser_context.cookies()
                            with open(self.linkedin_cookies_path, 'w') as f:
                                json.dump(cookies, f)
                            print("Saved new LinkedIn cookies after verification")
                            return True
                    return False
                    
            finally:
                page.close()
                
        except Exception as e:
            print(f"LinkedIn login error: {str(e)}")
            return False

    def get_historical_data(self, linkedin_url: str) -> Dict:
        """Get historical data from Final_Scraped.csv"""
        if pd.isna(linkedin_url) or linkedin_url == '':
            return {}
        
        # If no historical data available, return empty
        if len(self.final_scraped_df) == 0:
            return {}
        
        # Clean URL for matching
        linkedin_url = linkedin_url.strip().rstrip('/')
        
        # Find matching record - check both 'linkedin' and 'LinkedIn' column names
        linkedin_col = None
        for col in ['linkedin', 'LinkedIn']:
            if col in self.final_scraped_df.columns:
                linkedin_col = col
                break
        
        if linkedin_col is None:
            return {}
        
        # Find matching record
        historical = self.final_scraped_df[
            self.final_scraped_df[linkedin_col].astype(str).str.strip().str.rstrip('/') == linkedin_url
        ].to_dict('records')
        
        if historical:
            record = historical[0]
            try:
                min_inv = float(str(record.get('min_investment', '0')).replace('$', '').replace('K', '000').replace('M', '000000'))
                max_inv = float(str(record.get('max_investment', '0')).replace('$', '').replace('K', '000').replace('M', '000000'))
            except:
                min_inv = 0
                max_inv = 0
            
            return {
                'position': record.get('position', ''),
                'min_investment': min_inv,
                'max_investment': max_inv,
                'target_investment': record.get('target_investment', ''),
                'areas_of_interest': record.get('areas_of_interest', ''),
                'fund_size': record.get('fund_size', ''),
                'locations': record.get('locations', ''),
                'sectors': record.get('sectors', ''),
                'travel_score': float(record.get('Travel_Industry_Score', record.get('Health_Score', 0))),
                'social_score': float(record.get('Social_Platform_Score', record.get('Tech_Score', 0))),
                'previous_score': float(record.get('Total_Score', 0))
            }
        return {}

    def determine_investor_type(self, row, historical_data, web_content) -> Tuple[str, float]:
        """Determine investor type and corresponding bonus points"""
        
        # Default to lowest category
        investor_type = "Other"
        bonus_points = 0.0
        
        # Combine all relevant text for analysis
        combined_text = f"{row.get('Position', '')} {row.get('Firm', '')} {row.get('About', '')} {historical_data.get('position', '')} {web_content}".lower()
        
        # Check for angel investor (not associated with VC)
        if ("angel" in combined_text and not any(x in combined_text for x in ["venture capital", "vc partner", "principal"])):
            investor_type = "Angel"
            bonus_points = 3.0
        
        # Check for family office
        elif any(x in combined_text for x in ["family office", "family investment", "private investment office", "single family office", "multi family office"]):
            investor_type = "Family Office"
            bonus_points = 2.0
        
        # Check for Micro VC
        elif any(x in combined_text for x in ["micro vc", "micro-vc", "seed fund", "pre-seed fund"]):
            investor_type = "Micro VC"
            bonus_points = 1.0
        
        # Check for regular VC
        elif any(x in combined_text for x in ["venture capital", "vc partner", "venture partner", "principal"]):
            investor_type = "Regular VC"
            bonus_points = 0.5
        
        return investor_type, bonus_points

    def process_investors(self, limit: int = None):
        """Process investors with enhanced scoring and data collection
        
        Args:
            limit: Optional limit on number of investors to process (for testing)
        """
        try:
            output_dir = self.directories['scraped_results']
            os.makedirs(output_dir, exist_ok=True)
            
            # Find most recent output file
            existing_files = glob.glob(os.path.join(output_dir, 'enhanced_investor_scoring_*.csv'))
            results = []
            
            if existing_files:
                try:
                    most_recent = max(existing_files, key=os.path.getctime)
                    print(f"Found existing results file: {most_recent}")
                    
                    # Load existing results
                    existing_df = pd.read_csv(most_recent, na_filter=False)
                    results = existing_df.to_dict('records')
                    
                    # Get processed names to skip
                    processed_names = set(existing_df['Name'].str.lower())
                    remaining_investors = self.all_investors[~self.all_investors['Name'].str.lower().isin(processed_names)]
                    
                    print(f"Loaded {len(results)} existing results")
                    print(f"Remaining investors to process: {len(remaining_investors)}")
                    
                    output_file = most_recent
                    
                except Exception as e:
                    print(f"CRITICAL ERROR loading existing results: {str(e)}")
                    print("Please check the file and try again, or use --clear-results to start fresh")
                    sys.exit(1)
            else:
                # timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                output_file = os.path.join(output_dir, 'enhanced_investor_scoring_final.csv')
                remaining_investors = self.all_investors
            
            # Apply limit if specified (for testing)
            if limit:
                remaining_investors = remaining_investors.head(limit)
                print(f"\n🧪 TEST MODE: Processing only {limit} investors")
            
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(viewport={'width': 1920, 'height': 1080})
                
                try:
                    # Process remaining investors
                    for idx, row in remaining_investors.iterrows():
                        try:
                            print(f"\nProcessing {idx + 1}/{len(remaining_investors)}: {row['Name']}")
                            
                            # Get historical data
                            linkedin_url = row.get('LinkedIn', row.get('linkedin', ''))
                            historical_data = self.get_historical_data(linkedin_url)
                            
                            # Search and analyze investor info using Perplexity (modernized flow)
                            investor_info = self.search_investor_info(row['Name'], row.get('Firm', ''), context, linkedin_url)
                            
                            # Extract portfolio companies and emails from Perplexity results
                            perplexity_results = investor_info.get('perplexity_results', [])
                            portfolio = []
                            emails = []
                            
                            # Improved portfolio extraction from Perplexity content
                            seen_companies = set()
                            for result in perplexity_results:
                                content = result.get('text', '') or result.get('snippet', '')
                                if content:
                                    # Add result as portfolio source
                                    title = result.get('title', '')
                                    url = result.get('url', '')
                                    
                                    # Avoid duplicates
                                    if url not in seen_companies:
                                        portfolio.append({
                                            'name': title,
                                            'url': url,
                                            'source': 'perplexity',
                                            'content_preview': content[:200]  # Preview of content
                                        })
                                        seen_companies.add(url)
                                    
                                    # Extract email addresses from content
                                    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
                                    found_emails = re.findall(email_pattern, content)
                                    emails.extend(found_emails)
                            
                            # Deduplicate emails
                            emails = list(set(emails))
                            
                            # Default empty analysis if none returned
                            analysis = investor_info.get('analysis', {})
                            if not analysis:
                                analysis = {
                                    'thesis_fit': 0.0,
                                    'industry_fit': 0.0,
                                    'venture_round_fit': 0.0,
                                    'target_investment_fit': 0.0,
                                    'business_model_fit': 0.0,
                                    'team_strength': 0.0,
                                    'deal_flow': 0.0,
                                    'sector_expertise': 0.0,
                                    'technical_expertise': 0.0,
                                    'background_summary': '',
                                    'key_investments': [],
                                    'analysis_confidence': 0.0,
                                    'red_flags': [],
                                    'green_flags': []
                                }
                        
                            # Determine investor type and bonus points (simplified - no web_content needed)
                            investor_type, type_bonus = self.determine_investor_type(row, historical_data, '')
                            
                            # Calculate scores
                            scores = analysis
                            
                            # Get investment range bonus first
                            range_bonus, range_explanation = self.analyze_investment_range(row.get('Investment_Range', ''))
                        
                            results.append({
                                # Basic Info
                                'Name': row['Name'],
                                'Serial_Number': row.get('Serial_Number', ''),
                                'List_Source': row.get('List_Source', ''),
                                
                                # Profile Info
                                'Position': row.get('Position', ''),
                                'Firm': row.get('Firm', ''),
                                'About': row.get('About', ''),
                                'LinkedIn': row.get('LinkedIn', row.get('linkedin', '')),
                                'Location': row.get('Location', ''),
                                'Investment_Range': row.get('Investment_Range', ''),
                                'Target_Investment_Sectors': row.get('Target_Investment_Sectors', ''),
                                
                                # Signal Data
                                'Signal_Experience': row.get('Signal_Experience', ''),
                                'Signal_Education': row.get('Signal_Education', ''),
                                'Signal_Investments': row.get('Signal_Investments', ''),
                                
                                # Core Scoring (Travogram Focus)
                                'Travel_Industry_Score': scores.get('industry_fit', 0.0),
                                'Social_Platform_Score': scores.get('technical_expertise', 0.0),
                                'Preseed_Score': scores.get('venture_round_fit', 0.0),
                                'Geographic_Fit_New': self.calculate_geographic_fit(row.get('Location', '')),
                                'Leadership_Roles': json.dumps(self.extract_role_info(row.get('Position', ''))),
                                
                                # Website Data (from Perplexity results)
                                'Website': row.get('Website', ''),
                                'Perplexity_Sources': json.dumps([r.get('url', '') for r in perplexity_results]),
                                'Perplexity_Source_Count': len(perplexity_results),
                                
                                'Keywords_Found': json.dumps(scores.get('keywords', [])),
                                'Accepts_Cold_Pitch': scores.get('accepts_cold_pitch', False),
                                'Contact_Emails': json.dumps(emails),
                                'Portfolio_Companies': json.dumps(portfolio),
                                
                                # Analysis Results
                                'Analysis_Summary': scores.get('background_summary', ''),
                                'Data_Confidence_Score': scores.get('analysis_confidence', 0.0),
                                
                                # LinkedIn Data
                                'LinkedIn_About': 'N/A',
                                'LinkedIn_Experience': 'N/A',
                                
                                # New Scores
                                'Thesis_Fit_New': scores.get('thesis_fit', 0.0),
                                'Industry_Fit_New': scores.get('industry_fit', 0.0),
                                'Venture_Round_Fit_New': scores.get('venture_round_fit', 0.0),
                                'Target_Investment_Fit_New': scores.get('target_investment_fit', 0.0),
                                'Business_Model_Fit': scores.get('business_model_fit', 0.0),
                                'Team_Strength': scores.get('team_strength', 0.0),
                                'Deal_Flow_Quality': scores.get('deal_flow', 0.0),
                                'Sector_Expertise': scores.get('sector_expertise', 0.0),
                                'Technical_Expertise': scores.get('technical_expertise', 0.0),
                                
                                # Investment Range Analysis
                                'Check_Size_Bonus': range_bonus,
                                'Investment_Range_Analysis': range_explanation,
                                
                                # Calculate new total score (Travel/Social focus for Travogram)
                                'New_Total_Score': round(sum([
                                    # Core fit scores (0.0-1.0 each, except thesis_fit 0.0-2.0)
                                    float(scores.get('industry_fit', 0.0)),           # Travel Industry Score (0.0-1.0)
                                    float(scores.get('technical_expertise', 0.0)),    # Social Platform Score (0.0-1.0)
                                    float(scores.get('venture_round_fit', 0.0)),      # Preseed Score (0.0-1.0)
                                    float(self.calculate_geographic_fit(row.get('Location', ''))), # Geographic Fit (0.0-1.0)
                                    
                                    # Detailed fit scores (0.0-1.0 each)
                                    float(scores.get('thesis_fit', 0.0)),             # Thesis Fit (0.0-2.0) - Travel/Social alignment
                                    float(scores.get('target_investment_fit', 0.0)), # Target Investment Fit (0.0-1.0)
                                    float(scores.get('business_model_fit', 0.0)),    # Business Model Fit (0.0-1.0) - Consumer social/marketplace
                                    
                                    # Quality scores (0.0-1.0 each)
                                    float(scores.get('team_strength', 0.0)),         # Team Strength (0.0-1.0)
                                    float(scores.get('deal_flow', 0.0)),             # Deal Flow Quality (0.0-1.0)
                                    float(scores.get('sector_expertise', 0.0)),       # Sector Expertise (0.0-1.0) - Travel/Social depth
                                    
                                    # Bonus points
                                    float(range_bonus),                              # Check Size Bonus (0.0-2.0)
                                    float(type_bonus)                                # Investor Type Bonus (0.0-3.0) - Angel/Micro VC/etc
                                ]), 2),
                                # Max possible score: ~14.0 (11 base scores + 2.0 thesis + 2.0 range bonus + 3.0 type bonus)
                                
                                # Analysis Justifications
                                'AI_Scoring_Overview': json.dumps({
                                    'key_investments': scores.get('key_investments', []),
                                    'red_flags': scores.get('red_flags', []),
                                    'green_flags': scores.get('green_flags', []),
                                    'justification': scores.get('background_summary', '')
                                }),
                                
                                # Investor Classification
                                'Investor_Type': investor_type,
                                'Type_Bonus_Points': type_bonus,
                                
                                # Comprehensive Analysis
                                'Comprehensive_Analysis': self.generate_scoring_analysis(
                                    row, scores, type_bonus, investor_type
                                ),
                                
                                # Timestamps
                                'Scraped_Date': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            })
                            
                            # Save after every processed profile with proper handling of NaN values
                            df = pd.DataFrame(results)
                            # Replace NaN/None with empty strings before saving
                            df = df.fillna('')
                            df.to_csv(output_file, index=False)
                            print(f"Saved progress: {len(results)} investors processed")
                        
                        except Exception as e:
                            print(f"Error processing investor {row['Name']}: {str(e)}")
                            continue
                    
                except Exception as e:
                    print(f"Error in browser context: {str(e)}")
                finally:
                    browser.close()
            
            return pd.DataFrame(results) if results else None
        
        except Exception as e:
            print(f"Critical error in process_investors: {str(e)}")
            return None

    def calculate_geographic_fit(self, location: str) -> float:
        """Geographic fit scoring - preference for San Francisco / Bay Area"""
        if pd.isna(location) or not location or location.strip() == '':
            return 0.0
        
        location_lower = str(location).lower()
        
        # San Francisco / Bay Area - highest priority (1.0)
        bay_area_keywords = [
            'san francisco', 'sf', 'bay area', 'silicon valley',
            'palo alto', 'mountain view', 'cupertino', 'sunnyvale',
            'redwood city', 'menlo park', 'san mateo', 'foster city',
            'south san francisco', 'daly city', 'burlingame',
            'san jose', 'santa clara', 'fremont', 'hayward'
        ]
        
        if any(keyword in location_lower for keyword in bay_area_keywords):
            return 1.0
        
        # Other major tech hubs - moderate priority (0.5-0.7)
        major_tech_hubs = {
            'new york': 0.7, 'nyc': 0.7, 'new york city': 0.7,
            'los angeles': 0.6, 'la': 0.6, 'santa monica': 0.6,
            'seattle': 0.6, 'boston': 0.6, 'cambridge': 0.6,
            'austin': 0.5, 'chicago': 0.5, 'miami': 0.5,
            'denver': 0.5, 'portland': 0.5
        }
        
        for hub, score in major_tech_hubs.items():
            if hub in location_lower:
                return score
        
        # International major cities with tech/startup scenes (0.3-0.5)
        international_hubs = {
            'london': 0.5, 'berlin': 0.5, 'tel aviv': 0.5,
            'singapore': 0.4, 'tokyo': 0.4, 'sydney': 0.4,
            'toronto': 0.4, 'vancouver': 0.3, 'paris': 0.3
        }
        
        for hub, score in international_hubs.items():
            if hub in location_lower:
                return score
        
        # California (other cities) - some preference (0.3)
        if 'california' in location_lower or ', ca' in location_lower:
            return 0.3
        
        # Other US locations - minimal preference (0.1)
        if any(state in location_lower for state in [
            ', usa', ', us', 'united states', 'america'
        ]):
            return 0.1
        
        # No geographic preference for others (0.0)
        return 0.0
    
    def get_geographic_description(self, location: str) -> str:
        """Get human-readable geographic description"""
        if pd.isna(location) or not location.strip():
            return 'No location data'
        return f'Located in {location}'

    def validate_data_sources(self, web_content: str, portfolio: List[Dict], vision_analysis: str, 
                             linkedin_about: str, linkedin_experience: str, investor_data: pd.Series,
                             historical_data: Dict) -> Dict:
        """Validate and score all data sources"""
        default_result = {
            "validation_summary": "Error during validation",
            "confidence_score": 0.0,
            "discrepancies": [],
            "validated_info": {
                "role": "Unknown",
                "focus_areas": [],
                "investment_stage": "Unknown",
                "key_experience": "N/A",
                "investor_type": "Unknown",
                "scoring": {
                    "thesis_fit": 0.0,
                    "industry_fit": 0.0,
                    "venture_round_fit": 0.0,
                    "target_investment_fit": 0.0,
                    "business_model_fit": 0.0,
                    "team_strength": 0.0,
                    "deal_flow": 0.0,
                    "sector_expertise": 0.0,
                    "technical_expertise": 0.0
                }
            }
        }
        
        try:
            # Comprehensive angel detection
            is_angel = any(
                "angel" in str(val).lower() 
                for val in [
                    investor_data.get('List_Source', ''),
                    investor_data.get('Position', ''),
                    historical_data.get('position', '')
                ]
            )
            
            investor_type = "Angel investor" if is_angel else "VC investor"
            
            prompt = f"""Analyze these data sources about a {investor_type} specializing in travel tech, social platforms, or consumer marketplaces and return a JSON object with the following structure:
            {{
                "validation_summary": "Brief summary of data validation",
                "confidence_score": 0.95,  // Number between 0-1
                "discrepancies": ["List", "of", "discrepancies"],
                "validated_info": {{
                    "role": "Current role",
                    "focus_areas": ["List", "of", "focus", "areas"],
                    "investment_stage": "Primary investment stage",
                    "key_experience": "Summary of relevant experience",
                    "investor_type": "{investor_type}",
                    "scoring": {{
                        "thesis_fit": 0.00,        // 0.00-2.00 score
                        "industry_fit": 0.00,      // 0.00-1.00 score
                        "venture_round_fit": 0.00, // 0.00-1.00 score
                        "target_investment_fit": 0.00,
                        "business_model_fit": 0.00,
                        "team_strength": 0.00,
                        "deal_flow": 0.00,
                        "sector_expertise": 0.00,
                        "technical_expertise": 0.00
                    }}
                }}
            }}

            CRITICAL INFORMATION FROM LINKEDIN PDF:
            About Section:
            {linkedin_about}

            Experience Section:
            {linkedin_experience}

            Historical Context (if available):
            - Historical Sectors: {historical_data.get('sectors', '')}
            - Areas of Interest: {historical_data.get('areas_of_interest', '')}
            - Investment Focus: {historical_data.get('target_investment', '')}
            
            Website Content:
            {web_content[:1000]}...
            
            Portfolio Companies:
            {json.dumps(portfolio, indent=2)}
            
            SCORING GUIDELINES:
            1. LinkedIn PDF Content Weight:
               - Give higher confidence scores when LinkedIn PDF data is available
               - Use experience details to validate investment history
               - Look for travel tech/social platform/consumer keywords in About and Experience
               - Consider duration and relevance of experience

            2. Angel Investors MUST receive minimum scores:
               - Preseed score: 1.0
               - Venture round fit: 1.0
               - Travel/Social scores: 0.7
               - Sector expertise: 0.7
               - Technical expertise: 0.7
               - Team strength: 0.7
               - Industry fit: 0.7

            3. Key Scoring Factors:
               - Travel focus: travel tech, tourism, hospitality tech, travel marketplaces
               - Social focus: consumer social, social platforms, community, user-generated content
               - Consumer focus: B2C apps, marketplaces, sharing economy
               - Early-stage experience
               - Relevant sector expertise (travel, social, consumer)
               - Platform/marketplace experience
               - Investment track record
               - Successful exits

            Please analyze all sources carefully and provide detailed scoring based on these rules.
            """
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system", 
                        "content": "You are a data validation expert. Always respond with properly formatted JSON matching the requested structure exactly."
                    },
                    {
                        "role": "user", 
                        "content": prompt
                    }
                ],
                response_format={ "type": "json_object" }
            )
            
            validation_result = json.loads(response.choices[0].message.content)
            
            # Round all scores to 2 decimal places
            validation_result['confidence_score'] = round(float(validation_result['confidence_score']), 2)
            
            for key, value in validation_result['validated_info']['scoring'].items():
                validation_result['validated_info']['scoring'][key] = round(float(value), 2)
            
            if is_angel:
                # Force minimum scores for angels
                validation_result['validated_info']['scoring'] = {
                    'thesis_fit': round(max(validation_result['validated_info']['scoring'].get('thesis_fit', 0) + 0.5, 1.0), 2),
                    'industry_fit': round(max(validation_result['validated_info']['scoring'].get('industry_fit', 0), 0.7), 2),
                    'venture_round_fit': 1.00,
                    'target_investment_fit': round(max(validation_result['validated_info']['scoring'].get('target_investment_fit', 0), 0.7), 2),
                    'business_model_fit': round(validation_result['validated_info']['scoring'].get('business_model_fit', 0), 2),
                    'team_strength': round(max(validation_result['validated_info']['scoring'].get('team_strength', 0), 0.7), 2),
                    'deal_flow': round(validation_result['validated_info']['scoring'].get('deal_flow', 0), 2),
                    'sector_expertise': round(max(validation_result['validated_info']['scoring'].get('sector_expertise', 0), 0.7), 2),
                    'technical_expertise': round(max(validation_result['validated_info']['scoring'].get('technical_expertise', 0), 0.7), 2)
                }
            
            return validation_result
            
        except Exception as e:
            print(f"Error validating data sources: {str(e)}")
            return default_result

    def retry_with_backoff(self, func, max_retries=3):
        """Retry function with exponential backoff"""
        for attempt in range(max_retries):
            try:
                return func()
            except Exception as e:
                if attempt == max_retries - 1:  # Last attempt
                    raise e
                wait_time = (2 ** attempt) + random.uniform(0, 1)  # Exponential backoff with jitter
                print(f"Attempt {attempt + 1} failed, waiting {wait_time:.2f}s...")
                time.sleep(wait_time)

    def analyze_vision_content(self, screenshot_path: str, pdf_path: str) -> str:
        """Analyze both website screenshot and PDF using OpenAI's vision API"""
        try:
            # Create base64 strings for both files
            with open(screenshot_path, "rb") as image_file:
                base64_screenshot = base64.b64encode(image_file.read()).decode('utf-8')
            
            # Extract text from PDF
            pdf_text = ""
            if os.path.exists(pdf_path):
                with open(pdf_path, 'rb') as file:
                    reader = PyPDF2.PdfReader(file)
                    for page in reader.pages:
                        pdf_text += page.extract_text()
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": f"""Analyze this VC/investor website using both the screenshot and PDF content. 
                                Cross-reference the information to provide a comprehensive analysis of:

                                1. Portfolio Companies:
                                   - Names and descriptions (focus on travel tech, social platforms, consumer apps, marketplaces)
                                   - Investment stages
                                   - Success stories or exits
                                
                                2. Investment Strategy:
                                   - Focus areas and thesis (travel tech, social platforms, consumer social, marketplaces)
                                   - Target sectors
                                   - Stage preferences (especially pre-seed/seed)
                                   - Check sizes if mentioned
                                
                                3. Team Information:
                                   - Key team members
                                   - Their backgrounds
                                   - Relevant expertise (especially consumer, social, travel, marketplace)
                                
                                4. Engagement Approach:
                                   - Contact methods
                                   - Pitch submission process
                                   - Whether they accept cold pitches
                                
                                PDF Content for cross-reference:
                                {pdf_text[:2000]}...

                                Provide a structured analysis highlighting any discrepancies between the screenshot and PDF content, with special attention to travel tech and social platform investments."""
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_screenshot}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=4000
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            print(f"Error in vision analysis: {str(e)}")
            return f"Error analyzing content: {str(e)}"

    def clear_cookies(self):
        """Clear all saved cookies"""
        try:
            if os.path.exists(self.linkedin_cookies_path):
                os.remove(self.linkedin_cookies_path)
                print("Cleared LinkedIn cookies")
            if os.path.exists(self.google_cookies_path):
                os.remove(self.google_cookies_path)
                print("Cleared Google cookies")
        except Exception as e:
            print(f"Error clearing cookies: {str(e)}")

    def search_investor_info(self, name: str, firm: str, browser_context, linkedin_url: str = '') -> Dict[str, str]:
        """Use Perplexity API to search for investor information - modernized flow without PDFs"""
        try:
            # Skip if name is invalid
            if pd.isna(name) or not name or len(name.strip()) < 2:
                return {'perplexity_results': [], 'analysis': {}}
            
            # Clean firm name
            firm = "" if pd.isna(firm) else firm.strip()
            
            perplexity_results = []
            
            # Construct comprehensive search queries for Perplexity (MAX 5 queries per API limit)
            # Select most important queries for thorough coverage
            search_queries = [
                f"{name} {firm} investor profile background travel tech social platform consumer marketplace",
                f"{name} {firm} portfolio investments funding travel technology consumer social platforms",
                f"{name} {firm} investment thesis focus areas early stage pre-seed seed",
            ]
            
            if firm:
                # Add firm-specific queries (limit to 2 more to stay under 5 total)
                search_queries.extend([
                    f"{firm} venture capital firm portfolio companies travel tech social platforms",
                    f"{firm} investment focus thesis travel technology consumer social",
                ])
            else:
                # If no firm, add more investor-specific queries
                search_queries.extend([
                    f"{name} investor interview travel tech social platform consumer marketplace",
                    f"{name} portfolio companies investments consumer travel social",
                ])
            
            # Ensure we don't exceed 5 queries (Perplexity API limit)
            search_queries = search_queries[:5]
            
            print(f"  Searching Perplexity for: {name} {firm}")
            
            if self.perplexity_client:
                try:
                    # Use Perplexity search API - search with multiple queries
                    search = self.perplexity_client.search.create(query=search_queries)
                    
                    # Collect results with rich snippets
                    if hasattr(search, 'results') and search.results:
                        for result in search.results:
                            perplexity_results.append({
                                'title': getattr(result, 'title', ''),
                                'url': getattr(result, 'url', ''),
                                'snippet': getattr(result, 'snippet', '') if hasattr(result, 'snippet') else '',
                                'text': getattr(result, 'text', '') if hasattr(result, 'text') else ''
                            })
                    
                    print(f"  ✓ Found {len(perplexity_results)} results from Perplexity")
                    
                except Exception as e:
                    print(f"  Note: Perplexity search error: {str(e)[:100]}")
                    perplexity_results = []
            else:
                print(f"  Note: Perplexity client not available (API key not set)")
                perplexity_results = []
            
            # Analyze using Perplexity results directly (no PDFs needed)
            analysis = self.analyze_investor_with_perplexity(perplexity_results, name, firm, linkedin_url)
            
            return {
                'perplexity_results': perplexity_results,
                'analysis': analysis
            }
            
        except Exception as e:
            print(f"Error searching investor info for {name}: {str(e)}")
            return {'perplexity_results': [], 'analysis': {}}

    def find_personal_website(self, name: str, firm: str, browser_context) -> str:
        """Search for investor's personal website or blog"""
        try:
            page = browser_context.new_page()
            search_query = f"{name} {firm} personal website blog medium substack"
            page.goto(f"https://www.bing.com/search?q={search_query}")
            page.wait_for_selector("ol#b_results")
            
            # Look for personal website indicators
            for result in page.locator('li.b_algo').all()[:5]:
                url = result.locator('a').first.get_attribute('href')
                title = result.locator('h2').inner_text().lower()
                
                # Check if it looks like a personal site
                if any(x in url.lower() for x in [
                    'medium.com', 'substack.com', 'blog', 
                    name.lower().replace(' ', ''), 
                    name.lower().replace(' ', '-')
                ]):
                    return url
            return ""
        except Exception as e:
            print(f"Error finding personal website: {str(e)}")
            return ""
        finally:
            page.close()

    def search_news_articles(self, name: str, firm: str, browser_context) -> List[str]:
        """Search for recent news articles using web search"""
        try:
            page = browser_context.new_page()
            search_query = f"{name} {firm} investor interview funding news"
            page.goto(f"https://www.bing.com/search?q={search_query}")
            page.wait_for_selector("ol#b_results")
            
            urls = []
            # Get first 3 news results
            for result in page.locator('li.b_algo').all()[:3]:
                url = result.locator('a').first.get_attribute('href')
                if url:
                    urls.append(url)
            return urls
        except Exception as e:
            print(f"Error searching news: {str(e)}")
            return []
        finally:
            page.close()

    def search_investment_databases(self, name: str, firm: str, browser_context) -> List[str]:
        """Search investment databases using web search"""
        try:
            page = browser_context.new_page()
            search_query = f"site:crunchbase.com OR site:pitchbook.com {name} {firm} investor profile"
            page.goto(f"https://www.bing.com/search?q={search_query}")
            page.wait_for_selector("ol#b_results")
            
            urls = []
            # Get first 2 database results
            for result in page.locator('li.b_algo').all()[:2]:
                url = result.locator('a').first.get_attribute('href')
                if url and ('crunchbase.com' in url or 'pitchbook.com' in url):
                    urls.append(url)
            return urls
        except Exception as e:
            print(f"Error searching databases: {str(e)}")
            return []
        finally:
            page.close()

    def save_website_as_pdf(self, url: str, pdf_path: str, browser_context) -> str:
        """Save website as PDF only (no screenshot for investors)"""
        try:
            page = browser_context.new_page()
            page.set_default_timeout(30000)
            
            # Navigate and wait for load
            page.goto(url, wait_until='networkidle')
            page.wait_for_selector('body', state='visible')
            
            # Scroll to load everything
            total_height = page.evaluate("document.body.scrollHeight")
            view_height = page.evaluate("window.innerHeight")
            current_position = 0
            
            while current_position < total_height:
                page.evaluate(f"window.scrollTo(0, {current_position})")
                time.sleep(0.5)
                current_position += view_height
            
            # Save PDF only
            page.pdf(path=pdf_path)
            print(f"Saved PDF: {pdf_path}")
            
            return pdf_path
            
        except Exception as e:
            print(f"Error saving website {url}: {str(e)}")
            return ""
        
        finally:
            page.close()

    def format_source_content(self, pdf_texts: Dict) -> str:
        """Format source content for GPT analysis"""
        formatted = ""
        for source_type, content in pdf_texts.items():
            formatted += f"\n{source_type.upper()} SOURCE ({content['url']})\n"
            formatted += f"{'='*80}\n"
            formatted += f"Key Excerpts:\n{content['text'][:2000]}\n"
            formatted += f"{'-'*40}\n"
        return formatted

    def analyze_investor_with_perplexity(self, perplexity_results: List[Dict], name: str, firm: str, linkedin_url: str = '') -> Dict:
        """Analyze investor using Perplexity search results - modernized flow without PDFs"""
        try:
            # Format Perplexity results with rich content
            perplexity_text = ""
            if perplexity_results:
                perplexity_text = "\nPERPLEXITY SEARCH RESULTS & ANALYSIS:\n"
                perplexity_text += "="*80 + "\n"
                for idx, result in enumerate(perplexity_results[:20], 1):  # Use top 20 results for thorough coverage
                    perplexity_text += f"\n{idx}. {result.get('title', 'No title')}\n"
                    perplexity_text += f"   URL: {result.get('url', '')}\n"
                    # Use full text if available, otherwise snippet - increased to 800 chars for more context
                    content = result.get('text', '') or result.get('snippet', '')
                    if content:
                        perplexity_text += f"   Content: {content[:800]}\n"  # More content per result for thorough analysis
                perplexity_text += "="*80 + "\n"
            
            # Get historical data using LinkedIn URL if provided
            historical_data = self.get_historical_data(linkedin_url)
            
            # Use Perplexity results as the primary source
            all_sources = perplexity_text
            
            # Create analysis prompt
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert venture analyst specializing in travel tech, social platforms, and consumer marketplaces."
                    },
                    {
                        "role": "user", 
                        "content": f"""Analyze this investor's fit for Travogram, a consumer social travel platform that turns travel inspiration into actual itineraries. Instead of generic blog posts or AI-made filler, Travogram lets users browse real trips created by other travelers — day-by-day plans, must-do experiences, neighborhoods to stay in, and cost breakdowns. Travelers can save or "clone" any trip, customize it to their dates, and build a shareable itinerary in minutes. The core wedge: travel is social. People already ask friends "where should I go, what should I skip, can you just send me your plan?" Travogram makes that public, structured, and remixable. Long-term, it becomes a marketplace for trusted itineraries, local recs, and eventually local experiences.

INVESTOR INFORMATION:
Name: {name}
Firm: {firm}

HISTORICAL DATA:
{json.dumps(historical_data, indent=2)}

PERPLEXITY SEARCH RESULTS AND ANALYSIS:
{all_sources[:12000]}

EVALUATION CRITERIA:
- Travel tech/social platform focus
- Consumer social or marketplace experience
- Early-stage investment experience (pre-seed/seed)
- Platform/marketplace expertise
- Investment range fit
- Team and leadership experience
- Portfolio relevance to travel/social/consumer
- Geographic presence (if relevant)

Return a complete JSON object with ALL of these fields:
{{
    "thesis_fit": <0.0-2.0>,  // Overall thesis alignment with travel/social platforms
    "industry_fit": <0.0-1.0>,  // Travel tech/social platform expertise and investments
    "venture_round_fit": <0.0-1.0>,  // Early-stage investment focus (pre-seed/seed)
    "target_investment_fit": <0.0-1.0>,  // Check size alignment
    "business_model_fit": <0.0-1.0>,  // Consumer social/marketplace experience
    "team_strength": <0.0-1.0>,  // Leadership and value add
    "deal_flow": <0.0-1.0>,  // Investment activity quality
    "sector_expertise": <0.0-1.0>,  // Domain knowledge depth (travel/social/consumer)
    "technical_expertise": <0.0-1.0>,  // Platform/marketplace technical background
    "background_summary": "Detailed analysis of investor background",
    "key_investments": ["Most relevant travel tech/social platform/consumer investments"],
    "analysis_confidence": <0.0-1.0>,  // Based on data quality
    "red_flags": ["Any concerns about fit"],
    "green_flags": ["Strong positive indicators"],
    "accepts_cold_pitch": false,  // Based on available information
    "keywords": ["Relevant keywords found"]
}}

SCORING GUIDELINES:
1. thesis_fit (0.0-2.0) - MAXIMUM 2.0 TOTAL:
   - Base: 1.0 if strong travel tech + social platform background
   - Add up to 0.3 for consumer marketplace experience (if strong)
   - Add up to 0.3 for user-generated content/social sharing focus (if strong)
   - Add up to 0.4 for travel itinerary/planning experience (if strong)
   - IMPORTANT: Total must not exceed 2.0 - scale increments based on strength of evidence

2. Core fit scores (industry_fit, technical_expertise, venture_round_fit, sector_expertise):
   - For ANGEL investors: These scores should be >= 0.7 (angels typically have broad fit)
   - For VC investors: Scale 0.0-1.0 based on specific expertise and evidence strength
   - Round to nearest 0.1

3. All other scores (0.0-1.0):
   - Scale based on evidence strength found in Perplexity results
   - Round to nearest 0.1

4. Confidence score (analysis_confidence):
   - 1.0: >= 15 Perplexity results with rich, detailed content (multiple sources, comprehensive coverage)
   - 0.8: 10-14 results with good detail (solid coverage)
   - 0.5: 5-9 results with some detail (limited coverage)
   - 0.3: < 5 results or minimal content (sparse information)
   - Base on actual result count and content quality"""
                    }
                ],
                response_format={"type": "json_object"}
            )
            
            # Parse and validate response
            analysis = json.loads(response.choices[0].message.content)
            
            # Validate scores
            analysis['thesis_fit'] = round(min(max(float(analysis['thesis_fit']), 0.0), 2.0), 2)
            for key in ['industry_fit', 'venture_round_fit', 'target_investment_fit', 
                       'business_model_fit', 'team_strength', 'deal_flow', 
                       'sector_expertise', 'technical_expertise']:
                analysis[key] = round(min(max(float(analysis[key]), 0.0), 1.0), 2)
            
            return analysis
            
        except Exception as e:
            print(f"Error analyzing investor data: {str(e)}")
            return {}
    
    def analyze_investor_pdfs(self, pdfs: List[Dict], name: str, firm: str) -> Dict:
        try:
            # Extract text from all PDFs
            pdf_texts = {}
            
            for pdf in pdfs:
                try:
                    with open(pdf['pdf_path'], 'rb') as file:
                        reader = PyPDF2.PdfReader(file)
                        text = ''
                        for page in reader.pages:
                            text += page.extract_text()
                        pdf_texts[pdf['type']] = {
                            'text': text[:2000],
                            'url': pdf['url'].replace('%', '%%')
                        }
                except Exception as e:
                    print(f"Error processing PDF {pdf['pdf_path']}: {str(e)}")
                    continue
            
            # Get historical data
            historical_data = self.get_historical_data(name)
            
            # Format each source type separately
            sources_text = ""
            for source_type, content in pdf_texts.items():
                sources_text += f"\n{source_type.upper()} SOURCE ({content['url']}):\n"
                sources_text += f"{'='*80}\n"
                sources_text += f"{content['text']}\n"
                sources_text += f"{'-'*80}\n"
            
            # Create analysis prompt
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert venture analyst specializing in travel tech, social platforms, and consumer marketplaces."
                    },
                    {
                        "role": "user", 
                        "content": f"""Analyze this investor's fit for Travogram, a consumer social travel platform that turns travel inspiration into actual itineraries. Instead of generic blog posts or AI-made filler, Travogram lets users browse real trips created by other travelers — day-by-day plans, must-do experiences, neighborhoods to stay in, and cost breakdowns. Travelers can save or "clone" any trip, customize it to their dates, and build a shareable itinerary in minutes. The core wedge: travel is social. People already ask friends "where should I go, what should I skip, can you just send me your plan?" Travogram makes that public, structured, and remixable. Long-term, it becomes a marketplace for trusted itineraries, local recs, and eventually local experiences.

INVESTOR INFORMATION:
Name: {name}
Firm: {firm}

HISTORICAL DATA:
{json.dumps(historical_data, indent=2)}

SOURCES ANALYZED:
{sources_text}

EVALUATION CRITERIA:
- Travel tech/social platform focus
- Consumer social or marketplace experience
- Early-stage investment experience (pre-seed/seed)
- Platform/marketplace expertise
- Investment range fit
- Team and leadership experience
- Portfolio relevance to travel/social/consumer
- Geographic presence (if relevant)

Return a complete JSON object with ALL of these fields:
{{
    "thesis_fit": <0.0-2.0>,  // Overall thesis alignment with travel/social platforms
    "industry_fit": <0.0-1.0>,  // Travel tech/social platform expertise and investments
    "venture_round_fit": <0.0-1.0>,  // Early-stage investment focus (pre-seed/seed)
    "target_investment_fit": <0.0-1.0>,  // Check size alignment
    "business_model_fit": <0.0-1.0>,  // Consumer social/marketplace experience
    "team_strength": <0.0-1.0>,  // Leadership and value add
    "deal_flow": <0.0-1.0>,  // Investment activity quality
    "sector_expertise": <0.0-1.0>,  // Domain knowledge depth (travel/social/consumer)
    "technical_expertise": <0.0-1.0>,  // Platform/marketplace technical background
    "background_summary": "Detailed analysis of investor background",
    "key_investments": ["Most relevant travel tech/social platform/consumer investments"],
    "analysis_confidence": <0.0-1.0>,  // Based on data quality
    "red_flags": ["Any concerns about fit"],
    "green_flags": ["Strong positive indicators"],
    "accepts_cold_pitch": false,  // Based on available information
    "keywords": ["Relevant keywords found"]
}}

SCORING GUIDELINES:
1. thesis_fit (0.0-2.0):
   - Must be >= 1.0 if strong travel tech + social platform background
   - Add 0.5 for consumer marketplace experience
   - Add 0.5 for user-generated content/social sharing focus
   - Add 0.5 for travel itinerary/planning experience

2. All other scores (0.0-1.0):
   - Must be >= 0.7 for angel investors
   - Scale based on evidence strength
   - Round to nearest 0.1

3. Confidence score:
   - 1.0: Multiple verified sources
   - 0.8: Good but incomplete data
   - 0.5: Limited information
   - 0.3: Minimal verifiable data"""
                    }
                ],
                response_format={"type": "json_object"}
            )
            
            # Parse and validate response
            analysis = json.loads(response.choices[0].message.content)
            
            # Validate scores
            analysis['thesis_fit'] = round(min(max(float(analysis['thesis_fit']), 0.0), 2.0), 2)
            for key in ['industry_fit', 'venture_round_fit', 'target_investment_fit', 
                       'business_model_fit', 'team_strength', 'deal_flow', 
                       'sector_expertise', 'technical_expertise']:
                analysis[key] = round(min(max(float(analysis[key]), 0.0), 1.0), 2)
            
            return analysis
            
        except Exception as e:
            print(f"Error analyzing PDFs: {str(e)}")
            return {}

    def search_web(self, query: str, num_results: int, browser_context) -> List[str]:
        """Search web using Bing and return URLs"""
        page = None
        try:
            page = browser_context.new_page()
            page.set_default_timeout(45000)  # Increase timeout
            
            # Encode query for URL
            encoded_query = query.replace(' ', '+')
            page.goto(f"https://www.bing.com/search?q={encoded_query}", wait_until='domcontentloaded')
            
            # Wait for results with multiple fallback selectors and longer timeout
            try:
                page.wait_for_selector("ol#b_results", state='visible', timeout=30000)
            except:
                # Try alternative selectors
                try:
                    page.wait_for_selector("main", timeout=10000)
                except:
                    pass  # Continue anyway
            
            # Give page time to render
            time.sleep(2)
            
            urls = []
            # Try multiple selectors for results
            selectors = ['li.b_algo', 'li[class*="b_algo"]', '.b_algo']
            results = []
            
            for selector in selectors:
                try:
                    results = page.locator(selector).all()[:num_results]
                    if results:
                        break
                except:
                    continue
            
            for result in results:
                try:
                    url = result.locator('a').first.get_attribute('href')
                    if url and url.startswith('http') and not any(x in url.lower() for x in [
                        'linkedin.com', 'facebook.com', 'twitter.com', 
                        'instagram.com', 'youtube.com', 'bing.com'
                    ]):
                        urls.append(url)
                except:
                    continue
        
            return urls
        
        except Exception as e:
            print(f"Error searching web for {query}: {str(e)}")
            return []
        
        finally:
            if page:
                try:
                    page.close()
                except:
                    pass

    def extract_keywords(self, text: str) -> List[str]:
        """Extract relevant keywords from text"""
        keywords = set()
        
        # Define keyword patterns
        patterns = {
            'investment_stage': [
                r'pre.?seed', r'seed', r'series [a-c]', r'early.?stage',
                r'angel', r'first check', r'initial round'
            ],
            'sectors': [
                r'travel.?tech', r'travel technology', r'social.?platform',
                r'consumer.?social', r'travel.?marketplace', r'tourism.?tech',
                r'hospitality.?tech', r'social.?travel', r'travel.?itinerary',
                r'consumer.?app', r'marketplace', r'sharing.?economy',
                r'user.?generated', r'travel.?planning', r'trip.?planning'
            ],
            'check_size': [
                r'\$\d+k', r'\$\d+m', r'\$\d+[km] ?- ?\$\d+[km]',
                r'\d+k', r'\d+m', r'\d+[km] ?- ?\d+[km]'
            ]
        }
        
        # Search for each pattern
        for category, pattern_list in patterns.items():
            for pattern in pattern_list:
                matches = re.findall(pattern, text.lower())
                keywords.update(matches)
        
        return list(keywords)

    def analyze_investment_range(self, range_str: str) -> Tuple[float, str]:
        """Analyze investment range and return bonus points and explanation"""
        try:
            if pd.isna(range_str):
                return 0.0, "No investment range data available"
            
            # Extract numbers from range
            numbers = re.findall(r'[\d,]+', range_str.replace('$', ''))
            if len(numbers) >= 2:
                max_amount = float(numbers[1].replace(',', ''))
                
                if max_amount >= 1000000:
                    return 2.0, f"Large check size capability ({max_amount:,.0f}): +2.0 points"
                elif max_amount >= 500000:
                    return 1.0, f"Medium-large check size ({max_amount:,.0f}): +1.0 point"
                elif max_amount >= 250000:
                    return 0.5, f"Medium check size ({max_amount:,.0f}): +0.5 points"
                else:
                    return 0.0, f"Small check size ({max_amount:,.0f}): +0.0 points"
                
            return 0.0, "Could not parse investment range"
            
        except Exception as e:
            return 0.0, f"Error analyzing investment range: {str(e)}"

    def generate_scoring_analysis(self, row: Dict, scores: Dict, type_bonus: float, 
                                investor_type: str) -> str:
        """Generate comprehensive scoring analysis"""
        
        # Get investment range bonus
        range_bonus, range_explanation = self.analyze_investment_range(row.get('Investment_Range', ''))
        
        analysis = f"""Scoring Breakdown:
-----------------
Investor Type: {investor_type} ({'+' if type_bonus > 0 else ''}{type_bonus} bonus points)

Travel Industry Score ({scores.get('industry_fit', 0.0):.1f}): Based on travel tech/social platform expertise and investments

Social Platform Score ({scores.get('technical_expertise', 0.0):.1f}): Based on social platform, consumer apps, and marketplace investments

Preseed Score ({scores.get('venture_round_fit', 0.0):.1f}): Based on investment stage preferences (pre-seed/seed focus)

Thesis Fit ({scores.get('thesis_fit', 0.0):.1f}): {scores.get('background_summary', 'No summary available')}

Industry Alignment ({scores.get('industry_fit', 0.0):.1f}): Focus areas - {', '.join(scores.get('key_investments', ['No focus areas found']))}

Deal Quality ({scores.get('deal_flow', 0.0):.1f}): Portfolio strength and relevance to travel tech/social platforms/consumer marketplaces

Team Strength ({scores.get('team_strength', 0.0):.1f}): Based on leadership roles and experience

Platform/Marketplace Expertise ({scores.get('technical_expertise', 0.0):.1f}): Technical background and platform/marketplace experience

Geographic Fit ({self.calculate_geographic_fit(row.get('Location', '')):.1f}): {self.get_geographic_description(row.get('Location', ''))}

Investment Range: {range_explanation}

Overall Confidence: {scores.get('analysis_confidence', 0.0):.2f}

Key Findings:
------------
{scores.get('background_summary', 'No summary available')}

{'Accepts cold pitches' if scores.get('accepts_cold_pitch', False) else 'No indication of accepting cold pitches'}

Red Flags:
{chr(10).join(['- ' + flag for flag in scores.get('red_flags', ['None identified'])])}

Green Flags:
{chr(10).join(['- ' + flag for flag in scores.get('green_flags', ['None identified'])])}
"""
        return analysis

if __name__ == "__main__":
    print("="*80)
    print("🚀 STARTING INVESTOR SCORING PROCESS")
    print("="*80)
    print("\nStep 1: Initializing...")
    sys.stdout.flush()
    
    sanitized_lists_dir = '/Users/sparshgarg/CursorProjects/Travogram/Sanitized_Lists'
    print(f"📁 Sanitized lists directory: {sanitized_lists_dir}")
    sys.stdout.flush()
    
    try:
        scorer = UpdatedInvestorScoring(sanitized_lists_dir)
        print("✓ Initialization complete\n")
        sys.stdout.flush()
    except Exception as e:
        print(f"❌ ERROR during initialization: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # Check for --clear-cookies argument
    if len(sys.argv) > 1 and sys.argv[1] == '--clear-cookies':
        scorer.clear_cookies()
        print("Cookies cleared. Please run the script again without --clear-cookies to process investors.")
        sys.exit(0)
    
    # Check for --test argument to process only 5 investors
    limit = None
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        limit = 5
        print("\n🧪 TEST MODE: Processing only 5 investors with Perplexity\n")
    else:
        print(f"\n📊 FULL MODE: Processing all investors from scraped lists\n")
    
    sys.stdout.flush()
    
    print("Step 2: Starting investor processing...")
    sys.stdout.flush()
    
    try:
        results_df = scorer.process_investors(limit=limit)
        print("\n" + "="*80)
        print("✅ PROCESSING COMPLETE")
        print("="*80)
        if results_df is not None and len(results_df) > 0:
            print(f"\n📈 Results: {len(results_df)} investors scored")
            print(f"📄 Output file location: {scorer.directories['scraped_results']}")
        sys.stdout.flush()
    except Exception as e:
        print(f"\n❌ ERROR during processing: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1) 