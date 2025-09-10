#!/usr/bin/env python3
"""
Simple OpenCTI GraphQL Scraper Example
Minimal example showing how to use CursorPaginatedScraper with OpenCTI
"""

import os
from pagenators import CursorPaginatedScraper

def main():
    # Configuration
    OPENCTI_URL = os.getenv("OPENCTI_NETMANAGEIT_URL", "https://opencti.netmanageit.com/graphql")
    OPENCTI_TOKEN = os.getenv("OPENCTI_NETMANAGEIT_TOKEN")
    
    # GraphQL query (simplified for demo)
    query = """
    query StixCyberObservables($count: Int!, $cursor: ID) { 
        stixCyberObservables(first: $count, after: $cursor) { 
            edges { 
                node { 
                    id 
                    entity_type 
                    observable_value 
                    created_at 
                } 
                cursor 
            } 
            pageInfo { 
                endCursor 
                hasNextPage 
            } 
        } 
    }
    """
    
    # Create scraper
    scraper = CursorPaginatedScraper(
        base_url=OPENCTI_URL,
        method="POST",
        request_type="GraphQL",
        body={
            "query": query,
            "variables": {"count": 100}
        },
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {OPENCTI_TOKEN}",
        },
        rate_limit=1.0
    )
    
    # Configure for OpenCTI's cursor pagination
    scraper.set_pagination_config(cursor_param="cursor", page_size=100)
    scraper.set_data_config(
        data_key="data.stixCyberObservables.edges",
        has_next_key="data.stixCyberObservables.pageInfo.hasNextPage",
        next_cursor_key="data.stixCyberObservables.pageInfo.endCursor"
    )
    
    print("Scraping OpenCTI observables...")
    
    # Scrape data
    try:
        for page_info in scraper.yield_pages(max_pages=3):
            observables = page_info["data"]
            cursor = page_info.get("cursor", "None")
            
            print(f"Page (cursor: {cursor}): {len(observables)} observables")
            
            for obs in observables[:3]:  # Show first 3
                node = obs.get("node", {})
                print(f"  - {node.get('entity_type')}: {node.get('observable_value')}")
            
            if len(observables) > 3:
                print(f"  ... and {len(observables) - 3} more")
                
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
