import anthropic
from datetime import datetime
import json

def read_todays_activities(log_file):
    """Read all activities from today"""
    today = datetime.now().date()
    activities = []
    
    try:
        with open(log_file, 'r') as f:
            for line in f:
                try:
                    activity = json.loads(line)
                    activity_date = datetime.fromisoformat(activity['timestamp']).date()
                    if activity_date == today:
                        activities.append(activity)
                except:
                    continue
    except FileNotFoundError:
        return []
    
    return activities


def _format_duration(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes = seconds // 60
    hours = minutes // 60
    minutes = minutes % 60
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def format_activities(activities):
    """Format activities into readable text"""
    apps = {}      # app_name -> total_seconds
    app_counts = {}  # app_name -> count (fallback)
    files = {}
    calendar = []
    
    for activity in activities:
        if activity['type'] == 'app':
            app_name = activity['app']
            duration = activity.get('duration_seconds')

            if duration is not None:
                # Session-based entry
                apps[app_name] = apps.get(app_name, 0) + duration
            else:
                # Old-style entry: count occurrences
                app_counts[app_name] = app_counts.get(app_name, 0) + 1
        
        elif activity['type'] == 'file':
            filepath = activity['path']
            files[filepath] = activity
        
        elif activity['type'] == 'calendar':
            calendar.append(activity)
    
    # Format output
    text = "Today's Activities:\n\n"
    
    text += "Applications Used:\n"
    # Prefer time-based data; if none, fall back to counts
    if apps:
        for app, total_sec in sorted(apps.items(), key=lambda x: x[1], reverse=True)[:10]:
            text += f"- {app}: ~{_format_duration(total_sec)}\n"
    else:
        for app, count in sorted(app_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
            text += f"- {app}: {count} times\n"
    
    text += "\nFiles Edited:\n"
    if files:
        for filepath, activity in list(files.items())[:20]:
            text += f"- {activity['filename']} ({activity['action']})\n"
    else:
        text += "- None\n"
    
    text += "\nCalendar Events:\n"
    if calendar:
        for event in calendar:
            text += f"- {event['summary']} at {event['start']}\n"
    else:
        text += "- None\n"
    
    return text


def generate_summary(log_file, api_key):
    """Generate AI summary of today's activities"""
    activities = read_todays_activities(log_file)
    
    if not activities:
        return "No activities logged today."
    
    activity_text = format_activities(activities)
    
    client = anthropic.Anthropic(api_key=api_key)
    
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1500,
        messages=[{
            "role": "user",
            "content": f"""Based on these activities, create a concise daily summary in Markdown:

{activity_text}

Format as:
# Daily Summary - {datetime.now().strftime('%B %d, %Y')}

## 🎯 Key Accomplishments
(3-5 bullet points of main things done)

## ⏰ Time Breakdown
(How time was spent across different activities)

## 📝 Notable Items
(Interesting patterns or important items)

Keep it concise and actionable."""
        }]
    )
    
    return message.content[0].text


def save_summary(summary):
    """Save summary to file"""
    filename = f"summary_{datetime.now().strftime('%Y-%m-%d')}.md"
    with open(filename, 'w') as f:
        f.write(summary)
    print(f"Summary saved to {filename}")
    return filename
