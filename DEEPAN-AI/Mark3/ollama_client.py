"""Client for communicating with the local Ollama API."""

from typing import List, Dict, Iterator
import requests
import json

from retry_policy import RetryPolicy
from config import MAX_RETRIES, INITIAL_BACKOFF_SECONDS, REQUEST_TIMEOUT_SECONDS, VISION_MODEL_NAME


class OllamaClient:
    """
    Client for interacting with a local Ollama inference server.

    Sends conversation history to the Ollama chat API and retrieves model responses.
    Designed to be model-agnostic: takes full message history and returns text.

    Mark II enhancements:
    - Automatic retry logic with exponential backoff for retryable failures.
    - Streaming responses via chat_stream() method.

    Mark III enhancements:
    - Vision-based input via chat_with_image() method.
    - Supports image analysis using a separate vision model.

    All methods maintain Mark I/II backward compatibility.
    """

    def __init__(self, base_url: str, model: str, system_prompt: str) -> None:
        """
        Initialize the Ollama client.

        Args:
            base_url: Base URL of the Ollama API (e.g., http://localhost:11434)
            model: Name of the model to use (e.g., llama3)
            system_prompt: System prompt to guide the model's behavior
        """
        self.base_url = base_url
        self.model = model
        self.system_prompt = system_prompt
        self.endpoint = f"{base_url}/api/chat"
        self.retry_policy = RetryPolicy(MAX_RETRIES, INITIAL_BACKOFF_SECONDS)

    def test_connection(self) -> bool:
        """
        Test if Ollama server is reachable.

        Returns:
            True if connection successful, False otherwise.
        """
        try:
            response = requests.get(
                f"{self.base_url}/api/tags", timeout=REQUEST_TIMEOUT_SECONDS
            )
            return response.status_code == 200
        except (requests.ConnectionError, requests.Timeout):
            return False

    def chat(self, messages: List[Dict[str, str]]) -> str:
        """
        Send a message history to Ollama and get a model response.

        Original Mark I method, retained for backward compatibility.
        Non-streaming callers can still use this. Includes retry logic.

        Args:
            messages: List of {role, content} dicts representing full conversation history.
                      Expected format: [{"role": "system", "content": "..."}, {"role": "user", ...}, ...]

        Returns:
            The model's text response.

        Raises:
            RuntimeError: If the API call fails with user-friendly error messages.
        """

        def _make_request() -> str:
            payload = {"model": self.model, "messages": messages, "stream": False}

            response = requests.post(
                self.endpoint, json=payload, timeout=REQUEST_TIMEOUT_SECONDS
            )
            response.raise_for_status()
            data = response.json()
            return data.get("message", {}).get("content", "").strip()

        try:
            return self.retry_policy.execute_with_retry(_make_request)
        except requests.Timeout:
            raise RuntimeError(
                "Request to Ollama timed out. The model may be slow or still loading."
            )
        except requests.ConnectionError:
            raise RuntimeError(
                f"Could not reach Ollama — is `ollama serve` running on {self.base_url}?"
            )
        except requests.HTTPError as e:
            status_code = e.response.status_code if hasattr(e, "response") else "unknown"
            if 400 <= status_code < 500:
                raise RuntimeError(f"Ollama client error ({status_code}): {e.response.text}")
            raise RuntimeError(
                f"Ollama API error: {status_code}\n{e.response.text if hasattr(e, 'response') else str(e)}"
            )
        except ValueError as e:
            raise RuntimeError(f"Invalid response from Ollama (not valid JSON): {e}")
        except Exception as e:
            raise RuntimeError(f"Unexpected error communicating with Ollama: {e}")

    def chat_stream(self, messages: List[Dict[str, str]]) -> Iterator[str]:
        """
        Send a message history to Ollama and stream the response.

        Mark II feature: yields response text chunks as they arrive from the server.
        Ollama streams newline-delimited JSON objects; this method parses each line
        and extracts the content delta.

        Args:
            messages: List of {role, content} dicts representing full conversation history.

        Yields:
            Text chunks of the model's response.

        Raises:
            RuntimeError: If the streaming request fails.
        """

        def _make_streaming_request() -> Iterator[str]:
            payload = {"model": self.model, "messages": messages, "stream": True}

            response = requests.post(
                self.endpoint,
                json=payload,
                timeout=REQUEST_TIMEOUT_SECONDS,
                stream=True,
            )
            response.raise_for_status()

            for line in response.iter_lines():
                if line:
                    try:
                        chunk = json.loads(line)
                        content = chunk.get("message", {}).get("content", "")
                        if content:
                            yield content
                    except json.JSONDecodeError:
                        continue

        try:
            yield from self.retry_policy.execute_with_retry(_make_streaming_request)
        except requests.Timeout:
            raise RuntimeError(
                "Stream request to Ollama timed out. The model may be slow or still loading."
            )
        except requests.ConnectionError:
            raise RuntimeError(
                f"Could not reach Ollama — is `ollama serve` running on {self.base_url}?"
            )
        except requests.HTTPError as e:
            status_code = e.response.status_code if hasattr(e, "response") else "unknown"
            if 400 <= status_code < 500:
                raise RuntimeError(f"Ollama client error ({status_code}): {e.response.text}")
            raise RuntimeError(
                f"Ollama API error: {status_code}\n{e.response.text if hasattr(e, 'response') else str(e)}"
            )
        except ValueError as e:
            raise RuntimeError(f"Invalid response from Ollama (not valid JSON): {e}")
        except Exception as e:
            raise RuntimeError(f"Unexpected error communicating with Ollama: {e}")

    def chat_with_image(
        self, messages: List[Dict[str, str]], image_base64: str
    ) -> str:
        """
        Send messages with an image to Ollama's vision model and get a response.

        Mark III feature: Supports multimodal vision-based queries.
        Attaches the image to the latest user message in the format expected by Ollama.

        Args:
            messages: List of {role, content} dicts representing conversation history.
                      The latest message should be from "user" (question about the image).
            image_base64: Base64-encoded image string (PNG, JPEG, etc.).

        Returns:
            The vision model's text response describing/analyzing the image.

        Raises:
            RuntimeError: If the API call fails or vision model is not available.
        """

        def _make_vision_request() -> str:
            if not messages or messages[-1].get("role") != "user":
                raise RuntimeError(
                    "Vision request requires at least one user message as the query."
                )

            messages_with_image = messages.copy()
            messages_with_image[-1] = {
                "role": "user",
                "content": messages[-1].get("content", ""),
                "images": [image_base64],
            }

            payload = {
                "model": VISION_MODEL_NAME,
                "messages": messages_with_image,
                "stream": False,
            }

            response = requests.post(
                self.endpoint, json=payload, timeout=REQUEST_TIMEOUT_SECONDS
            )
            response.raise_for_status()
            data = response.json()
            return data.get("message", {}).get("content", "").strip()

        try:
            return self.retry_policy.execute_with_retry(_make_vision_request)
        except requests.Timeout:
            raise RuntimeError(
                "Vision request to Ollama timed out. The model may be slow or still loading."
            )
        except requests.ConnectionError:
            raise RuntimeError(
                f"Could not reach Ollama — is `ollama serve` running on {self.base_url}?"
            )
        except requests.HTTPError as e:
            status_code = e.response.status_code if hasattr(e, "response") else "unknown"
            if status_code == 404:
                raise RuntimeError(
                    f"Vision model '{VISION_MODEL_NAME}' not found. "
                    f"Install it with: ollama pull {VISION_MODEL_NAME}"
                )
            if 400 <= status_code < 500:
                raise RuntimeError(f"Ollama client error ({status_code}): {e.response.text}")
            raise RuntimeError(
                f"Ollama API error: {status_code}\n{e.response.text if hasattr(e, 'response') else str(e)}"
            )
        except ValueError as e:
            raise RuntimeError(f"Invalid response from Ollama (not valid JSON): {e}")
        except Exception as e:
            raise RuntimeError(f"Unexpected error in vision request: {e}")
