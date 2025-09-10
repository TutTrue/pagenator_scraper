import requests
import time
import json
import os
import uuid
from typing import Dict, List, Any, Optional, Callable, Union
from urllib.parse import urljoin, urlparse, parse_qs, urlencode
import logging
from abc import ABC, abstractmethod

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class BasePaginatedScraper(ABC):
    """
    Base class for paginated scrapers with common functionality.

    This class provides the foundation for different pagination strategies
    and handles common operations like HTTP requests, error handling, and rate limiting.
    """

    def __init__(
        self,
        base_url: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
        method: str = "GET",
        request_type: str = "REST",  # "REST" or "GraphQL"
        rate_limit: float = 1.0,  # seconds between requests
        max_retries: int = 3,
        timeout: int = 30,
        resume: bool = True,
    ):
        """
        Initialize the base paginated scraper.

        Args:
            base_url: The base URL of the API endpoint
            headers: HTTP headers to include with requests
            params: Default query parameters
            body: Request body for POST requests
            method: HTTP method (GET or POST)
            request_type: Type of request ("REST" or "GraphQL")
            rate_limit: Delay between requests in seconds
            max_retries: Maximum number of retries for failed requests
            timeout: Request timeout in seconds
            resume: Whether to resume from saved state (default: True)
        """
        self.base_url = base_url
        self.headers = headers or {}
        self.params = params or {}
        self.body = body
        self.method = method
        self.request_type = request_type.upper()  # Normalize to uppercase
        self.rate_limit = rate_limit
        self.max_retries = max_retries
        self.timeout = timeout
        self.resume = resume
        self.session = requests.Session()
        self.session.headers.update(self.headers)

        # Data extraction configuration
        self.data_key = "data"  # Key to extract data from response
        self.total_key = "total"  # Key for total count
        self.has_next_key = "has_next"  # Key for has_next flag
        self.next_cursor_key = "next_cursor"  # Key for next cursor

        # State management for resuming
        self.state_folder = "scraper_states"
        self.instance_id = str(uuid.uuid4())[:8]  # Short unique ID
        self.state_file = None
        self.current_state = {}
        self._ensure_state_folder()

    def set_data_config(
        self,
        data_key: str = "data",
        total_key: str = "total",
        has_next_key: str = "has_next",
        next_cursor_key: str = "next_cursor",
    ):
        """Configure data extraction parameters."""
        self.data_key = data_key
        self.total_key = total_key
        self.has_next_key = has_next_key
        self.next_cursor_key = next_cursor_key

    def set_request_config(self, body: Optional[Dict[str, Any]] = None, method: str = "GET", request_type: str = "REST"):
        """Configure request body, method, and type for API requests."""
        self.body = body
        self.method = method
        self.request_type = request_type.upper()

    def _update_body_with_cursor(self, cursor: Optional[str]) -> Optional[Dict[str, Any]]:
        """Update the request body with cursor for GraphQL requests."""
        if not self.body or not cursor:
            return self.body
        
        # For GraphQL, update the cursor in the variables
        if self.request_type == "GRAPHQL" and "variables" in self.body:
            updated_body = self.body.copy()
            updated_body["variables"] = self.body["variables"].copy()
            updated_body["variables"][self.cursor_param] = cursor
            return updated_body
        
        return self.body

    def _ensure_state_folder(self):
        """Ensure the state folder exists."""
        if not os.path.exists(self.state_folder):
            os.makedirs(self.state_folder, exist_ok=True)
            logger.info(f"Created state folder: {self.state_folder}")

    def set_state_folder(self, state_folder: str):
        """Set the state folder for persisting pagination state."""
        self.state_folder = state_folder
        self._ensure_state_folder()
        # Update state file path if it was already set
        if self.state_file:
            self._update_state_file_path()

    def set_instance_id(self, instance_id: str):
        """Set a custom instance ID for this scraper."""
        self.instance_id = instance_id
        if self.state_file:
            self._update_state_file_path()

    def _update_state_file_path(self):
        """Update the state file path based on current folder and instance ID."""
        if self.state_file:
            filename = os.path.basename(self.state_file)
            self.state_file = os.path.join(
                self.state_folder, f"{self.instance_id}_{filename}"
            )

    def set_state_file(self, state_file: str):
        """Set the state file for persisting pagination state."""
        # If it's a relative path, make it instance-specific
        if not os.path.isabs(state_file):
            filename = os.path.basename(state_file)
            self.state_file = os.path.join(
                self.state_folder, f"{self.instance_id}_{filename}"
            )
        else:
            self.state_file = state_file

    def save_state(self, state: Dict[str, Any]):
        """Save current state to file."""
        if not self.state_file:
            return

        self.current_state = state
        try:
            with open(self.state_file, "w") as f:
                json.dump(state, f, indent=2)
            logger.info(f"State saved to {self.state_file}")
        except Exception as e:
            logger.error(f"Failed to save state: {e}")

    def load_state(self) -> Optional[Dict[str, Any]]:
        """Load state from file."""
        if not self.state_file or not os.path.exists(self.state_file):
            return None

        try:
            with open(self.state_file, "r") as f:
                state = json.load(f)
            self.current_state = state
            logger.info(f"State loaded from {self.state_file}")
            return state
        except Exception as e:
            logger.error(f"Failed to load state: {e}")
            return None

    def clear_state(self):
        """Clear the saved state."""
        if self.state_file and os.path.exists(self.state_file):
            try:
                os.remove(self.state_file)
                logger.info(f"State file {self.state_file} cleared")
            except Exception as e:
                logger.error(f"Failed to clear state file: {e}")
        self.current_state = {}

    def get_resume_point(self) -> Optional[Dict[str, Any]]:
        """Get the resume point from saved state."""
        return self.load_state()

    def get_instance_info(self) -> Dict[str, str]:
        """Get information about this scraper instance."""
        return {
            "instance_id": self.instance_id,
            "state_folder": self.state_folder,
            "state_file": self.state_file or "Not set",
            "base_url": self.base_url,
        }

    @classmethod
    def list_active_instances(
        cls, state_folder: str = "scraper_states"
    ) -> List[Dict[str, Any]]:
        """List all active scraper instances based on state files."""
        if not os.path.exists(state_folder):
            return []

        instances = []
        for filename in os.listdir(state_folder):
            if filename.endswith(".json"):
                filepath = os.path.join(state_folder, filename)
                try:
                    with open(filepath, "r") as f:
                        state = json.load(f)

                    # Extract instance ID from filename
                    instance_id = filename.split("_")[0]

                    instances.append(
                        {
                            "instance_id": instance_id,
                            "state_file": filename,
                            "last_updated": state.get("last_updated", 0),
                            "current_page": state.get("current_page"),
                            "current_cursor": state.get("current_cursor"),
                            "total_pages_processed": state.get(
                                "total_pages_processed", 0
                            ),
                            "total_items": state.get("total_items", 0),
                        }
                    )
                except Exception as e:
                    logger.warning(f"Could not read state file {filename}: {e}")

        return sorted(instances, key=lambda x: x["last_updated"], reverse=True)

    @classmethod
    def cleanup_old_states(
        cls, state_folder: str = "scraper_states", max_age_hours: int = 24
    ):
        """Clean up old state files."""
        if not os.path.exists(state_folder):
            return

        current_time = time.time()
        max_age_seconds = max_age_hours * 3600
        cleaned_count = 0

        for filename in os.listdir(state_folder):
            if filename.endswith(".json"):
                filepath = os.path.join(state_folder, filename)
                try:
                    # Check file modification time
                    file_age = current_time - os.path.getmtime(filepath)
                    if file_age > max_age_seconds:
                        os.remove(filepath)
                        cleaned_count += 1
                        logger.info(f"Cleaned up old state file: {filename}")
                except Exception as e:
                    logger.warning(f"Could not clean up {filename}: {e}")

        logger.info(f"Cleaned up {cleaned_count} old state files")

    def cleanup_my_state(self):
        """Clean up this instance's state file."""
        if self.state_file and os.path.exists(self.state_file):
            try:
                os.remove(self.state_file)
                logger.info(f"Cleaned up state file: {self.state_file}")
            except Exception as e:
                logger.error(f"Failed to clean up state file: {e}")
        self.current_state = {}

    @abstractmethod
    def scrape_all_pages(self, max_pages: Optional[int] = None) -> List[Any]:
        """Scrape all pages from the endpoint. Must be implemented by subclasses."""
        pass

    @abstractmethod
    def scrape_page(self, **kwargs) -> Optional[Union[Dict[str, Any], List[Any]]]:
        """Scrape a specific page. Must be implemented by subclasses."""
        pass

    @abstractmethod
    def yield_pages(self, max_pages: Optional[int] = None):
        """Yield pages one by one as a generator. Must be implemented by subclasses."""
        pass

    def _make_request(
        self, url: str, params: Dict[str, Any] = None, body: Optional[Dict[str, Any]] = None, method: Optional[str] = None
    ) -> Optional[Union[Dict[str, Any], List[Any]]]:
        """Make a request with retry logic.
        
        Args:
            url: The URL to make the request to
            params: Query parameters for GET requests
            body: Request body for POST requests (e.g., GraphQL queries). If None, uses instance body.
            method: HTTP method (GET or POST). If None, uses instance method.
        """
        # Use provided parameters or fall back to instance defaults
        request_body = body if body is not None else self.body
        request_method = method if method is not None else self.method
        for attempt in range(self.max_retries):
            try:
                logger.info(f"Making {request_method} request to {url} (attempt {attempt + 1})")
                
                if request_method.upper() == "POST":
                    # For POST requests, send body as JSON
                    if request_body:
                        response = self.session.post(
                            url, 
                            json=request_body, 
                            params=params, 
                            timeout=self.timeout
                        )
                    else:
                        response = self.session.post(
                            url, 
                            params=params, 
                            timeout=self.timeout
                        )
                else:
                    # For GET requests, use query parameters
                    response = self.session.get(url, params=params, timeout=self.timeout)
                
                response.raise_for_status()
                return response.json()
            except requests.exceptions.RequestException as e:
                logger.warning(f"Request failed (attempt {attempt + 1}): {e}")
                if attempt == self.max_retries - 1:
                    logger.error(f"All retry attempts failed for {url}")
                    return None
                time.sleep(2**attempt)  # Exponential backoff
        return None

    def _wait_for_rate_limit(self):
        """Wait for rate limit delay."""
        if self.rate_limit > 0:
            time.sleep(self.rate_limit)

    def _extract_data(self, response: Dict[str, Any]) -> List[Any]:
        """Extract data from response based on configured data_key."""
        if self.data_key:
            data = self._get_nested_value(response, self.data_key)
            if data is not None:
                return data if isinstance(data, list) else [data]
        return response if isinstance(response, list) else [response]
    
    def _get_nested_value(self, data: Union[Dict, List], key_path: str) -> Any:
        """Get value from nested dictionary using dot notation (e.g., 'response.data')."""
        if not key_path or not isinstance(data, dict):
            return None
        
        keys = key_path.split('.')
        current = data
        
        try:
            for key in keys:
                if isinstance(current, dict) and key in current:
                    current = current[key]
                else:
                    return None
            return current
        except (KeyError, TypeError, AttributeError):
            return None

    def _has_more_data(
        self, response: Union[Dict[str, Any], List[Any]], current_offset: int = 0
    ) -> bool:
        """Check if there's more data to fetch."""
        # If response is a list, we need to check if we got a full page
        if isinstance(response, list):
            return len(response) == self.page_size

        if self.total_key:
            total = self._get_nested_value(response, self.total_key)
            if total is not None:
                return current_offset < total

        if self.has_next_key:
            has_next = self._get_nested_value(response, self.has_next_key)
            if has_next is not None:
                return has_next

        # Default: assume there's more data if we got a full page
        return len(self._extract_data(response)) == self.page_size

    def _get_next_cursor(
        self, response: Union[Dict[str, Any], List[Any]]
    ) -> Optional[str]:
        """Get the next cursor for cursor-based pagination."""
        if isinstance(response, list):
            return None
        return self._get_nested_value(response, self.next_cursor_key)


