import datetime
import json
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dateutil import parser
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from openai import OpenAI

load_dotenv()

SCOPES = ["https://www.googleapis.com/auth/calendar"]

client = OpenAI(
    api_key=(os.getenv("API_KEY") or "").strip(),
    base_url="https://api.groq.com/openai/v1",
)


def call_groq(system_prompt, user_input):
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ],
        temperature=0,
    )
    return response.choices[0].message.content.strip()


def parse_deadline(deadline_str):
    if not deadline_str:
        return None
    try:
        return parser.parse(deadline_str, fuzzy=True)
    except Exception:
        return None


def parse_json_response(raw_text, fallback):
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return fallback


def get_calendar_service():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return build("calendar", "v3", credentials=creds)


def create_calendar_event(service, title, person, deadline_str):
    try:
        parsed_dt = parse_deadline(deadline_str)

        if parsed_dt:
            start_dt = parsed_dt
            end_dt = parsed_dt + datetime.timedelta(hours=1)
        else:
            start_dt = datetime.datetime.now() + datetime.timedelta(days=1)
            end_dt = start_dt + datetime.timedelta(hours=1)

        event = {
            "summary": f"{person} - {title}",
            "description": f"Action item for {person}: {title}\nDeadline: {deadline_str or 'Not provided'}",
            "start": {
                "dateTime": start_dt.isoformat(),
                "timeZone": "Asia/Kolkata",
            },
            "end": {
                "dateTime": end_dt.isoformat(),
                "timeZone": "Asia/Kolkata",
            },
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "email", "minutes": 24 * 60},
                    {"method": "popup", "minutes": 60},
                ],
            },
        }

        service.events().insert(calendarId="primary", body=event).execute()
        print(f"  Calendar event created: {person} - {title} ({start_dt})")

    except Exception as e:
        print(f"  Could not create event for {person}: {e}")


def send_email(sender, app_password, to_email, person_name, message_body):
    msg = MIMEMultipart()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = "Your action items from today's meeting"
    body = f"Hi {person_name},\n\n{message_body}\n\nBest regards,\nMeeting AI"
    msg.attach(MIMEText(body, "plain"))
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender, app_password)
            server.send_message(msg)
        print(f"  Email sent to {person_name} ({to_email})")
    except Exception as e:
        print(f"  Failed to send to {person_name}: {e}")


def get_structured_summary(meeting_notes):
    return call_groq(
        "You are a meeting assistant. Read the notes and summarize attendees, topics discussed, decisions made, and clear action items. Keep the response concise and factual.",
        meeting_notes,
    )


def extract_action_items(meeting_notes, attendees):
    attendee_list = sorted(attendees.keys())
    raw_output = call_groq(
        "Extract action items from the meeting notes. Return ONLY valid JSON. "
        "Use this exact schema: "
        '[{"person":"name from attendee list","task":"short task","deadline":"date/time text or empty string"}]. '
        "Rules: do not invent tasks, do not assign work to people not in the attendee list, use an empty list if no clear action items exist.",
        json.dumps(
            {
                "attendees": attendee_list,
                "meeting_notes": meeting_notes,
            },
            ensure_ascii=True,
        ),
    )
    items = parse_json_response(raw_output, [])
    if not isinstance(items, list):
        return [], raw_output

    cleaned_items = []
    valid_names = {name.lower(): name for name in attendee_list}
    for item in items:
        if not isinstance(item, dict):
            continue
        person = str(item.get("person", "")).strip()
        task = str(item.get("task", "")).strip()
        deadline = str(item.get("deadline", "")).strip()
        canonical_person = valid_names.get(person.lower())
        if canonical_person and task:
            cleaned_items.append(
                {
                    "person": canonical_person,
                    "task": task,
                    "deadline": deadline,
                }
            )
    return cleaned_items, raw_output


def rank_action_items(action_items):
    if not action_items:
        return [], "[]"

    raw_output = call_groq(
        "Rank the provided action items by urgency. Return ONLY valid JSON using this exact schema: "
        '[{"person":"name","task":"task","deadline":"date/time text or empty string","priority":"HIGH|MEDIUM|LOW"}]. '
        "Rules: preserve every item exactly once, do not add or remove tasks, and do not change names.",
        json.dumps(action_items, ensure_ascii=True),
    )
    ranked_items = parse_json_response(raw_output, [])
    if not isinstance(ranked_items, list):
        return [], raw_output

    cleaned_items = []
    for item in ranked_items:
        if not isinstance(item, dict):
            continue
        person = str(item.get("person", "")).strip()
        task = str(item.get("task", "")).strip()
        deadline = str(item.get("deadline", "")).strip()
        priority = str(item.get("priority", "")).strip().upper()
        if person and task and priority in {"HIGH", "MEDIUM", "LOW"}:
            cleaned_items.append(
                {
                    "person": person,
                    "task": task,
                    "deadline": deadline,
                    "priority": priority,
                }
            )
    return cleaned_items, raw_output


