"""Deepan AI Mark III: Local-first terminal chat with streaming, error recovery, and vision."""

from ollama_client import OllamaClient
from conversation import ConversationMemory
from screen_capture import ScreenCapture, ScreenCaptureError
from config import (
    OLLAMA_BASE_URL,
    MODEL_NAME,
    SYSTEM_PROMPT,
    VISION_MODEL_NAME,
    VISION_SYSTEM_PROMPT,
)
import sys


def demo_retry_test(client: OllamaClient, memory: ConversationMemory) -> None:
    """
    Demonstrate retry behavior with exponential backoff.

    DEBUG COMMAND: Temporarily reconfigures the client to point at an unreachable
    port, triggers a failure, and shows retry attempts with backoff delays.

    Args:
        client: The OllamaClient instance.
        memory: The ConversationMemory instance (unused in this demo).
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


def handle_vision_query(
    client: OllamaClient, memory: ConversationMemory, user_question: str
) -> None:
    """
    Handle a vision-based query by capturing the screen and analyzing it.

    Captures a screenshot, sends it to the vision model with the user's question,
    and adds a text-only summary to conversation memory (not the raw image).

    Args:
        client: The OllamaClient instance.
        memory: The ConversationMemory instance.
        user_question: The user's question about what they want to see.
    """
    print("\n[vision] Capturing screen...")

    try:
        screen_capturer = ScreenCapture()
        image_base64 = screen_capturer.capture()
    except ScreenCaptureError as e:
        print(f"ERROR: {e}\n")
        return

    print("[vision] Screen captured. Sending to vision model...\n")

    try:
        vision_messages = [
            {"role": "system", "content": VISION_SYSTEM_PROMPT},
            {"role": "user", "content": user_question},
        ]

        response = client.chat_with_image(vision_messages, image_base64)

        print(f"Assistant (vision): {response}\n")

        summary = f"[Screen Analysis] User asked: {user_question}\nAssistant analyzed the screen and responded."
        memory.add_user_message(user_question)
        memory.add_assistant_message(summary)

    except RuntimeError as e:
        print(f"ERROR: {e}")
        if "not found" in str(e).lower():
            print(f"(To enable vision, run: ollama pull {VISION_MODEL_NAME})\n")
        else:
            print("(Assistant is unavailable — check that Ollama is running.)\n")


def main() -> None:
    """Main entry point for the chat assistant with streaming, error recovery, and vision."""

    client = OllamaClient(OLLAMA_BASE_URL, MODEL_NAME, SYSTEM_PROMPT)
    memory = ConversationMemory()

    print("Starting Deepan AI (Mark III)...")
    if not client.test_connection():
        print("ERROR: Could not reach Ollama — is `ollama serve` running?")
        print(f"(Tried connecting to {OLLAMA_BASE_URL})")
        return

    print(f"✓ Connected to Ollama ({MODEL_NAME})")
    print("Type 'exit' or 'quit' to leave, 'clear' to reset memory.")
    print("Vision commands:")
    print("  - Type 'look at my screen' to analyze what's on your screen.")
    print("  - Type '/vision <question>' to ask about your screen.")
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

        if user_input.lower() == "look at my screen":
            handle_vision_query(client, memory, "What do you see on my screen?")
            continue

        if user_input.lower().startswith("/vision "):
            vision_question = user_input[8:].strip()
            if vision_question:
                handle_vision_query(client, memory, vision_question)
            else:
                print("(Please provide a question, e.g., /vision What is this?)\n")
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