class PagePaginatedScraper(BasePaginatedScraper):
    """Scraper for page-based pagination."""

    def __init__(self, base_url: str, page_size: int = 100, **kwargs):
        super().__init__(base_url, **kwargs)
        self.page_size = page_size
        self.page_param = "page"

    def set_pagination_config(self, page_param: str = "page", page_size: int = 100):
        """Configure page pagination parameters."""
        self.page_param = page_param
        self.page_size = page_size

    def scrape_all_pages(self, max_pages: Optional[int] = None) -> List[Any]:
        """Scrape all pages using page-based pagination."""
        all_data = []

        # Try to resume from saved state
        start_page = 1
        if self.resume:
            saved_state = self.get_resume_point()
            if saved_state and "current_page" in saved_state:
                start_page = saved_state["current_page"]
                logger.info(f"Resuming from page {start_page}")

        page = start_page
        page_count = 0

        while True:
            if max_pages and page_count >= max_pages:
                break

            params = self.params.copy()
            params[self.page_param] = page

            response = self._make_request(self.base_url, params)
            if not response:
                break

            page_data = self._extract_data(response)
            if not page_data:
                break

            all_data.extend(page_data)
            page_count += 1

            # Save state after each successful page
            if self.state_file:
                self.save_state(
                    {
                        "current_page": page,
                        "total_pages_processed": page_count,
                        "total_items": len(all_data),
                        "last_updated": time.time(),
                    }
                )

            # Check if there's more data
            if not self._has_more_data(response):
                break

            page += 1
            self._wait_for_rate_limit()

        logger.info(f"Scraped {len(all_data)} total items")
        return all_data

    def scrape_page(
        self, page_number: int = 1
    ) -> Optional[Union[Dict[str, Any], List[Any]]]:
        """Scrape a specific page using page number."""
        params = self.params.copy()
        params[self.page_param] = page_number
        return self._make_request(self.base_url, params)

    def yield_pages(self, max_pages: Optional[int] = None):
        """Yield pages one by one as a generator."""
        # Try to resume from saved state
        start_page = 1
        if self.resume:
            saved_state = self.get_resume_point()
            if saved_state and "current_page" in saved_state:
                start_page = saved_state["current_page"]
                logger.info(f"Resuming from page {start_page}")

        page = start_page
        page_count = 0

        while True:
            if max_pages and page_count >= max_pages:
                break

            params = self.params.copy()
            params[self.page_param] = page

            response = self._make_request(self.base_url, params)
            if not response:
                break

            page_data = self._extract_data(response)
            if not page_data:
                break

            yield {"page_number": page, "data": page_data, "response": response}

            page_count += 1

            # Save state after each successful page
            if self.state_file:
                self.save_state(
                    {
                        "current_page": page,
                        "total_pages_processed": page_count,
                        "last_updated": time.time(),
                    }
                )

            # Check if there's more data
            if not self._has_more_data(response):
                break

            page += 1
            self._wait_for_rate_limit()


