# Group 80 Appointment Booking Assistant

This repository is being built in small, reviewable contributions. The first
slice defines and tests the chat API boundary; persistence, availability, and
dialogue behavior will be added in later contributions.

## Setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m unittest discover -s tests -v
```

The chat API accepts a conversation ID containing 1-64 letters, digits, dots,
underscores, or hyphens, and a non-blank message of up to 1,000 characters.
The API delegates valid requests to an assistant implementation supplied by
the application.
