"""Retry policy with exponential backoff for resilient API calls."""

from typing import Callable, TypeVar, Any
import time

T = TypeVar("T")


class RetryPolicy:
    """
    Encapsulates retry logic with exponential backoff.

    Retries only on retryable failures: connection errors, timeouts, 5xx responses.
    Non-retryable failures (4xx client errors) fail fast without retry.
    """

    def __init__(self, max_retries: int, initial_backoff_seconds: float) -> None:
        """
        Initialize retry policy.

        Args:
            max_retries: Maximum number of retry attempts (e.g., 3 means 3 retries after initial attempt).
            initial_backoff_seconds: Initial backoff duration in seconds (doubled after each retry).
        """
        self.max_retries = max_retries
        self.initial_backoff_seconds = initial_backoff_seconds

    def is_retryable(self, exception: Exception) -> bool:
        """
        Determine if an exception is retryable.

        Args:
            exception: The exception that occurred.

        Returns:
            True if the exception is retryable, False otherwise.
        """
        exception_type = type(exception).__name__

        retryable_exceptions = {
            "ConnectionError",
            "Timeout",
            "ConnectTimeout",
            "ReadTimeout",
            "OllamaServerError",
        }

        if exception_type in retryable_exceptions:
            return True

        if hasattr(exception, "response") and hasattr(exception.response, "status_code"):
            return 500 <= exception.response.status_code < 600

        return False

    def execute_with_retry(
        self, func: Callable[..., T], *args: Any, **kwargs: Any
    ) -> T:
        """
        Execute a function with exponential backoff retry logic.

        Args:
            func: The function to execute.
            *args: Positional arguments to pass to func.
            **kwargs: Keyword arguments to pass to func.

        Returns:
            The return value of func.

        Raises:
            The last exception encountered if all retries are exhausted.
        """
        last_exception = None

        for attempt in range(1, self.max_retries + 2):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                last_exception = e

                if not self.is_retryable(e):
                    raise

                if attempt > self.max_retries + 1:
                    raise

                backoff_seconds = self.initial_backoff_seconds * (2 ** (attempt - 1))
                print(
                    f"[retry] Attempt {attempt} failed: {type(e).__name__}. "
                    f"Retrying in {backoff_seconds:.1f}s..."
                )
                time.sleep(backoff_seconds)

        if last_exception:
            raise last_exception

        return None