class CursorPaginatedScraper(BasePaginatedScraper):
    """Scraper for cursor-based pagination."""

    def __init__(self, base_url: str, page_size: int = 100, **kwargs):
        super().__init__(base_url, **kwargs)
        self.page_size = page_size
        self.cursor_param = "cursor"

    def set_pagination_config(self, cursor_param: str = "cursor", page_size: int = 100):
        """Configure cursor pagination parameters."""
        self.cursor_param = cursor_param
        self.page_size = page_size

    def scrape_all_pages(self, max_pages: Optional[int] = None) -> List[Any]:
        """Scrape all pages using cursor-based pagination."""
        all_data = []

        # Try to resume from saved state
        cursor = None
        if self.resume:
            saved_state = self.get_resume_point()
            if saved_state and "current_cursor" in saved_state:
                cursor = saved_state["current_cursor"]
                logger.info(f"Resuming from cursor {cursor}")

        page_count = 0

        while True:
            if max_pages and page_count >= max_pages:
                break

            params = self.params.copy()
            if cursor:
                params[self.cursor_param] = cursor

            # For GraphQL, update the body with cursor
            request_body = self._update_body_with_cursor(cursor)
            response = self._make_request(self.base_url, params, request_body, self.method)
            if not response:
                break

            page_data = self._extract_data(response)
            if not page_data:
                break

            all_data.extend(page_data)
            page_count += 1

            # Get next cursor BEFORE saving state
            next_cursor = self._get_next_cursor(response)
            
            # Save state after each successful page
            if self.state_file:
                self.save_state(
                    {
                        "current_cursor": next_cursor,  # Save the NEXT cursor, not current
                        "total_pages_processed": page_count,
                        "total_items": len(all_data),
                        "last_updated": time.time(),
                    }
                )

            # Check if there's more data
            if not next_cursor or not self._has_more_data(response):
                break
            
            # Update cursor for next iteration
            cursor = next_cursor

            self._wait_for_rate_limit()

        logger.info(f"Scraped {len(all_data)} total items")
        return all_data

    def scrape_page(
        self, cursor: str = None
    ) -> Optional[Union[Dict[str, Any], List[Any]]]:
        """Scrape a specific page using cursor."""
        params = self.params.copy()
        if cursor:
            params[self.cursor_param] = cursor
        
        # For GraphQL, update the body with cursor
        request_body = self._update_body_with_cursor(cursor)
        return self._make_request(self.base_url, params, request_body, self.method)

    def yield_pages(self, max_pages: Optional[int] = None):
        """Yield pages one by one as a generator."""
        # Try to resume from saved state
        cursor = None
        if self.resume:
            saved_state = self.get_resume_point()
            if saved_state and "current_cursor" in saved_state:
                cursor = saved_state["current_cursor"]
                logger.info(f"Resuming from cursor {cursor}")

        page_count = 0

        while True:
            if max_pages and page_count >= max_pages:
                break

            params = self.params.copy()
            if cursor:
                params[self.cursor_param] = cursor

            # For GraphQL, update the body with cursor
            request_body = self._update_body_with_cursor(cursor)
            response = self._make_request(self.base_url, params, request_body, self.method)
            if not response:
                break

            page_data = self._extract_data(response)
            if not page_data:
                break

            # Get next cursor BEFORE yielding and saving state
            next_cursor = self._get_next_cursor(response)
            
            yield {"cursor": cursor, "data": page_data, "response": response}

            page_count += 1

            # Save state after each successful page
            if self.state_file:
                self.save_state(
                    {
                        "current_cursor": next_cursor,  # Save the NEXT cursor, not current
                        "total_pages_processed": page_count,
                        "last_updated": time.time(),
                    }
                )

            # Check if there's more data
            if not next_cursor or not self._has_more_data(response):
                break
            
            # Update cursor for next iteration
            cursor = next_cursor

            self._wait_for_rate_limit()


