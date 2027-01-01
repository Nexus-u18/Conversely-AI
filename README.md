 <p align="center">
  <img src="assets/conversely-ai-logo.png" alt="Conversely AI Logo" width="650" />
</p>

<h3 align="center">Communication without barriers.</h3>

<p align="center">
  An AI-powered assistive communication platform making real-time conversations more accessible.
</p>

---

## Overview

Conversely AI is an AI-powered assistive communication platform designed to make real-time conversations more accessible for people with speech disabilities.

# Conversely AI

**Communication without barriers.**

Conversely AI is an AI-powered assistive communication platform designed to make real-time conversations more accessible for people with speech disabilities.

It enables users to participate in everyday voice calls with the assistance of an AI voice agent that converts spoken conversations into text, generates contextual response suggestions, and speaks only when the user explicitly approves a response.

The goal is simple: make communication more natural, accessible, and independent.

---

## Overview

Conversely AI uses real-time audio communication and an AI-powered voice agent to bridge communication gaps between two participants.

During an assisted call:

1. A regular participant speaks naturally.
2. The AI agent transcribes the conversation in real time.
3. The assisted participant receives the transcript and contextual response suggestions.
4. The participant selects a suggested response or types a custom one.
5. The AI generates speech from the approved response and delivers it into the call.

**Human control comes first.** The AI never independently decides to speak. Every generated response requires explicit user approval.

## Key Features

- **Real-time Voice Communication** — In-app audio calling powered by LiveKit.
- **Live Transcription** — Converts spoken conversations into readable text.
- **AI-Powered Suggestions** — Provides contextual responses to help users participate in conversations.
- **User-Controlled Voice Generation** — Converts selected or custom responses into speech only after approval.
- **Conversation Tracking** — Displays conversation progress, confirmed details, and unresolved information.
- **Privacy-Focused Architecture** — Restricts private transcripts, suggestions, and conversation data to the assisted participant.
- **Bilingual Support** — Designed for English and Hindi communication.

## Technology Stack

| Component | Technology |
|---|---|
| Mobile Application | React Native |
| Framework | Expo |
| Language | TypeScript |
| Real-time Communication | LiveKit |
| Backend API | Python, FastAPI |
| AI Voice Agent | LiveKit Agents |
| Speech-to-Text | Sarvam AI |
| Text-to-Speech | Sarvam AI |
| Primary LLM | Groq |
| Backup LLM | Google Gemini |
| Database | SQLite |

## Architecture

Conversely AI is organized into three major components:

**1. Mobile Application**

Handles authentication, user interactions, call management, audio communication, live transcripts, and response selection.

**2. Backend**

Built with FastAPI, responsible for application APIs, call coordination, LiveKit room management, participant identity, and secure agent dispatch.

**3. AI Voice Agent**

A dedicated Python service responsible for speech recognition, contextual response generation, safety checks, and speech synthesis.

The communication between these components is handled through LiveKit, backend APIs, and structured real-time events.

## Project Structure

```text
Conversely-AI/
│
├── agent/
│   ├── src/
│   │   └── conversely_agent/
│   │       ├── communication/
│   │       ├── intelligence/
│   │       ├── services/
│   │       └── main.py
│   ├── tests/
│   ├── scripts/
│   ├── .env.example
│   ├── Dockerfile
│   └── pyproject.toml
│
├── backend/
│
├── src/
│   └── app/
│
├── assets/
├── docs/
├── scripts/
│
├── app.json
├── eas.json
├── package.json
└── README.md
```

## Getting Started

### Prerequisites

- Node.js and npm
- Python 3.12
- Expo development environment
- LiveKit account and API credentials
- Required AI provider API credentials

### 1. Clone the Repository

```bash
git clone https://github.com/Nexus-u18/Conversely-AI.git

cd Conversely-AI
```

### 2. Install Mobile Dependencies

```bash
npm install
```

Start the Expo development server:

```bash
npx expo start
```

### 3. Configure the Backend

Navigate to the backend directory and configure the environment variables using the provided `.env.example` file.

Add the required application and LiveKit credentials before running the backend.

### 4. Configure the AI Agent

Navigate to the agent directory:

```bash
cd agent
```

Install dependencies:

```bash
uv sync --python 3.12
```

Create your environment file:

```powershell
Copy-Item .env.example .env
```

Configure the required credentials for LiveKit, Sarvam AI, Groq, and Gemini.

Run the agent locally:

```bash
uv run python -m conversely_agent.main dev
```

**Important:** Never commit `.env` files, API keys, access tokens, or other sensitive credentials.

## Security & Privacy

Conversely AI follows a human-controlled communication model.

- AI-generated speech requires explicit user approval.
- Private transcripts and suggestions are delivered exclusively to the assisted participant.
- Participant identities are verified through server-issued LiveKit tokens.
- Agent RPC requests are authorized and protected against duplicate requests.
- Sensitive information such as OTPs, PINs, and payment credentials is handled through safety checks.

## Development

Contributions, suggestions, and improvements are welcome.

For development guidelines and the communication architecture, refer to the documentation in the `docs/` and `agent/` directories.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.

---

<p align="center">
  **Conversely AI**
  <br />
  Communication without barriers.
</p>
