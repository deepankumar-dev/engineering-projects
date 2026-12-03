"""Deepan AI Mark II: Local-first terminal chat with streaming and error recovery."""

from ollama_client import OllamaClient
from conversation import ConversationMemory
from config import OLLAMA_BASE_URL, MODEL_NAME, SYSTEM_PROMPT
import sys


def demo_retry_test(client: OllamaClient, memory: ConversationMemory) -> None:
    """
    Demonstrate retry behavior with exponential backoff.

    DEBUG COMMAND: Temporarily reconfigures the client to point at an unreachable
    port, triggers a failure, and shows retry attempts with backoff delays.

    Args:
        client: The OllamaClient instance.
        memory: The ConversationMemory instance (unused in this demo, kept for API consistency).
    """
    print("\n[DEBUG] Starting retry-test demo...")
    print("[DEBUG] Temporarily pointing at http://localhost:59999 (unreachable).")
    print("[DEBUG] Expect 3 retry attempts with 1s -> 2s -> 4s backoff.\n")

    original_endpoint = client.endpoint
    client.endpoint = "http://localhost:59999/api/chat"

    try:
        test_message = [
            {"role": "system", "content": "Test"},
            {"role": "user", "content": "Test message"},
        ]
        response = client.chat(test_message)
        print(f"Response: {response}")
    except RuntimeError as e:
        print(f"\n[DEBUG] Demo concluded with expected failure: {e}")
    finally:
        client.endpoint = original_endpoint
        print("[DEBUG] Restored original endpoint.\n")


def main() -> None:
    """Main entry point for the chat assistant with streaming and error recovery."""

    client = OllamaClient(OLLAMA_BASE_URL, MODEL_NAME, SYSTEM_PROMPT)
    memory = ConversationMemory()

    print("Starting Deepan AI (Mark II)...")
    if not client.test_connection():
        print("ERROR: Could not reach Ollama — is `ollama serve` running?")
        print(f"(Tried connecting to {OLLAMA_BASE_URL})")
        return

    print(f"✓ Connected to Ollama ({MODEL_NAME})")
    print("Type 'exit' or 'quit' to leave, 'clear' to reset memory.")
    print("[DEBUG] Type 'retry-test' to demo retry behavior.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue

        if user_input.lower() in ("exit", "quit"):
            print("Goodbye!")
            break

        if user_input.lower() == "clear":
            memory.clear()
            print("(Conversation memory cleared.)\n")
            continue

        if user_input.lower() == "retry-test":
            demo_retry_test(client, memory)
            continue

        memory.add_user_message(user_input)

        try:
            messages_to_send = (
                [{"role": "system", "content": SYSTEM_PROMPT}] + memory.get_history()
            )

            print("Assistant: ", end="", flush=True)
            full_response = ""

            for chunk in client.chat_stream(messages_to_send):
                print(chunk, end="", flush=True)
                full_response += chunk

            print()
            memory.add_assistant_message(full_response)
            print()

        except RuntimeError as e:
            print(f"\nERROR: {e}")
            print("(Assistant is unavailable after several attempts — check that Ollama is running.)\n")

            if memory.messages and memory.messages[-1]["role"] == "user":
                memory.messages.pop()


if __name__ == "__main__":
    main()
