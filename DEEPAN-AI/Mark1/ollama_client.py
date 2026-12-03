"""Client for communicating with the local Ollama API."""

from typing import List, Dict
import requests


class OllamaClient:
    """
    Client for interacting with a local Ollama inference server.

    Sends conversation history to the Ollama chat API and retrieves model responses.
    Designed to be model-agnostic: takes full message history and returns text.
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

    def test_connection(self) -> bool:
        """
        Test if Ollama server is reachable.

        Returns:
            True if connection successful, False otherwise.
        """
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            return response.status_code == 200
        except (requests.ConnectionError, requests.Timeout):
            return False

    def chat(self, messages: List[Dict[str, str]]) -> str:
        """
        Send a message history to Ollama and get a model response.

        Args:
            messages: List of {role, content} dicts representing full conversation history.
                      Expected format: [{"role": "system", "content": "..."}, {"role": "user", ...}, ...]

        Returns:
            The model's text response.

        Raises:
            RuntimeError: If the API call fails with user-friendly error messages.
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False
        }

        try:
            response = requests.post(self.endpoint, json=payload, timeout=60)
            response.raise_for_status()
            data = response.json()
            return data.get("message", {}).get("content", "").strip()
        except requests.Timeout:
            raise RuntimeError(
                "Request to Ollama timed out. The model may be slow or still loading."
            )
        except requests.ConnectionError:
            raise RuntimeError(
                f"Could not reach Ollama — is `ollama serve` running on {self.base_url}?"
            )
        except requests.HTTPError as e:
            raise RuntimeError(
                f"Ollama API error: {e.response.status_code}\n{e.response.text}"
            )
        except ValueError as e:
            raise RuntimeError(f"Invalid response from Ollama (not valid JSON): {e}")
        except Exception as e:
            raise RuntimeError(f"Unexpected error communicating with Ollama: {e}")
