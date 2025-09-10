# Generic Paginated Scraper

A flexible Python library for scraping paginated APIs with support for multiple pagination strategies, state persistence, and resumable operations.

## Features

- **Multiple Pagination Strategies**: Page-based, cursor-based, and custom pagination
- **State Persistence**: Resume interrupted scraping sessions
- **Rate Limiting**: Built-in rate limiting to respect API limits
- **Error Handling**: Robust retry logic with exponential backoff
- **GraphQL Support**: Full support for GraphQL APIs with POST requests
- **Nested Data Extraction**: Support for complex response structures
- **Memory Efficient**: Generator-based processing for large datasets
- **Multi-instance Support**: Run multiple scrapers simultaneously
- **Flexible Configuration**: Easy configuration for different API structures

## Installation

```bash
pip install -r requirements.txt
```

## Quick Start

### Page-based Pagination

```python
from pagenators import PagePaginatedScraper

# Create a scraper for page-based APIs
scraper = PagePaginatedScraper(
    base_url="https://api.example.com/data",
    page_size=100,
    rate_limit=1.0  # 1 second between requests
)

# Configure pagination parameters
scraper.set_pagination_config(page_param="page", page_size=100)

# Configure data extraction
scraper.set_data_config(
    data_key="items",  # Key containing the data array
    has_next_key="has_more"  # Key indicating if more pages exist
)

# Scrape all pages
all_data = scraper.scrape_all_pages()
print(f"Retrieved {len(all_data)} items")
```

### Cursor-based Pagination

```python
from pagenators import CursorPaginatedScraper

# Create a scraper for cursor-based APIs
scraper = CursorPaginatedScraper(
    base_url="https://api.example.com/data",
    page_size=50,
    rate_limit=0.5
)

# Configure cursor pagination
scraper.set_pagination_config(cursor_param="cursor", page_size=50)

# Configure data extraction
scraper.set_data_config(
    data_key="data",
    has_next_key="has_next",
    next_cursor_key="next_cursor"
)

# Scrape all pages
all_data = scraper.scrape_all_pages()
```

### GraphQL Support

```python
from pagenators import PagePaginatedScraper

# Create GraphQL scraper
scraper = PagePaginatedScraper(
    base_url="https://api.example.com/graphql",
    method="POST",
    rate_limit=1.0
)

# Configure GraphQL query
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
    "variables": {
        "page": 1,
        "pageSize": 10
    }
}

scraper.set_request_config(body=graphql_query, method="POST")
scraper.set_data_config(
    data_key="data.items",
    has_next_key="data.pagination.hasNext"
)

# Scrape all pages
all_data = scraper.scrape_all_pages()
```

## Advanced Usage

### State Persistence and Resuming

```python
# Create scraper with state persistence
scraper = PagePaginatedScraper(
    base_url="https://api.example.com/data",
    page_size=100,
    resume=True  # Enable resume functionality
)

# Set state file for persistence
scraper.set_state_file("my_scraper_state.json")

# Scrape with automatic state saving
for page_info in scraper.yield_pages(max_pages=10):
    print(f"Processing page {page_info['page_number']}")
    # If interrupted, state is automatically saved

# Resume from where you left off
for page_info in scraper.yield_pages():
    print(f"Resumed from page {page_info['page_number']}")
```

### Memory-Efficient Processing

```python
# Process pages one at a time without loading all into memory
total_items = 0
for page_info in scraper.yield_pages():
    page_data = page_info["data"]
    total_items += len(page_data)
    
    # Process each page individually
    process_page_data(page_data)
    
    print(f"Processed {len(page_data)} items (total: {total_items})")
```

### Nested Data Extraction

```python
# Handle complex response structures
scraper.set_data_config(
    data_key="response.data.items",  # Nested path to data
    total_key="response.pagination.total",
    has_next_key="response.pagination.has_next"
)

# Example response structure:
# {
#   "response": {
#     "data": {
#       "items": [...],
#       "pagination": {
#         "total": 1000,
#         "has_next": true
#       }
#     }
#   }
# }
```

### Multi-instance Management

