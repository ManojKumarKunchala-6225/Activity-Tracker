import threading
import time
import json
from datetime import datetime
import os

from window_tracker import start_tracking as track_windows
from file_watcher import start_watching
from calendar_sync import log_events
from summarizer import generate_summary, save_summary


class ActivityTracker:
    def __init__(self, config_file='config.json'):
        self.load_config(config_file)
        self.log_file = f"activity_log_{datetime.now().strftime('%Y-%m')}.jsonl"
        self.running = False

    def load_config(self, config_file):
        """Load configuration"""
        try:
            with open(config_file, 'r') as f:
                config = json.load(f)
                self.watch_folders = config.get('watch_folders', [])
                # using openai_api_key instead of anthropic_api_key
                self.api_key = config.get('openai_api_key', '')
                self.tracking_interval = config.get('tracking_interval', 5)
                self.file_debounce_seconds = config.get('file_debounce_seconds', 60)
        except FileNotFoundError:
            print("Config file not found. Using defaults.")
            self.watch_folders = []
            self.api_key = ''
            self.tracking_interval = 5
            self.file_debounce_seconds = 60

    def start(self):
        """Start all tracking components"""
        self.running = True
        print("🚀 Activity Tracker Started!\n")

        # Window tracking WITH OpenAI key + watch_folders (for app session summaries)
        window_thread = threading.Thread(
            target=track_windows,
            args=(self.log_file, self.tracking_interval),
            kwargs={
                "api_key": self.api_key,
                "watch_folders": self.watch_folders
            },
            daemon=True
        )
        window_thread.start()

        # File watching WITH OpenAI key (for per-file summaries)
        if self.watch_folders:
            self.observers = start_watching(
                self.watch_folders,
                self.log_file,
                debounce_seconds=self.file_debounce_seconds,
                api_key=self.api_key,
            )

        print("\nSyncing calendar events...")
        log_events(self.log_file)

        print("\n✅ All systems running!")
        print("Press Ctrl+C to generate summary and exit\n")

    def generate_end_of_day_summary(self):
        """Generate and save daily summary"""
        if not self.api_key:
            print("⚠️  No API key configured. Skipping summary generation.")
            return

        print("\n📊 Generating daily summary...")
        # NOTE: summarizer.py currently still uses Anthropic;
        # you can switch it to OpenAI later if you want.
        summary = generate_summary(self.log_file, self.api_key)
        filename = save_summary(summary)
        print(f"✅ Summary complete: {filename}")
        return summary


def main():
    if not os.path.exists('config.json'):
        config = {
            "watch_folders": [
                "D:/Git",
                "D:/Manu"
            ],
            "openai_api_key": "YOUR_OPENAI_API_KEY_HERE",
            "tracking_interval": 5,
            "file_debounce_seconds": 60
        }
        with open('config.json', 'w') as f:
            json.dump(config, f, indent=2)
        print("Created config.json - Please edit with your settings!")
        return

    tracker = ActivityTracker()
    tracker.start()

    try:
        while True:
            time.sleep(10)
    except KeyboardInterrupt:
        print("\n\n🛑 Stopping tracker...")
        tracker.generate_end_of_day_summary()
        print("\n👋 Goodbye!")


if __name__ == "__main__":
    main()
