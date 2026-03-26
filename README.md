# 🤖 Meeting Agents AI

An intelligent multi-agent system that converts meeting notes into **actionable tasks**, schedules them in **Google Calendar**, and sends **personalized emails** to attendees.

---

## 🚀 Features

* 🧠 **Multi-Agent Workflow**

  * Agent 1: Summarizes meeting notes
  * Agent 2: Extracts action items
  * Agent 3: Assigns priorities
  * Agent 4: Generates personalized messages

* 📅 **Google Calendar Integration**

  * Automatically creates events
  * Supports date & time parsing
  * Adds reminders

* 📨 **Automated Email Sending**

  * Sends task-specific emails to each attendee

* 🔐 **Secure API Handling**

  * Uses `.env` for API keys
  * OAuth authentication for Google Calendar

---

## 🛠 Tech Stack

* **Python 3**
* **Groq API (LLaMA 3.3 70B)**
* **Google Calendar API**
* **SMTP (Gmail)**
* **python-dotenv**
* **dateutil**

---

## 📂 Project Structure

```
agenticai/
│── meeting_agents.py
│── credentials.json       # (DO NOT SHARE)
│── token.json             # (AUTO GENERATED)
│── .env                   # (API KEYS)
│── .gitignore
│── meeting_output.txt
│── venv/
```

---

## ⚙️ Setup Instructions

### 1️⃣ Clone the repository

```
git clone https://github.com/your-username/meeting-agents-ai.git
cd meeting-agents-ai
```

---

### 2️⃣ Create virtual environment

```
python -m venv venv
venv\Scripts\activate   # Windows
```

---

### 3️⃣ Install dependencies

```
pip install -r requirements.txt
```

---

### 4️⃣ Setup environment variables

Create a `.env` file:

```
API_KEY=your_groq_api_key_here
```

---

### 5️⃣ Google Calendar Setup

1. Go to Google Cloud Console
2. Enable **Google Calendar API**
3. Download `credentials.json`
4. Place it in the project root

---

### 6️⃣ Run the project

```
python meeting_agents.py
```

---

## 🧠 How It Works

1. User inputs:

   * Email credentials
   * Attendee details
   * Meeting notes

2. AI Agents process:

   * Extract structured data
   * Identify tasks & deadlines
   * Assign priorities

3. System:

   * 📅 Creates calendar events
   * 📨 Sends emails
   * 📝 Saves output to file

---

## 📸 Example Output

```
📅 Sajeer — Fix login bug
🕖 7:00 PM – 8:00 PM
📆 27 March 2026
```

---

## 🔒 Security Notes

⚠️ Never commit these files:

* `.env`
* `token.json`
* `credentials.json`

---

## 🧩 Future Improvements

* ⏱ Smart scheduling (avoid conflicts)
* 🧠 JSON-based structured outputs
* 🎙 Voice input support
* 🖥 Desktop UI (Tauri / Electron)
* ☁️ Deploy as SaaS

---

## 👨‍💻 Author

**Syro**

---

## ⭐ If you like this project

Give it a ⭐ on GitHub and share it!
