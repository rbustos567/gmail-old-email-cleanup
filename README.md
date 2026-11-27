# Gmail Old Email Cleanup

Automated Python CLI script using the Gmail API to find and move old emails matching a subject prefix to Trash, with dry-run mode, --force execution, account verification, and configurable logging.

## Installation
1. Clone the repository:
```bash
   git clone https://github.com/rbustos567/gmail-old-email-cleanup.git
   cd gmail-old-email-cleanup
```

2. Create and activate a virtual environment
```bash
   python3 -m venv .venv
   source .venv/bin/activate
```

3. Install dependencies
```bash
   pip install --upgrade pip
   pip install google-api-python-client google-auth google-auth-httplib2 google-auth-oauthlib
```

## Configuration

1. Enable the Gmail API in Google Cloud Console
  - Create or select a project in Google Cloud Console.
  - Go to APIs & Services > Library, search for Gmail API, and enable it.

2. Configure OAuth consent and credentials
  - Configure the OAuth consent screen and ensure your target Gmail account is authorized (if in testing mode, add it under Test users; if in production, keep your client private).
  - Go to APIs & Services > Credentials > Create credentials > OAuth client ID.
  - Choose Desktop app, create the client, and download the JSON file as credentials.json in the project directory.

3. Generate token.json on a machine with a browser
  - Run the script once on a desktop/laptop machine with a browser so InstalledAppFlow can complete authentication and save token.json:
```bash
   python cleanup_old_emails.py \
   --email your_account@gmail.com \
   --subject "Top News Today" \
   --older-than 7d
```
  - If running on a headless server (such as a Raspberry Pi or Orange Pi over SSH), copy token.json securely to the target host (e.g., via scp):
```bash
   scp token.json orangepi@<host>:/home/orangepi/gmail-old-email-cleanup/token.json
```

## Usage

1. Safe preview (default without --force)
Without --force, the script verifies the account, lists matching messages, and does not move anything to Trash:
```bash
   python cleanup_old_emails.py \
   --email your_account@gmail.com \
   --token /path/to/token.json \
   --subject "Top News Today" \
   --older-than 7d
```

2. Explicit simulation (--dry-run)
```bash
   python cleanup_old_emails.py \
   --email your_account@gmail.com \
   --token /path/to/token.json \
   --subject "Top News Today" \
   --older-than 7d \
   --dry-run \
   --log-level DEBUG
```

3. Non-interactive cleanup (--force)
Moves matching emails to Trash without prompting, writing logs to console and optionally to a file:
```bash
   /path/to/gmail-old-email-cleanup/.venv/bin/python \
   /path/to/gmail-old-email-cleanup/cleanup_old_emails.py \
   --email your_account@gmail.com \
   --token /path/to/gmail-old-email-cleanup/token.json \
   --subject "Top News Today" \
   --older-than 7d \
   --force \
   --log-file /path/to/gmail-old-email-cleanup/cleanup.log
```
4. Daily scheduling with cron
Example to run once a day at 08:00:
```bash


0 8 * * * /path/to/gmail-old-email-cleanup/.venv/bin/python /path/to/gmail-old-email-cleanup/cleanup_old_emails.py --email your_account@gmail.com --token /path/to/gmail-old-email-cleanup/token.json --subject "Top News Today" --older-than 7d --force --log-file /path/to/gmail-old-email-cleanup/cleanup.log
```

## CLI Options

- **--email:** Target Gmail address to verify against the authenticated token (required).

- **--token:** Path to token.json (default: token.json).

- **--subject:** Subject prefix that matching emails must start with (required).

- **--older-than:** Minimum age in Gmail search syntax, such as 7d, 30d, 6m, or 1y (default: 1y).

- **--force:** Move matching emails to Trash without interactive confirmation.

- **--dry-run:** Simulate execution without modifying the mailbox.

- **--log-level:** Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL; default: INFO).

- **--log-file:** Optional path to write log output to a file.
