#!/usr/bin/env python3
"""
OpenCTI GraphQL Scraper Example
Uses CursorPaginatedScraper to fetch StixCyberObservables from OpenCTI API
"""

import os
from pagenators import CursorPaginatedScraper

def main():
    # OpenCTI configuration
    OPENCTI_URL = os.getenv("OPENCTI_NETMANAGEIT_URL", "https://opencti.netmanageit.com/graphql")
    OPENCTI_TOKEN = os.getenv("OPENCTI_NETMANAGEIT_TOKEN")
    
    # GraphQL query for StixCyberObservables
    query = """
    query StixCyberObservablesWithDetails($types: [String], $search: String, $count: Int!, $cursor: ID, $orderBy: StixCyberObservablesOrdering, $orderMode: OrderingMode, $filters: FilterGroup) { 
        stixCyberObservables(types: $types, search: $search, first: $count, after: $cursor, orderBy: $orderBy, orderMode: $orderMode, filters: $filters) { 
            edges { 
                node { 
                    id 
                    standard_id 
                    entity_type 
                    observable_value 
                    created_at 
                    updated_at 
                    parent_types 
                    createdBy { 
                        id 
                        name 
                        entity_type 
                    } 
                    objectMarking { 
                        id 
                        definition 
                        x_opencti_color 
                    } 
                    objectLabel { 
                        id 
                        value 
                        color 
                    } 
                    creators { 
                        id 
                        name 
                    } 
                    ...StixCyberObservable_stixCyberObservable 
                    ...StixCyberObservableDetails_stixCyberObservable 
                    ...StixCyberObservableIndicators_stixCyberObservable 
                    ...StixCoreObjectContent_stixCoreObject 
                    __typename 
                } 
                cursor 
            } 
            pageInfo { 
                endCursor 
                hasNextPage 
                globalCount 
            } 
        } 
    }
    fragment StixCyberObservable_stixCyberObservable on StixCyberObservable { 
        id 
        entity_type 
        standard_id 
        x_opencti_stix_ids 
        spec_version 
        created_at 
        updated_at 
    } 
    fragment StixCyberObservableDetails_stixCyberObservable on StixCyberObservable { 
        id 
        entity_type 
        x_opencti_score 
        x_opencti_description 
        observable_value 
        ... on IPv4Addr { 
            value 
        } 
        ... on IPv6Addr { 
            value 
        } 
        ... on DomainName { 
            value 
        } 
        ... on Url { 
            value 
        } 
        ... on EmailAddr { 
            value 
            display_name 
        } 
        ... on MacAddr { 
            value 
        } 
        ... on AutonomousSystem { 
            number 
            rir 
        } 
        ... on Process { 
            pid 
            command_line 
        } 
        ... on UserAccount { 
            account_login 
            display_name 
        } 
    } 
    fragment StixCyberObservableIndicators_stixCyberObservable on StixCyberObservable { 
        id 
        indicators(first: 50) { 
            edges { 
                node { 
                    id 
                    name 
                    pattern_type 
                    created_at 
                    updated_at 
                } 
            } 
        } 
    } 
    fragment StixCoreObjectContent_stixCoreObject on StixCoreObject { 
        id 
        entity_type 
        objectMarking { 
            id 
            definition 
            x_opencti_color 
        } 
        objectLabel { 
            id 
            value 
            color 
        } 
        externalReferences { 
            edges { 
                node { 
                    id 
                    source_name 
                    url 
                    description 
                } 
            } 
        } 
        importFiles(first: 10) { 
            edges { 
                node { 
                    id 
                    name 
                    uploadStatus 
                } 
            } 
        } 
        exportFiles(first: 10) { 
            edges { 
                node { 
                    id 
                    name 
                    uploadStatus 
                } 
            } 
        } 
    }
    """
    
    # GraphQL variables
    variables = {
        "count": 10,  # Fetch in batches of 1000
        "orderMode": "desc",
        "orderBy": "created_at",
        "filters": {
            "mode": "and",
            "filters": [
                {
                    "key": "entity_type",
                    "values": ["Stix-Cyber-Observable"],
                    "operator": "eq",
                    "mode": "or"
                }
            ],
            "filterGroups": []
        }
    }
    
    # Create the GraphQL request body
    graphql_body = {
        "query": query,
        "variables": variables
    }
    
    # Configure headers
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {OPENCTI_TOKEN}",
    }
    
    # Create cursor-based scraper for OpenCTI
    scraper = CursorPaginatedScraper(
        base_url=OPENCTI_URL,
        page_size=10,  # This will be overridden by the count in variables
        method="POST",   # GraphQL uses POST
        body=graphql_body,
        headers=headers,
        rate_limit=2.0,  # Be more respectful to the API
        max_retries=5,   # More retries for unstable API
        timeout=60,      # Longer timeout for large queries
        resume=False,  # Enable resume functionality
        request_type="GraphQL"
    )
    
    # Configure pagination for OpenCTI's cursor-based system
    scraper.set_pagination_config(
        cursor_param="cursor",  # The cursor parameter name in GraphQL variables
        page_size=10,
    )
    
    # Configure data extraction for OpenCTI response structure
    scraper.set_data_config(
        data_key="data.stixCyberObservables.edges",  # Extract the edges array
        has_next_key="data.stixCyberObservables.pageInfo.hasNextPage",  # Check hasNextPage
        next_cursor_key="data.stixCyberObservables.pageInfo.endCursor"  # Get endCursor for next page
    )
    
    # Set up state management for resuming
    scraper.set_instance_id("opencti_observables")
    scraper.set_state_file("opencti_observables_state.json")
    
    print("=== OpenCTI StixCyberObservables Scraper ===")
    print(f"URL: {OPENCTI_URL}")
    print(f"Batch size: {variables['count']}")
    print(f"Resume enabled: {scraper.resume}")
    print(f"State file: {scraper.state_file}")
    
    try:
        # Method 1: Scrape all pages at once
        print("\n=== Scraping All Pages ===")
        all_observables = scraper.scrape_all_pages(max_pages=1)  # Limit to 5 pages for demo
        print(f"Total observables scraped: {len(all_observables)}")
        
        if all_observables:
            print(f"First observable: {all_observables[0]}")
            print(f"Last observable: {all_observables[-1]}")
        
    except KeyboardInterrupt:
        print("\nScraping interrupted! State saved for resume.")
    
    # Method 2: Process pages one by one (memory efficient)
    print("\n=== Processing Pages One by One ===")
    total_processed = 0
    
    try:
        for page_info in scraper.yield_pages(max_pages=3):  # Limit to 3 pages for demo
            page_data = page_info["data"]
            cursor = page_info.get("cursor", "None")
            
            print(f"Page with cursor {cursor}: {len(page_data)} observables")
            
            # Process each observable in this page
            for observable in page_data:
                node = observable.get("node", {})
                obs_value = node.get("observable_value", "N/A")
                entity_type = node.get("entity_type", "N/A")
                created_at = node.get("created_at", "N/A")
                
                print(f"  - {entity_type}: {obs_value} (created: {created_at})")
                total_processed += 1
                
                # Limit output for demo
                if total_processed >= 10:
                    print("  ... (limiting output for demo)")
                    break
            
            if total_processed >= 10:
                break
                
    except KeyboardInterrupt:
        print("\nPage processing interrupted! State saved for resume.")
    
    print(f"\nTotal observables processed: {total_processed}")
    
    # Method 3: Resume from saved state
    print("\n=== Testing Resume Functionality ===")
    print("Resuming from saved state...")
    
    for page_info in scraper.yield_pages(max_pages=1):
        page_data = page_info["data"]
        cursor = page_info.get("cursor", "None")
        print(f"Resumed page with cursor {cursor}: {len(page_data)} observables")
        break  # Just show one resumed page
    
    # Show scraper instance info
    print(f"\n=== Scraper Instance Info ===")
    info = scraper.get_instance_info()
    for key, value in info.items():
        print(f"{key}: {value}")
    
    # List active instances
    print(f"\n=== Active Instances ===")
    active_instances = CursorPaginatedScraper.list_active_instances()
    for instance in active_instances:
        print(f"Instance {instance['instance_id']}: {instance['total_pages_processed']} pages, {instance['total_items']} items")
    
    print("\n=== Scraping Complete ===")
    print("Note: This example uses demo limits. Remove max_pages limits for full scraping.")


if __name__ == "__main__":
    main()
