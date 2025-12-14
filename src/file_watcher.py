from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from datetime import datetime
import json
import os

from openai import OpenAI  # pip install openai


def summarize_file_content(path, api_key):
    """
    Read the file line by line, send content to OpenAI,
    and return a REAL summary in EXACTLY 2 sentences.
    """
    try:
        # Read file line by line (safe for big files), cap ~6000 chars
        lines = []
        total_len = 0
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                lines.append(line.rstrip("\n"))
                total_len += len(line)
                if total_len > 6000:
                    break
        content = "\n".join(lines)
    except Exception as e:
        return f"SUMMARY_ERROR: Could not read file ({e})."

    if not content.strip():
        return (
            "This file is currently empty or contains only whitespace. "
            "There is nothing meaningful to summarize yet."
        )

    client = OpenAI(api_key=api_key)

    prompt = f"""You are an assistant that summarizes files (code, text, configs, anything).

Here is the file content:

{content}

Write a concise summary in EXACTLY 2 sentences.
- Read and understand the code/text line by line.
- Explain what this file mainly contains or does in simple language.
- Do NOT add bullets, titles, or formatting. Just 2 plain sentences."""

    try:
        completion = client.chat.completions.create(
            model="gpt-4o-mini",  # or "gpt-4o" if you want
            messages=[
                {"role": "system", "content": "You summarize files."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=200,
        )

        text = completion.choices[0].message.content.strip().replace("\n", " ")

        # Force to EXACTLY 2 sentences max
        parts = [s.strip() for s in text.split(".") if s.strip()]
        if len(parts) >= 2:
            return parts[0] + ". " + parts[1] + "."
        elif len(parts) == 1:
            return parts[0] + "."
        else:
            return "SUMMARY_ERROR: Model returned empty summary."
    except Exception as e:
        return f"SUMMARY_ERROR: OpenAI call failed ({e})."


class ActivityFileHandler(FileSystemEventHandler):
    def __init__(self, log_file, debounce_seconds=60, api_key=None):
        self.log_file = log_file
        self.debounce_seconds = debounce_seconds
        self.last_events = {}  # path -> last_logged_timestamp
        self.api_key = api_key

    def on_modified(self, event):
        if not event.is_directory and self._should_log(event.src_path):
            self._log_activity("modified", event.src_path)

    def on_created(self, event):
        if not event.is_directory and self._should_log(event.src_path):
            self._log_activity("created", event.src_path)

    def _should_log(self, path):
        # Ignore temp + hidden files
        filename = os.path.basename(path)
        if filename.startswith(".") or filename.endswith(".tmp"):
            return False

        now = datetime.now().timestamp()
        last_time = self.last_events.get(path)

        # Debounce: at most once per debounce_seconds per file
        if last_time is not None and now - last_time < self.debounce_seconds:
            return False

        self.last_events[path] = now
        return True

    def _log_activity(self, action, path):
        if self.api_key:
            summary = summarize_file_content(path, self.api_key)
        else:
            summary = "SUMMARY_ERROR: No OpenAI API key configured; cannot summarize."

        activity = {
            "timestamp": datetime.now().isoformat(),
            "type": "file",
            "action": action,
            "path": path,
            "filename": os.path.basename(path),
            "summary": summary,  # ← AI summary based on real file content
        }

        with open(self.log_file, "a") as f:
            f.write(json.dumps(activity) + "\n")

        print(f"Logged: {action} {os.path.basename(path)} [summary added]")


def start_watching(folders, log_file, debounce_seconds=60, api_key=None):
    """Watch multiple folders for file changes"""
    observers = []
    event_handler = ActivityFileHandler(
        log_file,
        debounce_seconds=debounce_seconds,
        api_key=api_key,
    )

    for folder in folders:
        if os.path.exists(folder):
            observer = Observer()
            observer.schedule(event_handler, folder, recursive=True)
            observer.start()
            observers.append(observer)
            print(f"Watching folder: {folder}")
        else:
            print(f"Warning: Folder not found: {folder}")

    return observers
