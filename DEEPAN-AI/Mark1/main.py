"""Deepan AI Mark I: Local-first terminal chat assistant with conversation memory."""

from ollama_client import OllamaClient
from conversation import ConversationMemory
from config import OLLAMA_BASE_URL, MODEL_NAME, SYSTEM_PROMPT


def main() -> None:
    """Main entry point for the chat assistant."""

    # Initialize client and memory
    client = OllamaClient(OLLAMA_BASE_URL, MODEL_NAME, SYSTEM_PROMPT)
    memory = ConversationMemory()

    # Test connection and show startup message
    print("Starting Deepan AI (Mark I)...")
    if not client.test_connection():
        print("ERROR: Could not reach Ollama — is `ollama serve` running?")
        print(f"(Tried connecting to {OLLAMA_BASE_URL})")
        return

    print(f"✓ Connected to Ollama ({MODEL_NAME})")
    print("Type 'exit' or 'quit' to leave, 'clear' to reset memory.\n")

    # Main chat loop
    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        # Ignore empty input
        if not user_input:
            continue

        # Handle special commands
        if user_input.lower() in ("exit", "quit"):
            print("Goodbye!")
            break

        if user_input.lower() == "clear":
            memory.clear()
            print("(Conversation memory cleared.)\n")
            continue

        # Add user message to memory
        memory.add_user_message(user_input)

        try:
            # Build complete message list with system prompt at the start
            messages_to_send = (
                [{"role": "system", "content": SYSTEM_PROMPT}]
                + memory.get_history()
            )
            response = client.chat(messages_to_send)
            memory.add_assistant_message(response)
            print(f"Assistant: {response}\n")
        except RuntimeError as e:
            print(f"ERROR: {e}\n")
            # Remove the failed user message to keep memory clean
            if memory.messages and memory.messages[-1]["role"] == "user":
                memory.messages.pop()


if __name__ == "__main__":
    main()
