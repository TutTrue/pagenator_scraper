from pagenators import PagePaginatedScraper, CursorPaginatedScraper

if __name__ == "__main__":
    print("=== REST API Example ===")
    scraper = PagePaginatedScraper(
        base_url="http://localhost:5000/api/items",
        page_size=10,
        rate_limit=2,
        resume=True,
    )
    scraper.set_instance_id("main_scraper")  # Set consistent instance ID for resume
    scraper.set_pagination_config(page_param="page", page_size=10)
    scraper.set_data_config(
        data_key="data",  # The data is in the "data" field
        has_next_key="pagination.has_next",  # Check pagination.has_next for more pages
    )
    scraper.set_state_file("resume_enabled.json")

    for page_info in scraper.yield_pages(max_pages=10):
        print(page_info)
        print(f"Page {page_info['page_number']}: {len(page_info['data'])} items")

    print("\n=== GraphQL Example ===")
    # Example GraphQL scraper
    graphql_scraper = PagePaginatedScraper(
        base_url="https://api.example.com/graphql",
        page_size=10,
        rate_limit=1,
        method="POST",
        request_type="GraphQL",
    )

    graphql_query = {
        "query": """
        query GetItems($page: Int!, $pageSize: Int!) {
            items(page: $page, pageSize: $pageSize) {
                id
                title
                description
            }
            pagination {
                currentPage
                totalPages
                hasNext
            }
        }
        """,
        "variables": {"page": 1, "pageSize": 10},
    }

    graphql_scraper.set_request_config(
        body=graphql_query, method="POST", request_type="GraphQL"
    )
    graphql_scraper.set_pagination_config(page_param="page", page_size=10)
    graphql_scraper.set_data_config(
        data_key="data.items",  # Extract items from GraphQL response
        has_next_key="data.pagination.hasNext",  # Check hasNext for pagination
    )

    print("GraphQL scraper configured for POST requests with body")
    print(f"Method: {graphql_scraper.method}")
    print(f"Body contains GraphQL query: {bool(graphql_scraper.body)}")
