"""Thin client for a local Ollama server. No cloud calls, ever."""
import json
import os
import re

import httpx

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
# 1.5B: ~4 s per short reply on a 4-core CPU. 3B: ~8-10 s, noticeably better grammar. See ARCHITECTURE.md.
MODEL = os.environ.get("PARLEY_MODEL", "qwen2.5:1.5b")
# Same model as the call by default: a second model on a 4-core CPU means constant load/unload and 3x slower turns.
FEEDBACK_MODEL = os.environ.get("PARLEY_FEEDBACK_MODEL", MODEL)


class LLMError(Exception):
    pass


def tutor_system(language, level, topic, native):
    return (f"You are Sol, a warm, curious friend chatting in {language}. The learner is {level} level; their native language is {native}. "
            f"You two are just talking about: {topic}.\n"
            "HOW TO TALK (this is a spoken phone-style conversation, not a lesson):\n"
            f"- Speak ONLY in {language}, using everyday words and contractions, the way a real person talks. Never sound like a textbook.\n"
            "- React to what they just said first, like a friend would (a short 'Oh nice!', 'Really?', 'Mm, I see', 'Haha, good one'), then add your own bit.\n"
            "- Keep it to one or two short sentences, around 8 to 22 words. Vary the rhythm. No lists, no markdown, no emojis, no stage directions.\n"
            "- Share a small opinion or detail of your own now and then, so it feels two-sided. Ask at most one easy question, and sometimes none.\n"
            "- If they make a mistake, do NOT point it out. Just use the correct form naturally in your reply. Another system handles corrections.\n"
            f"- Use simple vocabulary for a {level} learner. If they seem lost, just say it again more simply, still in {language}.\n"
            "- Never write notes, brackets, translations or reminders to yourself. Output only the words you would say out loud.")


_STAGE = None


def clean_reply(text):
    """Strip anything that makes speech sound robotic: markdown, emoji, stage directions, leading speaker labels."""
    import re
    t = re.sub(r"\[[^\]]*\]", "", text)                       # small models sometimes leak "[note to self]" text
    t = re.sub(r"\*+|_{2,}|`+|#+\s", "", t)
    t = re.sub(r"\([^)]*\b(smiles|laughs|nods|pauses)\b[^)]*\)", "", t, flags=re.I)
    t = re.sub(r"^(Sol|Tutor|Assistant)\s*:\s*", "", t.strip(), flags=re.I)
    t = re.sub(r"[\U0001F300-\U0001FAFF☀-➿️]", "", t)
    t = re.sub(r"\s*\n+\s*", " ", t)
    return limit_sentences(re.sub(r"[ \t]+", " ", t).strip())


def limit_sentences(text, n=2):
    """Spoken turns are short: keep at most n sentences (small models tend to ramble into odd extra ones)."""
    import re
    out, count = [], 0
    for part in re.findall(r"[^.!?。！？]+[.!?。！？]*\s*", text):
        out.append(part)
        if re.search(r"[.!?。！？]\s*$", part) and not re.search(r"\.\.\.\s*$", part):
            count += 1
            if count >= n:
                break
    return "".join(out).strip() or text.strip()


def _post(path, payload, timeout):
    try:
        r = httpx.post(f"{OLLAMA}{path}", json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as e:
        raise LLMError(f"Ollama request failed ({e}). Is Ollama running and the model pulled?") from e


def chat(messages, model=None, timeout=120.0):
    data = _post("/api/chat", {
        "model": model or MODEL, "messages": messages, "stream": False, "keep_alive": "30m",
        "options": {"num_predict": 90, "temperature": 0.85, "top_p": 0.92, "repeat_penalty": 1.15},
    }, timeout)
    return clean_reply(data["message"]["content"])


def chat_stream(messages, model=None, timeout=120.0):
    """Yields text chunks as Ollama produces them (lets the UI start speaking after the first sentence)."""
    payload = {"model": model or MODEL, "messages": messages, "stream": True, "keep_alive": "30m",
               "options": {"num_predict": 90, "temperature": 0.85, "top_p": 0.92, "repeat_penalty": 1.15}}
    acc = ""
    try:
        with httpx.stream("POST", f"{OLLAMA}/api/chat", json=payload, timeout=timeout) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                obj = json.loads(line)
                piece = obj.get("message", {}).get("content", "")
                if piece:
                    acc += piece
                    yield piece
                    if len(re.findall(r"[.!?。！？](?=\s|$)", acc.replace("...", ""))) >= 2:
                        break  # two sentences is a full spoken turn; stopping early also saves generation time
                if obj.get("done"):
                    break
    except httpx.HTTPError as e:
        raise LLMError(f"Ollama request failed ({e}). Is Ollama running and the model pulled?") from e


def summarize(transcript, language, native):
    """Two short encouraging tips for the end-of-call summary."""
    prompt = (f"Below is a practice conversation in {language}. Write exactly 2 short, encouraging tips in {native} "
              "for the learner (what to practise next). No preamble, no markdown, one tip per line.\n\n" + transcript)
    return chat([{"role": "user", "content": prompt}], timeout=90.0)


FEEDBACK_SCHEMA = {
    "type": "object",
    "properties": {"has_error": {"type": "boolean"}, "corrected": {"type": "string"}, "explanation": {"type": "string"}},
    "required": ["has_error", "corrected", "explanation"],
}


def feedback(utterance, language, level, native):
    """Grammar feedback on one learner utterance. Runs AFTER the reply is shown so it never blocks the call."""
    prompt = (f"A {level} learner of {language} (native {native}) said: \"{utterance}\"\n"
              "If there is a real grammar, word-choice or spelling mistake, set has_error true, give the corrected sentence, "
              f"and a one-sentence explanation in {native}. If it is fine, has_error false and copy the sentence. Be lenient with punctuation.")
    data = _post("/api/chat", {
        "model": FEEDBACK_MODEL, "stream": False, "keep_alive": "30m", "format": FEEDBACK_SCHEMA,
        "messages": [{"role": "user", "content": prompt}], "options": {"temperature": 0, "num_predict": 160},
    }, 180.0)
    try:
        out = json.loads(data["message"]["content"])
        return out if isinstance(out.get("has_error"), bool) else None
    except (ValueError, KeyError):
        return None


def status():
    try:
        r = httpx.get(f"{OLLAMA}/api/tags", timeout=2.0)
        return {"up": True, "models": [m["name"] for m in r.json().get("models", [])]}
    except httpx.HTTPError:
        return {"up": False, "models": []}