def build_fallback_messages(attendees, prioritized_items):
    messages = []
    for attendee in attendees:
        personal_items = [item for item in prioritized_items if item["person"] == attendee]
        if personal_items:
            lines = [
                f"- {item['task']} ({item['priority']}, deadline: {item['deadline'] or 'not specified'})"
                for item in personal_items
            ]
            message = "Here are your action items from the meeting:\n" + "\n".join(lines)
        else:
            message = "You do not have any assigned action items from this meeting."
        messages.append({"name": attendee, "message": message})
    return messages


def write_messages(attendees, prioritized_items):
    fallback_messages = build_fallback_messages(attendees, prioritized_items)
    raw_output = call_groq(
        "Write one short friendly email message per attendee. Return ONLY valid JSON using this exact schema: "
        '[{"name":"attendee name","message":"email body text"}]. '
        "Rules: include each attendee exactly once, mention only that attendee's own action items, and if they have none say so clearly.",
        json.dumps(
            {
                "attendees": list(attendees.keys()),
                "prioritized_action_items": prioritized_items,
            },
            ensure_ascii=True,
        ),
    )
    messages = parse_json_response(raw_output, fallback_messages)
    if not isinstance(messages, list):
        return fallback_messages, raw_output

    cleaned_messages = []
    attendee_names = set(attendees.keys())
    for item in messages:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        message = str(item.get("message", "")).strip()
        if name in attendee_names and message:
            cleaned_messages.append({"name": name, "message": message})

    if len(cleaned_messages) != len(attendees):
        return fallback_messages, raw_output
    return cleaned_messages, raw_output


def collect_attendees():
    print("\nEnter attendee names and emails. Type 'DONE' when finished.\n")
    attendees = {}
    while True:
        name = input("Attendee name (or DONE): ").strip()
        if name.upper() == "DONE":
            break
        if not name:
            print("Name cannot be empty.")
            continue
        email = input(f"Email for {name}: ").strip()
        attendees[name] = email
    return attendees


def collect_meeting_notes():
    print("\nPaste your meeting notes below.")
    print("Type 'END' on a new line when done.\n")
    lines = []
    while True:
        line = input()
        if line.strip().upper() == "END":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def save_output(structured, action_items_raw, priorities_raw, messages_raw):
    with open("meeting_output.txt", "w", encoding="utf-8") as f:
        f.write("=== STRUCTURED SUMMARY ===\n")
        f.write(structured + "\n\n")
        f.write("=== ACTION ITEMS ===\n")
        f.write(action_items_raw + "\n\n")
        f.write("=== PRIORITIES ===\n")
        f.write(priorities_raw + "\n\n")
        f.write("=== MESSAGES ===\n")
        f.write(messages_raw + "\n")


def main():
    if not client.api_key:
        raise ValueError("Missing API_KEY in .env")

    print("╔══════════════════════════════════════╗")
    print("║     Meeting Notes AI + Calendar      ║")
    print("╚══════════════════════════════════════╝\n")

    print("Email Setup")
    sender_email = input("Your Gmail address: ").strip()
    app_password = input("Your Gmail App Password: ").strip()

    attendees = collect_attendees()
    meeting_notes = collect_meeting_notes()

    print("\nProcessing through agents...\n")

    print("Agent 1: Reading and structuring notes...")
    structured = get_structured_summary(meeting_notes)
    print("\nAGENT 1 OUTPUT:\n", structured)

    print("\nAgent 2: Extracting action items...")
    action_items, action_items_raw = extract_action_items(meeting_notes, attendees)
    print("\nAGENT 2 OUTPUT:\n", json.dumps(action_items, indent=2))

    print("\nAgent 3: Ranking by priority...")
    prioritized_items, priorities_raw = rank_action_items(action_items)
    print("\nAGENT 3 OUTPUT:\n", json.dumps(prioritized_items, indent=2))

    print("\nAgent 4: Writing personal messages...")
    messages, messages_raw = write_messages(attendees, prioritized_items)
    print("\nAGENT 4 OUTPUT:\n", json.dumps(messages, indent=2))

    if prioritized_items:
        print("\nConnecting to Google Calendar...")
        calendar_service = get_calendar_service()
        print("Connected!\n")
        for item in prioritized_items:
            create_calendar_event(
                calendar_service,
                item["task"],
                item["person"],
                item.get("deadline", ""),
            )
    else:
        print("\nNo action items found, so no calendar events were created.")

    print("\nSending emails...\n")
    for item in messages:
        name = item["name"]
        send_email(sender_email, app_password, attendees[name], name, item["message"])

    save_output(structured, action_items_raw, priorities_raw, messages_raw)
    print("\nDone! Emails sent, calendar events created when applicable, and results saved to meeting_output.txt")


if __name__ == "__main__":
    main()

