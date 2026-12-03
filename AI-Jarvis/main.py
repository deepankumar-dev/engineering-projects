"""AI Jarvis: Voice-first, offline desktop assistant."""

import sys
import keyboard
from listener import VoiceListener
from speaker import VoiceSpeaker
from command_router import CommandRouter
from handlers.app_launcher import AppLauncherHandler
from handlers.reminders import ReminderHandler
from handlers.file_reader import FileReaderHandler


class JarvisAssistant:
    """Main Jarvis assistant orchestrating voice I/O and command routing."""

    def __init__(self) -> None:
        """Initialize Jarvis with listener, speaker, and handlers."""
        try:
            self.listener = VoiceListener()
        except FileNotFoundError as e:
            print(f"ERROR: {e}")
            sys.exit(1)

        self.speaker = VoiceSpeaker()
        self.router = CommandRouter()

        # Register handlers
        self.reminder_handler = ReminderHandler(self.speaker.speak)
        self.router.register(AppLauncherHandler())
        self.router.register(self.reminder_handler)
        self.router.register(FileReaderHandler())

        self.running = True

    def speak_greeting(self) -> None:
        """Speak the startup greeting."""
        self.speaker.speak("Jarvis is ready. Hold spacebar to speak.")

    def listen_for_push_to_talk(self) -> bool:
        """Wait for spacebar to be held down.

        Returns:
            True if spacebar is held (recording), False on exit command.
        """
        print("Waiting for spacebar... (press to start recording)")
        keyboard.wait("space")
        return True

    def record_command(self) -> str:
        """Record audio while spacebar is held.

        Returns:
            The transcribed text from the recorded audio.
        """
        print("Recording... (release spacebar to stop)")
        self.listener.record_and_transcribe(duration=0.5)  # Prime the recorder

        recorded_audio = b""
        start_time = None

        try:
            while keyboard.is_pressed("space"):
                # Record in short chunks to be responsive to spacebar release
                chunk = self.listener.record_and_transcribe(duration=0.1)
                if chunk:
                    recorded_audio += chunk.encode()

            # Do final transcription
            if recorded_audio or True:  # Always transcribe, even if empty
                text = self.listener.record_and_transcribe(duration=1.0)
                return text

        except Exception as e:
            print(f"Recording error: {e}")
            return ""

        return ""

    def run(self) -> None:
        """Main event loop: push-to-talk, transcribe, route, speak."""
        self.speak_greeting()

        while self.running:
            try:
                # Wait for spacebar press
                self.listen_for_push_to_talk()

                # Record and transcribe while spacebar is held
                command_text = self.record_command()

                if command_text:
                    print(f"You said: {command_text}")

                    # Check for exit commands
                    if any(
                        word in command_text
                        for word in ["exit", "shut down", "goodbye", "quit"]
                    ):
                        self.speaker.speak("Goodbye.")
                        self.running = False
                        break

                    # Route to handler and speak response
                    response = self.router.route(command_text)
                    print(f"Jarvis: {response}")
                    self.speaker.speak(response)
                else:
                    print("No speech detected. Try again.")

            except KeyboardInterrupt:
                print("\nInterrupted by user.")
                self.speaker.speak("Shutting down.")
                self.running = False
                break
            except Exception as e:
                print(f"Error in main loop: {e}")
                self.speaker.speak("An error occurred. Please try again.")

    def cleanup(self) -> None:
        """Clean up resources (cancel pending reminders, etc.)."""
        self.reminder_handler.cancel_all()
        print("Cleanup complete.")


def main() -> None:
    """Entry point for Jarvis."""
    jarvis = JarvisAssistant()
    try:
        jarvis.run()
    finally:
        jarvis.cleanup()


if __name__ == "__main__":
    main()
