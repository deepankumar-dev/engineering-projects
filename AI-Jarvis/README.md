# AI Jarvis — Voice-First Offline Desktop Assistant

A fully offline, Python-based voice assistant for automating simple enterprise-style task workflows. No cloud APIs, no API keys—everything runs locally.

## Features

- **Push-to-talk interface**: Hold spacebar to record, release to transcribe
- **Offline speech recognition**: Vosk (small English model)
- **Offline text-to-speech**: pyttsx3 with OS voices
- **Command routing**: Extensible handler architecture
- **Built-in handlers**:
  - `AppLauncherHandler`: Open applications (notepad, calculator, browser, explorer, etc.)
  - `ReminderHandler`: Set reminders with natural language ("remind me to call the client in 10 minutes")
  - `FileReaderHandler`: Read text files aloud

## System Requirements

- **Python 3.8+**
- **Windows** (primary support; Linux/Mac require adjustments to audio capture and keyboard hooking)
- Microphone for audio input
- Speakers or headphones for audio output

## Installation

### 1. Clone/Create the Project

```bash
cd C:\Users\<YourUsername>\OneDrive\Attachments\Desktop\Projects\AI-Jarvis
```

### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
```

**Note:** On Windows, if `sounddevice` installation fails, ensure you have a C++ compiler installed (Visual Studio Build Tools or MinGW).

### 3. Download the Vosk Model

1. Visit [alphacephei.com/vosk/models](https://alphacephei.com/vosk/models)
2. Download the **English small model** (e.g., `vosk-model-small-en-us-0.15.zip`)
3. Extract it into the `models/` directory so the structure is:
   ```
   AI-Jarvis/
   └── models/
       └── vosk-model-small-en-us-0.15/
           ├── am/
           ├── conf/
           ├── graph/
           └── ivector/
   ```

**Alternative:** If the directory name differs, update the `model_path` in `main.py`:
```python
self.listener = VoiceListener(model_path="models/vosk-model-small-en-us-0.15")
```

### 4. (Optional) Create a Notes Directory

For the FileReaderHandler to work:
```bash
mkdir notes
```

Create a sample note:
```bash
echo "This is my first note" > notes/notes.txt
```

## Usage

### Running Jarvis

```bash
python main.py
```

You'll hear: *"Jarvis is ready. Hold spacebar to speak."*

### Push-to-Talk Workflow

1. **Hold spacebar** to start recording
2. **Speak your command** clearly
3. **Release spacebar** to stop recording and transcribe
4. **Listen** for Jarvis's spoken response

### Example Commands

**Launch applications:**
- "open notepad"
- "launch calculator"
- "open browser"
- "open file explorer"

**Set reminders:**
- "remind me to call the client in 10 minutes"
- "remind me to check email in 5 minutes"
- "remind me to stand up in 30 seconds"

**Read files:**
- "read my notes"
- "read todo"

**Exit:**
- "exit" / "quit" / "shut down" / "goodbye"

## Architecture

### Command Router & Handlers

Each handler implements two methods:

- **`can_handle(text: str) -> bool`**: Determines if the handler recognizes the command
- **`handle(text: str) -> str`**: Executes the command and returns a spoken response

To add a new handler:

1. Create a new class inheriting from `CommandHandler` in `handlers/`
2. Implement `can_handle()` and `handle()`
3. Register it in `main.py`:
   ```python
   self.router.register(MyNewHandler())
   ```

No changes to `CommandRouter` needed—the dispatch is automatic.

### File Structure

```
AI-Jarvis/
├── main.py                 # Entry point, main event loop
├── listener.py            # VoiceListener class (Vosk integration)
├── speaker.py             # VoiceSpeaker class (pyttsx3 wrapper)
├── command_router.py      # CommandRouter and CommandHandler base class
├── handlers/
│   ├── __init__.py
│   ├── app_launcher.py    # Launch applications
│   ├── reminders.py       # Remind after a delay
│   └── file_reader.py     # Read text files aloud
├── models/                # (empty, for Vosk model)
├── notes/                 # (optional, for FileReaderHandler)
├── requirements.txt       # Python dependencies
└── README.md
```

## Known Limitations

### Vosk Small Model
- **Accuracy**: The small Vosk model has ~85-90% accuracy on clear speech in quiet environments. Noisy environments significantly reduce accuracy.
- **Vocabulary**: Limited to common words; specialized technical terms may be misrecognized.
- **Silence handling**: Long pauses between words may cause premature transcription cutoff.
- **Accents**: Works best with neutral English accents; strong accents may reduce accuracy.

### `keyboard` Library
- **Windows-only by default**: The `keyboard` library requires admin/elevated privileges on Windows to capture global key events. Run the script as Administrator if spacebar doesn't register.
- **Linux/Mac**: Would require `pynput` or alternative library for cross-platform support.
- **Conflicts**: May conflict with other applications that hook global keyboard events.

### Audio Capture (`sounddevice`)
- **Device selection**: If multiple audio devices are present, the default device is used. To select a specific device, modify `listener.py` to use `sd.query_devices()` and pass `device=<index>`.
- **Latency**: Network audio devices may introduce latency.

### Reminders
- **Pattern matching**: The reminder parser uses simple regex and does not support complex date expressions ("next Tuesday", "tomorrow at 2 PM"). Only numeric minute/second delays are supported.
- **Persistence**: Reminders are not persisted; they are lost if the program exits.
- **Overlap**: Multiple reminders can fire simultaneously if their timers overlap.

### File Reader
- **UTF-8 only**: Only reads files encoded as UTF-8.
- **No subdirectories**: Always reads from the `notes/` directory; nested subdirectories are not searched.
- **Text files only**: Only `.txt` files are supported.

## Troubleshooting

### "Vosk model not found"
Ensure the model is downloaded and extracted to `models/vosk-model-small-en-us/` with the correct directory structure.

### Spacebar not registering
- Run the script as **Administrator** on Windows.
- Check that no other application is capturing the spacebar globally.

### Poor audio quality / no transcription
- Check that your microphone is recognized: run `python -c "import sounddevice; print(sounddevice.query_devices())"`
- Speak clearly and at a normal volume.
- Ensure minimal background noise.
- Check microphone privacy settings in Windows.

### pyttsx3 speaks but sounds robotic
- Adjust `rate` and `volume` in `speaker.py` (default: 150 wpm, 0.9 volume).
- Different Windows voices can be selected; list available voices with:
  ```python
  import pyttsx3
  engine = pyttsx3.init()
  for voice in engine.getProperty('voices'):
      print(voice.name)
  ```

### Reminders don't fire
- Ensure the Jarvis window remains open and focused.
- Check that a system speaker/headphones is configured.

## Future Enhancements

- **Natural language parsing** for more flexible command syntax
- **Persistent reminder storage** (JSON or SQLite)
- **Custom wake word** detection (e.g., "Hey Jarvis")
- **System integration** (calendar events, email, Slack)
- **Cross-platform support** (Linux/Mac) with alternative keyboard/audio libraries
- **GUI dashboard** to manage reminders and view logs

## License

This project is provided as-is for personal and educational use.

## Support

For issues with dependencies or setup:
- **Vosk**: [alphacephei.com/vosk](https://alphacephei.com/vosk)
- **pyttsx3**: [github.com/nateshmbhat/pyttsx3](https://github.com/nateshmbhat/pyttsx3)
- **sounddevice**: [github.com/spatialaudio/python-sounddevice](https://github.com/spatialaudio/python-sounddevice)
- **keyboard**: [github.com/boppreh/keyboard](https://github.com/boppreh/keyboard)