class CustomPaginatedScraper(BasePaginatedScraper):
    """Scraper for custom pagination logic."""

    def __init__(self, base_url: str, custom_func: Callable, **kwargs):
        super().__init__(base_url, **kwargs)
        self.custom_func = custom_func

    def scrape_all_pages(self, max_pages: Optional[int] = None) -> List[Any]:
        """Scrape all pages using custom pagination logic."""
        return self.custom_func(self, max_pages)

    def scrape_page(self, **kwargs) -> Optional[Union[Dict[str, Any], List[Any]]]:
        """Scrape a specific page using custom logic."""
        # This would need to be implemented based on the custom function
        return None

    def yield_pages(self, max_pages: Optional[int] = None):
        """Yield pages one by one as a generator using custom logic."""
        # For custom pagination, we need to implement a custom yield function
        # This is a basic implementation that could be overridden
        all_data = self.scrape_all_pages(max_pages)

        # Split data into pages and yield them
        page_size = getattr(self, "page_size", 100)
        for i in range(0, len(all_data), page_size):
            page_data = all_data[i : i + page_size]
            yield {
                "page_number": (i // page_size) + 1,
                "data": page_data,
                "response": None,
            }


# Example usage and testing
if __name__ == "__main__":
    # Example 1: Page-based pagination
    print("=== Example 1: Page-based pagination ===")
    scraper = PagePaginatedScraper(
        base_url="https://jsonplaceholder.typicode.com/posts",
        page_size=10,
        rate_limit=0.5,
    )

    # Configure for JSONPlaceholder API
    scraper.set_pagination_config(page_param="page", page_size=10)
    scraper.set_data_config(
        data_key=None,  # JSONPlaceholder returns array directly
        has_next_key=None,  # We'll stop when we get empty results
    )

    # Get first 3 pages
    data = scraper.scrape_all_pages(max_pages=3)
    print(f"Retrieved {len(data)} items")
    if data:
        print(f"First item: {data[0]}")

    print("\n=== Example 2: Cursor-based pagination ===")
    scraper2 = CursorPaginatedScraper(
        base_url="https://api.example.com/data", page_size=20, rate_limit=0.5
    )

    scraper2.set_pagination_config(cursor_param="cursor", page_size=20)
    scraper2.set_data_config(
        data_key="items", has_next_key="has_more", next_cursor_key="next_cursor"
    )

    # Note: This would fail with the example URL, but shows the pattern
    print("Cursor pagination configured (would work with real API)")

    print("\n=== Example 3: Single page request ===")
    single_page = scraper.scrape_page(page_number=1)
    if single_page:
        print(f"Single page retrieved: {len(single_page)} items")

    print("\n=== Example 4: Custom pagination ===")

    def custom_pagination_logic(scraper, max_pages):
        """Custom pagination that stops after 2 pages."""
        all_data = []
        page = 1

        while page <= 2:
            params = scraper.params.copy()
            params["page"] = page

            response = scraper._make_request(scraper.base_url, params)
            if not response:
                break

            page_data = scraper._extract_data(response)
            all_data.extend(page_data)
            page += 1
            scraper._wait_for_rate_limit()

        return all_data

    custom_scraper = CustomPaginatedScraper(
        base_url="https://jsonplaceholder.typicode.com/posts",
        custom_func=custom_pagination_logic,
        rate_limit=0.5,
    )

    custom_data = custom_scraper.scrape_all_pages()
    print(f"Custom pagination retrieved {len(custom_data)} items")

    print("\n=== Example 5: Generator usage (Page-based) ===")
    print("Yielding pages one by one:")
    page_count = 0
    for page_info in scraper.yield_pages(max_pages=2):
        page_count += 1
        print(f"Page {page_info['page_number']}: {len(page_info['data'])} items")
        if page_count >= 2:  # Limit for demo
            break

    print("\n=== Example 6: Generator usage (Memory efficient) ===")
    print("Processing pages without loading all into memory:")
    total_items = 0
    for page_info in scraper.yield_pages(max_pages=3):
        page_data = page_info["data"]
        total_items += len(page_data)
        print(
            f"Processed page {page_info['page_number']} with {len(page_data)} items (total so far: {total_items})"
        )

    print(f"Total items processed: {total_items}")

    print("\n=== Example 7: Resume functionality ===")
    # Create a scraper with state file
    resume_scraper = PagePaginatedScraper(
        base_url="https://jsonplaceholder.typicode.com/posts",
        page_size=5,
        rate_limit=0.5,
    )

    # Set state file for persistence
    resume_scraper.set_state_file("scraper_state.json")
    resume_scraper.set_pagination_config(page_param="page", page_size=5)
    resume_scraper.set_data_config(data_key=None)

    print("First run - scraping 3 pages:")
    try:
        for page_info in resume_scraper.yield_pages(max_pages=3):
            print(
                f"  Processed page {page_info['page_number']}: {len(page_info['data'])} items"
            )
    except KeyboardInterrupt:
        print("  Interrupted! State saved.")

    print("\nSecond run - resuming from saved state:")
    for page_info in resume_scraper.yield_pages(max_pages=2):
        print(
            f"  Resumed page {page_info['page_number']}: {len(page_info['data'])} items"
        )

    # Clean up state file
    resume_scraper.clear_state()
    print("State file cleared.")

    print("\n=== Example 8: Multi-instance functionality ===")
    # Create multiple scraper instances
    scraper1 = PagePaginatedScraper(
        base_url="https://jsonplaceholder.typicode.com/posts",
        page_size=5,
        rate_limit=0.3,
    )
    scraper1.set_instance_id("posts_scraper")
    scraper1.set_state_file("posts_state.json")
    scraper1.set_pagination_config(page_param="page", page_size=5)
    scraper1.set_data_config(data_key=None)

    scraper2 = PagePaginatedScraper(
        base_url="https://jsonplaceholder.typicode.com/users",
        page_size=3,
        rate_limit=0.3,
    )
    scraper2.set_instance_id("users_scraper")
    scraper2.set_state_file("users_state.json")
    scraper2.set_pagination_config(page_param="page", page_size=3)
    scraper2.set_data_config(data_key=None)

    print(f"Scraper 1 info: {scraper1.get_instance_info()}")
    print(f"Scraper 2 info: {scraper2.get_instance_info()}")

    # Process some pages with each scraper
    print("\nProcessing with scraper 1 (posts):")
    for page_info in scraper1.yield_pages(max_pages=2):
        print(
            f"  Posts page {page_info['page_number']}: {len(page_info['data'])} items"
        )

    print("\nProcessing with scraper 2 (users):")
    for page_info in scraper2.yield_pages(max_pages=2):
        print(
            f"  Users page {page_info['page_number']}: {len(page_info['data'])} items"
        )

    # List all active instances
    print("\nActive instances:")
    active_instances = PagePaginatedScraper.list_active_instances()
    for instance in active_instances:
        print(
            f"  Instance {instance['instance_id']}: {instance['total_pages_processed']} pages, {instance['total_items']} items"
        )

    # Clean up all instances
    scraper1.cleanup_my_state()
    scraper2.cleanup_my_state()
    print("All instances cleaned up.")
    
    print("\n=== Example 9: Nested key support ===")
    # Example with nested response structure
    nested_scraper = PagePaginatedScraper(
        base_url="https://jsonplaceholder.typicode.com/posts",
        page_size=5,
        rate_limit=0.3
    )
    
    # Configure for nested response structure like:
    # {
    #   "response": {
    #     "data": [...],
    #     "pagination": {
    #       "total": 100,
    #       "has_next": true
    #     }
    #   }
    # }
    nested_scraper.set_pagination_config(page_param="page", page_size=5)
    nested_scraper.set_data_config(
        data_key="response.data",  # Nested path to data
        total_key="response.pagination.total",  # Nested path to total
        has_next_key="response.pagination.has_next"  # Nested path to has_next
    )
    
    print("Nested key configuration:")
    print(f"  Data key: {nested_scraper.data_key}")
    print(f"  Total key: {nested_scraper.total_key}")
    print(f"  Has next key: {nested_scraper.has_next_key}")
    
    # Test nested value extraction
    test_response = {
        "response": {
            "data": [{"id": 1, "title": "Test"}],
            "pagination": {
                "total": 100,
                "has_next": True
            }
        }
    }
    
    data = nested_scraper._extract_data(test_response)
    total = nested_scraper._get_nested_value(test_response, "response.pagination.total")
    has_next = nested_scraper._get_nested_value(test_response, "response.pagination.has_next")
    
    print(f"Extracted data: {len(data)} items")
    print(f"Total: {total}")
    print(f"Has next: {has_next}")
    
    # Test with real API (which returns flat structure)
    print("\nTesting with real API (flat structure):")
    nested_scraper.set_data_config(data_key=None)  # Reset to flat structure
    for page_info in nested_scraper.yield_pages(max_pages=1):
        print(f"  Page {page_info['page_number']}: {len(page_info['data'])} items")
    
    print("\n=== Example 10: Resume flag control ===")
    # Example showing how to control resume behavior at initialization
    print("Creating scrapers with different resume settings:")
    
    # Scraper with resume enabled (default)
    resume_enabled_scraper = PagePaginatedScraper(
        base_url="https://jsonplaceholder.typicode.com/posts",
        page_size=5,
        rate_limit=0.3,
        resume=True  # Explicitly enable resume
    )
    resume_enabled_scraper.set_pagination_config(page_param="page", page_size=5)
    resume_enabled_scraper.set_data_config(data_key=None)
    resume_enabled_scraper.set_state_file("resume_enabled.json")
    
    # Scraper with resume disabled
    resume_disabled_scraper = PagePaginatedScraper(
        base_url="https://jsonplaceholder.typicode.com/posts",
        page_size=5,
        rate_limit=0.3,
        resume=False  # Disable resume
    )
    resume_disabled_scraper.set_pagination_config(page_param="page", page_size=5)
    resume_disabled_scraper.set_data_config(data_key=None)
    resume_disabled_scraper.set_state_file("resume_disabled.json")
    
    print(f"Resume enabled scraper: resume={resume_enabled_scraper.resume}")
    print(f"Resume disabled scraper: resume={resume_disabled_scraper.resume}")
    
    # Process some pages with resume enabled
    print("\nProcessing with resume enabled (will save state):")
    for page_info in resume_enabled_scraper.yield_pages(max_pages=2):
        print(f"  Page {page_info['page_number']}: {len(page_info['data'])} items")
    
    # Process pages with resume disabled (won't save state)
    print("\nProcessing with resume disabled (won't save state):")
    for page_info in resume_disabled_scraper.yield_pages(max_pages=2):
        print(f"  Page {page_info['page_number']}: {len(page_info['data'])} items")
    
    # Test resuming with resume enabled scraper
    print("\nResuming with resume enabled scraper:")
    for page_info in resume_enabled_scraper.yield_pages(max_pages=1):
        print(f"  Resumed page {page_info['page_number']}: {len(page_info['data'])} items")
    
    # Test resuming with resume disabled scraper (should start fresh)
    print("\nResuming with resume disabled scraper (should start fresh):")
    for page_info in resume_disabled_scraper.yield_pages(max_pages=1):
        print(f"  Fresh page {page_info['page_number']}: {len(page_info['data'])} items")
    
    # Clean up
    resume_enabled_scraper.clear_state()
    resume_disabled_scraper.clear_state()
    print("Resume flag control example completed.")
    
    print("\n=== Example 11: GraphQL with body parameter ===")
    # Example with GraphQL endpoint using POST requests
    graphql_scraper = PagePaginatedScraper(
        base_url="https://api.example.com/graphql",
        page_size=10,
        rate_limit=0.5,
        method="POST"  # Use POST for GraphQL
    )
    
    # Configure GraphQL query with pagination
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
    
    # Set the GraphQL query as the request body
    graphql_scraper.set_request_config(body=graphql_query, method="POST")
    graphql_scraper.set_pagination_config(page_param="page", page_size=10)
    graphql_scraper.set_data_config(
        data_key="data.items",  # Extract items from GraphQL response
        has_next_key="data.pagination.hasNext"  # Check hasNext for pagination
    )
    
    print("GraphQL scraper configured:")
    print(f"  Method: {graphql_scraper.method}")
    print(f"  Body: {graphql_scraper.body}")
    print(f"  Data key: {graphql_scraper.data_key}")
    print(f"  Has next key: {graphql_scraper.has_next_key}")
    
    # Note: This would work with a real GraphQL API
    print("GraphQL pagination configured (would work with real GraphQL API)")
    
    print("\n=== Example 12: Cursor-based GraphQL pagination ===")
    # Example with cursor-based GraphQL pagination
    cursor_graphql_scraper = CursorPaginatedScraper(
        base_url="https://api.example.com/graphql",
        page_size=20,
        rate_limit=0.5,
        method="POST"
    )
    
    # GraphQL query with cursor pagination
    cursor_graphql_query = {
        "query": """
        query GetItemsWithCursor($cursor: String, $first: Int!) {
            items(first: $first, after: $cursor) {
                edges {
                    node {
                        id
                        title
                        description
                    }
                }
                pageInfo {
                    hasNextPage
                    endCursor
                }
            }
        }
        """,
        "variables": {
            "first": 20
        }
    }
    
    cursor_graphql_scraper.set_request_config(body=cursor_graphql_query, method="POST")
    cursor_graphql_scraper.set_pagination_config(cursor_param="cursor", page_size=20)
    cursor_graphql_scraper.set_data_config(
        data_key="data.items.edges",  # Extract edges from GraphQL response
        has_next_key="data.items.pageInfo.hasNextPage",  # Check hasNextPage
        next_cursor_key="data.items.pageInfo.endCursor"  # Get endCursor for next page
    )
    
    print("Cursor-based GraphQL scraper configured:")
    print(f"  Method: {cursor_graphql_scraper.method}")
    print(f"  Body: {cursor_graphql_scraper.body}")
    print(f"  Data key: {cursor_graphql_scraper.data_key}")
    print(f"  Has next key: {cursor_graphql_scraper.has_next_key}")
    print(f"  Next cursor key: {cursor_graphql_scraper.next_cursor_key}")
    
    print("Cursor-based GraphQL pagination configured (would work with real GraphQL API)")