```python
# Create multiple scrapers with unique IDs
scraper1 = PagePaginatedScraper("https://api1.example.com/data")
scraper1.set_instance_id("api1_scraper")
scraper1.set_state_file("api1_state.json")

scraper2 = PagePaginatedScraper("https://api2.example.com/data")
scraper2.set_instance_id("api2_scraper")
scraper2.set_state_file("api2_state.json")

# List all active instances
active_instances = PagePaginatedScraper.list_active_instances()
for instance in active_instances:
    print(f"Instance {instance['instance_id']}: {instance['total_items']} items")

# Clean up old state files
PagePaginatedScraper.cleanup_old_states(max_age_hours=24)
```

### Custom Pagination Logic

```python
from pagenators import CustomPaginatedScraper

def custom_pagination_logic(scraper, max_pages):
    """Custom pagination that stops after specific conditions."""
    all_data = []
    page = 1
    
    while page <= max_pages:
        params = scraper.params.copy()
        params["page"] = page
        
        response = scraper._make_request(scraper.base_url, params)
        if not response:
            break
            
        page_data = scraper._extract_data(response)
        all_data.extend(page_data)
        
        # Custom stopping condition
        if len(page_data) < scraper.page_size:
            break
            
        page += 1
        scraper._wait_for_rate_limit()
    
    return all_data

# Use custom pagination
custom_scraper = CustomPaginatedScraper(
    base_url="https://api.example.com/data",
    custom_func=custom_pagination_logic
)

data = custom_scraper.scrape_all_pages(max_pages=5)
```

## Configuration Options

### Base Configuration

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `base_url` | str | Required | The base URL of the API endpoint |
| `headers` | dict | `{}` | HTTP headers to include with requests |
| `params` | dict | `{}` | Default query parameters |
| `body` | dict | `None` | Request body for POST requests |
| `method` | str | `"GET"` | HTTP method (GET or POST) |
| `request_type` | str | `"REST"` | Request type ("REST" or "GraphQL") |
| `rate_limit` | float | `1.0` | Delay between requests in seconds |
| `max_retries` | int | `3` | Maximum retry attempts for failed requests |
| `timeout` | int | `30` | Request timeout in seconds |
| `resume` | bool | `True` | Enable state persistence and resuming |

### Data Extraction Configuration

| Method | Description |
|--------|-------------|
| `set_data_config()` | Configure data extraction keys |
| `set_pagination_config()` | Configure pagination parameters |
| `set_request_config()` | Configure request body and method |

### State Management

| Method | Description |
|--------|-------------|
| `set_state_file()` | Set state file for persistence |
| `set_instance_id()` | Set unique instance ID |
| `save_state()` | Manually save current state |
| `load_state()` | Load state from file |
| `clear_state()` | Clear saved state |
| `cleanup_my_state()` | Clean up this instance's state |

## API Reference

### BasePaginatedScraper

The base class providing common functionality for all pagination strategies.

#### Methods

- `scrape_all_pages(max_pages=None)`: Scrape all pages and return combined data
- `scrape_page(**kwargs)`: Scrape a specific page
- `yield_pages(max_pages=None)`: Generator that yields pages one by one
- `get_instance_info()`: Get information about the scraper instance

### PagePaginatedScraper

Scraper for page-based pagination (e.g., `?page=1&page=2`).

#### Additional Methods

- `set_pagination_config(page_param, page_size)`: Configure page parameters
- `scrape_page(page_number)`: Scrape a specific page by number

### CursorPaginatedScraper

Scraper for cursor-based pagination (e.g., `?cursor=abc123`).

#### Additional Methods

- `set_pagination_config(cursor_param, page_size)`: Configure cursor parameters
- `scrape_page(cursor)`: Scrape a specific page by cursor

### CustomPaginatedScraper

Scraper for custom pagination logic.

#### Additional Methods

- Constructor takes `custom_func`: Custom pagination function

## Error Handling

The library includes robust error handling:

- **Retry Logic**: Automatic retries with exponential backoff
- **Rate Limiting**: Configurable delays between requests
- **Timeout Handling**: Request timeouts to prevent hanging
- **State Recovery**: Resume from saved state after failures

## Examples

See the `example/` directory for complete working examples:

- `opencti_example.py`: OpenCTI integration example
- `opencti_simple.py`: Simplified OpenCTI example
- `opencti_config.py`: Configuration example

## Requirements

- Python 3.7+
- requests
- urllib3
- certifi
- charset-normalizer
- idna

## License

This project is open source. Please check the license file for details.

## Contributing

Contributions are welcome! Please feel free to submit issues and pull requests.

## Support

For questions and support, please open an issue on GitHub.
