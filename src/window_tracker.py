import psutil
from datetime import datetime
import json
import time
import os

from openai import OpenAI  # pip install openai


# For Windows
try:
    import win32gui
    import win32process

    def get_active_window():
        try:
            window = win32gui.GetForegroundWindow()
            pid = win32process.GetWindowThreadProcessId(window)[1]
            app_name = psutil.Process(pid).name()
            window_title = win32gui.GetWindowText(window)
            return {
                "timestamp": datetime.now().isoformat(),
                "type": "app",
                "app": app_name,
                "title": window_title,
            }
        except Exception:
            return None
except ImportError:
    print("Warning: pywin32 not installed. Window tracking disabled.")

    def get_active_window():
        return None


def summarize_text_2_sentences(content, api_key):
    """
    Use OpenAI to summarize arbitrary text in EXACTLY 2 sentences.
    """
    if not content.strip():
        return "This session did not contain meaningful visible content to summarize."

    client = OpenAI(api_key=api_key)

    prompt = f"""You are an assistant that summarizes what the user is working on.

Here is the relevant content:

{content}

Write a concise summary in EXACTLY 2 sentences.
- Explain what the user is mainly doing or editing, in simple language.
- Do NOT add bullets, titles, or formatting. Just 2 plain sentences."""

    try:
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You summarize user work sessions."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=200,
        )
        text = completion.choices[0].message.content.strip().replace("\n", " ")
        parts = [s.strip() for s in text.split(".") if s.strip()]
        if len(parts) >= 2:
            return parts[0] + ". " + parts[1] + "."
        elif len(parts) == 1:
            return parts[0] + "."
        else:
            return "SUMMARY_ERROR: Empty session summary."
    except Exception as e:
        return f"SUMMARY_ERROR: OpenAI call failed ({e})."


def summarize_file_content(path, api_key):
    """
    Read the file (line by line) and summarize its actual content via OpenAI.
    """
    try:
        lines = []
        total_len = 0
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                lines.append(line.rstrip("\n"))
                total_len += len(line)
                if total_len > 6000:  # cap to ~6000 chars
                    break
        content = "\n".join(lines)
    except Exception as e:
        return f"SUMMARY_ERROR: Could not read file ({e})."

    return summarize_text_2_sentences(content, api_key)


def _find_file_in_folders(filename, folders):
    """
    Try to locate the given filename inside the provided folders.
    Returns full path or None.
    """
    if not folders:
        return None

    for root_folder in folders:
        if not root_folder or not os.path.exists(root_folder):
            continue
        for root, dirs, files in os.walk(root_folder):
            if filename in files:
                return os.path.join(root, filename)
    return None


def _build_summary_for_session(session, api_key, watch_folders=None):
    """
    Build a 2-sentence summary for an app session.
    If it's an editor session and we can find the file, summarize the file content.
    Otherwise, summarize based on app name + window title + duration.
    """
    app = session["app"]
    title = session["title"]
    duration = int((session["last_seen"] - session["start"]).total_seconds())

    editor_apps = ["code.exe", "pycharm64.exe", "notepad++.exe", "notepad.exe", "sublime_text.exe"]
    if app.lower() in editor_apps and watch_folders:
        parts = title.split(" - ")
        if parts:
            possible_file = parts[0].strip()  # e.g. "manoj.py"
            if any(
                possible_file.endswith(ext)
                for ext in [".py", ".txt", ".md", ".json", ".js", ".html", ".htm"]
            ):
                file_path = _find_file_in_folders(possible_file, watch_folders)
                if file_path:
                    # 🔥 Summarize ACTUAL file content (line by line)
                    return summarize_file_content(file_path, api_key)

    # Fallback: summarize the session context itself via AI
    context = (
        f"The user is working in {app} with window titled '{title}' "
        f"for about {duration} seconds."
    )
    return summarize_text_2_sentences(context, api_key)


def _flush_session(session, log_file, min_session_duration, api_key, watch_folders=None):
    """
    Write a summarized session to the log file if it meets the minimum duration.
    """
    if not session:
        return

    duration = (session["last_seen"] - session["start"]).total_seconds()
    if duration < min_session_duration:
        return

    if api_key:
        summary_text = _build_summary_for_session(session, api_key, watch_folders=watch_folders)
    else:
        summary_text = "SUMMARY_ERROR: No API key configured; cannot summarize session."

    entry = {
        "timestamp": session["start"].isoformat(),
        "type": "app",
        "app": session["app"],
        "title": session["title"],
        "start": session["start"].isoformat(),
        "end": session["last_seen"].isoformat(),
        "duration_seconds": int(duration),
        "summary": summary_text,
    }

    with open(log_file, "a") as f:
        f.write(json.dumps(entry) + "\n")

    print(
        f"Logged session: {entry['app']} - {entry['title'][:50]} "
        f"({int(duration)}s) [summary added]"
    )


def start_tracking(
    log_file,
    interval=5,
    min_session_duration=10,
    idle_timeout=60,
    api_key=None,
    watch_folders=None,
):
    """
    Track active window every `interval` seconds, group into sessions,
    and add a 2-sentence summary for each app session.
    """
    print(f"Started window tracking (every {interval}s)...")
    print(f"Minimum session duration: {min_session_duration}s\n")

    current_session = None

    while True:
        now = datetime.now()
        activity = get_active_window()

        if activity:
            app = activity["app"]
            title = activity["title"]
            key = (app, title)

            if current_session is None:
                current_session = {
                    "app": app,
                    "title": title,
                    "start": now,
                    "last_seen": now,
                }
            else:
                current_key = (current_session["app"], current_session["title"])

                if key == current_key:
                    current_session["last_seen"] = now
                else:
                    _flush_session(
                        current_session,
                        log_file,
                        min_session_duration,
                        api_key,
                        watch_folders,
                    )
                    current_session = {
                        "app": app,
                        "title": title,
                        "start": now,
                        "last_seen": now,
                    }

        else:
            if current_session:
                since_last_seen = (now - current_session["last_seen"]).total_seconds()
                if since_last_seen > idle_timeout:
                    _flush_session(
                        current_session,
                        log_file,
                        min_session_duration,
                        api_key,
                        watch_folders,
                    )
                    current_session = None

        if current_session:
            since_last_seen = (now - current_session["last_seen"]).total_seconds()
            if since_last_seen > idle_timeout:
                _flush_session(
                    current_session,
                    log_file,
                    min_session_duration,
                    api_key,
                    watch_folders,
                )
                current_session = None

        time.sleep(interval)
