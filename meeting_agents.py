import os
import json
import smtplib
import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from openai import OpenAI
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from dateutil import parser
from dotenv import load_dotenv

load_dotenv()

SCOPES = ["https://www.googleapis.com/auth/calendar"]

client = OpenAI(
    api_key=os.getenv("API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)

def call_groq(system_prompt, user_input):
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_input}
        ]
    )
    return response.choices[0].message.content

def parse_deadline(deadline_str):
    try:
        return parser.parse(deadline_str, fuzzy=True)
    except:
        return None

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
            "summary": f"{person} — {title}",
            "description": f"Action item for {person}: {title}\nDeadline: {deadline_str}",
            "start": {
                "dateTime": start_dt.isoformat(),
                "timeZone": "Asia/Kolkata"
            },
            "end": {
                "dateTime": end_dt.isoformat(),
                "timeZone": "Asia/Kolkata"
            },
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "email", "minutes": 24 * 60},
                    {"method": "popup", "minutes": 60}
                ]
            }
        }

        service.events().insert(calendarId="primary", body=event).execute()

        print(f"  📅 Calendar event created: {person} — {title} ({start_dt})")

    except Exception as e:
        print(f"  ⚠️  Could not create event for {person}: {e}")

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
        print(f"  ✅ Email sent to {person_name} ({to_email})")
    except Exception as e:
        print(f"  ❌ Failed to send to {person_name}: {e}")

# --- Start ---
print("╔══════════════════════════════════════╗")
print("║     Meeting Notes AI + Calendar      ║")
print("╚══════════════════════════════════════╝\n")

print("📧 Email Setup")
sender_email = input("Your Gmail address: ").strip()
app_password  = input("Your Gmail App Password: ").strip()

print("\nEnter attendee names and emails. Type 'DONE' when finished.\n")
attendees = {}
while True:
    name = input("Attendee name (or DONE): ").strip()
    if name.upper() == "DONE":
        break
    email = input(f"Email for {name}: ").strip()
    attendees[name] = email

print("\nPaste your meeting notes below.")
print("Type 'END' on a new line when done.\n")
lines = []
while True:
    line = input()
    if line.strip().upper() == "END":
        break
    lines.append(line)

meeting_notes = "\n".join(lines)
print("\n⏳ Processing through agents...\n")

# --- Agent 1: Reader ---
print("🔍 Agent 1: Reading and structuring notes...")
structured = call_groq(
    "You are a meeting assistant. Read the notes and summarize: attendees, topics discussed, and decisions made.",
    meeting_notes
)
print("\nAGENT 1 OUTPUT:\n", structured)

# --- Agent 2: Extractor ---
print("\n📋 Agent 2: Extracting action items...")
action_items = call_groq(
    "Extract all action items from this text. For each item return exactly in this format:\n"
    "PERSON: <name>\nTASK: <task>\nDEADLINE: <exact date and time like '27 March 2026 7:00 PM'>\n---",
    structured
)
print("\nAGENT 2 OUTPUT:\n", action_items)

# --- Agent 3: Priority Ranker ---
print("\n🚦 Agent 3: Ranking by priority...")
priorities = call_groq(
    "Rank these action items from most to least urgent. Label each as HIGH, MEDIUM, or LOW priority. Keep the same format.",
    action_items
)
print("\nAGENT 3 OUTPUT:\n", priorities)

# --- Agent 4: Message Writer ---
print("\n💬 Agent 4: Writing personal messages...")
attendee_list = ", ".join(attendees.keys())
messages_raw = call_groq(
    f"Write a short friendly email message for each of these people: {attendee_list}. "
    f"Include only their own action items and priority. "
    f"Format each section exactly like this:\nNAME: <name>\nMESSAGE: <message>\n---",
    priorities
)
print("\nAGENT 4 OUTPUT:\n", messages_raw)

# --- Google Calendar ---
print("\n📅 Connecting to Google Calendar...")
calendar_service = get_calendar_service()
print("✅ Connected!\n")

sections = priorities.split("---")
for section in sections:
    section = section.strip()
    if "PERSON:" in section and "TASK:" in section:
        try:
            lines_s  = section.split("\n")
            person   = next((l.replace("PERSON:", "").strip() for l in lines_s if l.startswith("PERSON:")), None)
            task     = next((l.replace("TASK:", "").strip() for l in lines_s if l.startswith("TASK:")), None)
            deadline = next((l.replace("DEADLINE:", "").strip() for l in lines_s if l.startswith("DEADLINE:")), "next week")
            if person and task:
                create_calendar_event(calendar_service, task, person, deadline)
        except Exception as e:
            print(f"  ⚠️  Skipping event: {e}")

# --- Send Emails ---
print("\n📨 Sending emails...\n")
email_sections = messages_raw.split("---")
for section in email_sections:
    section = section.strip()
    if "NAME:" in section and "MESSAGE:" in section:
        try:
            lines_s  = section.split("\n")
            name     = next((l.replace("NAME:", "").strip() for l in lines_s if l.startswith("NAME:")), None)
            message  = next((l.replace("MESSAGE:", "").strip() for l in lines_s if l.startswith("MESSAGE:")), None)
            matched  = next((k for k in attendees if k.lower() in name.lower()), None)
            if matched:
                send_email(sender_email, app_password, attendees[matched], matched, message)
            else:
                print(f"  ⚠️  No email found for {name}, skipping.")
        except Exception as e:
            print(f"  ⚠️  Could not parse section: {e}")

# --- Save to file ---
with open("meeting_output.txt", "w") as f:
    f.write("=== STRUCTURED SUMMARY ===\n")
    f.write(structured + "\n\n")
    f.write("=== ACTION ITEMS ===\n")
    f.write(action_items + "\n\n")
    f.write("=== PRIORITIES ===\n")
    f.write(priorities + "\n\n")
    f.write("=== MESSAGES ===\n")
    f.write(messages_raw + "\n")

print("\n✅ Done! Emails sent, calendar events created, results saved to meeting_output.txt")