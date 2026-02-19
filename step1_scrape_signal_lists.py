import requests
import pandas as pd
from time import sleep

class NFXInvestorScraper:
    def __init__(self):
        self.base_url = "https://signal-api.nfx.com/graphql"
        self.headers = {
            'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36',
            'content-type': 'application/json',
            'origin': 'https://signal.nfx.com',
            'referer': 'https://signal.nfx.com/'
        }
        
        self.target_lists = [
            'social-networks-pre-seed',
            'travel-pre-seed',
        ]

    def get_query(self, slug, after=None):
        return {
            "operationName": "vclInvestors",
            "variables": {
                "slug": slug,
                "order": [{}],
                "after": after
            },
            "query": """
            query vclInvestors($slug: String!, $after: String) {
                list(slug: $slug) {
                    id
                    slug
                    investor_count
                    scored_investors(first: 50, after: $after) {
                        pageInfo {
                            hasNextPage
                            endCursor
                            __typename
                        }
                        edges {
                            node {
                                id
                                person {
                                    name
                                    linkedin_url
                                    twitter_url
                                }
                                position
                                min_investment
                                max_investment
                                target_investment
                                areas_of_interest_freeform
                                firm {
                                    name
                                    current_fund_size
                                }
                                investment_locations {
                                    display_name
                                }
                                investor_lists {
                                    slug
                                    stage
                                    vertical {
                                        display_name
                                    }
                                }
                                __typename
                            }
                            __typename
                        }
                        __typename
                    }
                }
            }
            """
        }

    def scrape_list(self, slug):
        results = pd.DataFrame()
        has_next_page = True
        after = None
        
        while has_next_page:
            try:
                payload = self.get_query(slug, after)
                response = requests.post(self.base_url, headers=self.headers, json=payload)
                
                if response.status_code != 200:
                    print(f"Error: Status code {response.status_code}")
                    break
                
                data = response.json()
                
                if 'errors' in data:
                    print(f"GraphQL errors: {data['errors']}")
                    break
                
                investor_data = data['data']['list']['scored_investors']['edges']
                total_count = data['data']['list']['investor_count']
                
                df = pd.json_normalize(investor_data)
                results = pd.concat([results, df], ignore_index=True)
                
                print(f'Processed {len(results)} of {total_count} investors')
                
                # Update pagination
                page_info = data['data']['list']['scored_investors']['pageInfo']
                has_next_page = page_info['hasNextPage']
                after = page_info['endCursor']
                
                sleep(1)  # Rate limiting
                
            except Exception as e:
                print(f"Error processing page: {str(e)}")
                break
        
        return results

    def process_results(self, df):
        """Clean and format the results"""
        try:
            # Flatten nested columns and rename for clarity
            df['name'] = df['node.person.name']
            df['list_source'] = df['list_slug']
            df['linkedin'] = df['node.person.linkedin_url']
            df['twitter'] = df['node.person.twitter_url']
            df['position'] = df['node.position']
            df['min_investment'] = df['node.min_investment']
            df['max_investment'] = df['node.max_investment']
            df['target_investment'] = df['node.target_investment']
            df['areas_of_interest'] = df['node.areas_of_interest_freeform']
            df['firm'] = df['node.firm.name']
            df['fund_size'] = df['node.firm.current_fund_size']
            df['locations'] = df['node.investment_locations'].apply(lambda x: ', '.join([loc['display_name'] for loc in x]))
            
            # Updated sectors column using investor_lists
            df['sectors'] = df['node.investor_lists'].apply(
                lambda x: ', '.join(set([
                    f"{item['vertical']['display_name']} ({item['stage']})" 
                    for item in x 
                    if item.get('vertical') and item['vertical'].get('display_name')
                ]))
            )
            
            columns_to_keep = [
                'name', 'list_source', 'position', 'firm', 'linkedin', 'twitter',
                'min_investment', 'max_investment', 'target_investment',
                'areas_of_interest', 'fund_size', 'locations', 'sectors'
            ]
            
            return df[columns_to_keep]
            
        except Exception as e:
            print(f"Error processing results: {e}")
            return df

    def scrape_all_lists(self):
        all_results = pd.DataFrame()
        
        for slug in self.target_lists:
            print(f"\nScraping {slug}...")
            results = self.scrape_list(slug)
            results['list_slug'] = slug
            all_results = pd.concat([all_results, results], ignore_index=True)
        
        # Process and save results
        cleaned_results = self.process_results(all_results)
        filename = f"travogram_investors_nfx_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.csv"
        cleaned_results.to_csv(filename, index=False)
        print(f"\nResults saved to {filename}")
        
        return cleaned_results

    def get_schema_query(self):
        return {
            "query": """
            query IntrospectionQuery {
              __schema {
                types {
                  name
                  fields {
                    name
                    type {
                      name
                    }
                  }
                }
              }
            }
            """
        }

    def explore_schema(self):
        """Print out the available fields for InvestorProfile"""
        response = requests.post(
            self.base_url,
            headers=self.headers,
            json=self.get_schema_query()
        )
        print("Status Code:", response.status_code)
        print("Response:", response.text)
        
        try:
            data = response.json()
            if 'errors' in data:
                print("\nGraphQL Errors:", data['errors'])
            elif 'data' in data:
                # Original schema exploration code
                for type_info in data['data']['__schema']['types']:
                    if type_info['name'] == 'InvestorProfile':
                        print("\nAvailable fields for InvestorProfile:")
                        for field in type_info['fields']:
                            print(f"- {field['name']}: {field['type']['name']}")
        except Exception as e:
            print("Error parsing response:", e)

if __name__ == "__main__":
    scraper = NFXInvestorScraper()
    results = scraper.scrape_all_lists()