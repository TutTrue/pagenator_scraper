#!/usr/bin/env python3
"""
OpenCTI Configuration and Helper Classes
Provides easy-to-use configuration for OpenCTI GraphQL scraping
"""

import os
from typing import Dict, Any, Optional, List
from pagenators import CursorPaginatedScraper


class OpenCTIConfig:
    """Configuration class for OpenCTI API access."""
    
    def __init__(self, url: Optional[str] = None, token: Optional[str] = None):
        self.url = url or os.getenv("OPENCTI_NETMANAGEIT_URL", "https://opencti.netmanageit.com/graphql")
        self.token = token or os.getenv("OPENCTI_NETMANAGEIT_TOKEN")
        
        if not self.token:
            raise ValueError("OpenCTI token is required. Set OPENCTI_NETMANAGEIT_TOKEN environment variable or pass token parameter.")
    
    @property
    def headers(self) -> Dict[str, str]:
        """Get headers for OpenCTI API requests."""
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
        }


class OpenCTIObservablesScraper:
    """Specialized scraper for OpenCTI StixCyberObservables."""
    
    def __init__(self, config: OpenCTIConfig, batch_size: int = 1000, rate_limit: float = 1.0):
        self.config = config
        self.batch_size = batch_size
        self.rate_limit = rate_limit
        
        # Create the base GraphQL query
        self.query = self._get_observables_query()
        
        # Create the scraper
        self.scraper = CursorPaginatedScraper(
            base_url=config.url,
            method="POST",
            body=self._create_graphql_body(),
            headers=config.headers,
            rate_limit=rate_limit,
            max_retries=5,  # More retries for unstable API
            timeout=60,     # Longer timeout for large queries
            resume=True
        )
        
        # Configure for OpenCTI's cursor pagination
        self.scraper.set_pagination_config(
            cursor_param="cursor",
            page_size=batch_size
        )
        
        self.scraper.set_data_config(
            data_key="data.stixCyberObservables.edges",
            has_next_key="data.stixCyberObservables.pageInfo.hasNextPage",
            next_cursor_key="data.stixCyberObservables.pageInfo.endCursor"
        )
    
    def _get_observables_query(self) -> str:
        """Get the GraphQL query for StixCyberObservables."""
        return """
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
    
    def _create_graphql_body(self, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Create the GraphQL request body."""
        variables = {
            "count": self.batch_size,
            "orderMode": "desc",
            "orderBy": "created_at",
            "filters": filters or {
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
        
        return {
            "query": self.query,
            "variables": variables
        }
    
    def update_filters(self, filters: Dict[str, Any]):
        """Update the filters for the GraphQL query."""
        self.scraper.body = self._create_graphql_body(filters)
    
    def scrape_all(self, max_pages: Optional[int] = None) -> List[Dict[str, Any]]:
        """Scrape all observables."""
        return self.scraper.scrape_all_pages(max_pages)
    
    def scrape_pages(self, max_pages: Optional[int] = None):
        """Scrape pages one by one as a generator."""
        return self.scraper.yield_pages(max_pages)
    
    def scrape_page(self, cursor: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Scrape a specific page using cursor."""
        return self.scraper.scrape_page(cursor)
    
    def set_state_file(self, state_file: str):
        """Set the state file for resuming."""
        self.scraper.set_state_file(state_file)
    
    def set_instance_id(self, instance_id: str):
        """Set the instance ID for state management."""
        self.scraper.set_instance_id(instance_id)


def create_observables_scraper(
    url: Optional[str] = None,
    token: Optional[str] = None,
    batch_size: int = 1000,
    rate_limit: float = 1.0
) -> OpenCTIObservablesScraper:
    """Create an OpenCTI observables scraper with the given configuration."""
    config = OpenCTIConfig(url, token)
    return OpenCTIObservablesScraper(config, batch_size, rate_limit)


# Example usage
if __name__ == "__main__":
    try:
        # Create scraper
        scraper = create_observables_scraper(batch_size=100, rate_limit=0.5)
        
        # Set up state management
        scraper.set_instance_id("opencti_demo")
        scraper.set_state_file("opencti_demo_state.json")
        
        print("=== OpenCTI Observables Scraper Demo ===")
        print(f"Batch size: {scraper.batch_size}")
        print(f"Rate limit: {scraper.rate_limit}s")
        
        # Scrape a few pages
        total_observables = 0
        for page_info in scraper.scrape_pages(max_pages=3):
            if not page_info:
                print("No data received from API")
                break
                
            observables = page_info.get("data", [])
            cursor = page_info.get("cursor", "None")
            
            print(f"Page (cursor: {str(cursor)[:20]}...): {len(observables)} observables")
            
            # Show first few observables
            for obs in observables[:3]:
                node = obs.get("node", {})
                entity_type = node.get("entity_type", "Unknown")
                obs_value = node.get("observable_value", "N/A")
                created_at = node.get("created_at", "N/A")
                
                print(f"  - {entity_type}: {str(obs_value)[:50]}... (created: {created_at})")
            
            if len(observables) > 3:
                print(f"  ... and {len(observables) - 3} more")
            
            total_observables += len(observables)
        
        print(f"\nTotal observables scraped: {total_observables}")
        
    except Exception as e:
        print(f"Error: {e}")
        print("Make sure to set OPENCTI_NETMANAGEIT_TOKEN environment variable")
