"""Dependency checker: Verify all required libraries and Vosk model are available."""

import sys
import os


def check_dependencies() -> bool:
    """Check if all required dependencies are installed.

    Returns:
        True if all dependencies are available, False otherwise.
    """
    print("Checking dependencies...\n")

    dependencies = ["vosk", "pyttsx3", "sounddevice", "keyboard", "numpy"]
    all_ok = True

    for dep in dependencies:
        try:
            __import__(dep)
            print(f"✓ {dep}")
        except ImportError:
            print(f"✗ {dep} NOT FOUND")
            all_ok = False

    print()
    return all_ok


def check_vosk_model() -> bool:
    """Check if the Vosk model is present.

    Returns:
        True if the model is found, False otherwise.
    """
    print("Checking Vosk model...\n")

    model_dir = "models/vosk-model-small-en-us"

    if os.path.exists(model_dir):
        if os.path.isdir(model_dir) and os.listdir(model_dir):
            print(f"✓ Vosk model found at {model_dir}")
            return True
        else:
            print(f"✗ Model directory exists but is empty: {model_dir}")
            return False
    else:
        print(f"✗ Vosk model NOT FOUND at {model_dir}")
        print("\nTo download:")
        print("1. Visit: https://alphacephei.com/vosk/models")
        print("2. Download the English small model (vosk-model-small-en-us-*.zip)")
        print("3. Extract to: models/vosk-model-small-en-us/")
        return False


def check_audio_device() -> bool:
    """Check if an audio input device is available.

    Returns:
        True if audio input is available, False otherwise.
    """
    print("\nChecking audio devices...\n")

    try:
        import sounddevice as sd

        devices = sd.query_devices()
        input_devices = [d for d in devices if d["max_input_channels"] > 0]

        if input_devices:
            print(f"✓ Found {len(input_devices)} audio input device(s):")
            for i, dev in enumerate(input_devices):
                print(f"  [{i}] {dev['name']}")
            return True
        else:
            print("✗ No audio input devices found")
            return False

    except Exception as e:
        print(f"✗ Error checking audio devices: {e}")
        return False


def check_output_device() -> bool:
    """Check if an audio output device is available.

    Returns:
        True if audio output is available, False otherwise.
    """
    print("\nChecking audio output devices...\n")

    try:
        import sounddevice as sd

        devices = sd.query_devices()
        output_devices = [d for d in devices if d["max_output_channels"] > 0]

        if output_devices:
            print(f"✓ Found {len(output_devices)} audio output device(s):")
            for i, dev in enumerate(output_devices):
                print(f"  [{i}] {dev['name']}")
            return True
        else:
            print("✗ No audio output devices found")
            return False

    except Exception as e:
        print(f"✗ Error checking audio output devices: {e}")
        return False


def main() -> None:
    """Run all dependency checks."""
    print("=" * 60)
    print("AI JARVIS - DEPENDENCY CHECK")
    print("=" * 60)
    print()

    results = {
        "Dependencies": check_dependencies(),
        "Vosk Model": check_vosk_model(),
        "Audio Input": check_audio_device(),
        "Audio Output": check_output_device(),
    }

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    for check, passed in results.items():
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{check:20} {status}")

    print("=" * 60)

    if all(results.values()):
        print("\n✓ All checks passed! You can run: python main.py")
        sys.exit(0)
    else:
        print("\n✗ Some checks failed. See above for details.")
        sys.exit(1)


if __name__ == "__main__":
    main()
