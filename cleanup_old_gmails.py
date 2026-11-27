import argparse
import logging
import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
logger = logging.getLogger("gmail_cleanup")


def setup_logging(log_level: str, log_file: str | None = None) -> None:
    """Configure console and optional file logging."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logger.setLevel(level)
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if log_file:
        log_dir = os.path.dirname(os.path.abspath(log_file))
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)


def get_gmail_service(token_path: str, credentials_path: str = "credentials.json"):
    """Build an authorized Gmail API client using an existing token or OAuth flow."""
    creds = None
    if os.path.exists(token_path):
        logger.debug("Loading OAuth token from '%s'", token_path)
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            logger.info("Refreshing expired OAuth token")
            creds.refresh(Request())
            with open(token_path, "w", encoding="utf-8") as token_file:
                token_file.write(creds.to_json())
        elif os.path.exists(credentials_path):
            logger.info("Starting OAuth local server flow using '%s'", credentials_path)
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
            creds = flow.run_local_server(port=0)
            with open(token_path, "w", encoding="utf-8") as token_file:
                token_file.write(creds.to_json())
            logger.info("Saved new OAuth token to '%s'", token_path)
        else:
            logger.error(
                "Neither token '%s' nor credentials '%s' was found",
                token_path,
                credentials_path,
            )
            raise FileNotFoundError(
                f"Neither '{token_path}' nor '{credentials_path}' was found. "
                "Generate or copy the token file before running the script."
            )

    return build("gmail", "v1", credentials=creds)


def find_matching_emails(
    service,
    subject_prefix: str,
    older_than: str,
    case_sensitive: bool = False,
):
    """Find messages matching age and subject prefix criteria (excluding Trash)."""
    user_id = "me"
    query_parts = ["-in:trash"]
    if older_than:
        query_parts.append(f"older_than:{older_than}")
    if subject_prefix:
        query_parts.append(f'subject:"{subject_prefix}"')

    query = " ".join(query_parts)
    logger.debug("Executing Gmail search query: %s", query)

    candidate_ids = []
    page_token = None

    while True:
        response = (
            service.users()
            .messages()
            .list(userId=user_id, q=query, maxResults=500, pageToken=page_token)
            .execute()
        )
        page_messages = response.get("messages", [])
        candidate_ids.extend(msg["id"] for msg in page_messages)
        logger.debug(
            "Fetched %d candidate IDs (total so far: %d)",
            len(page_messages),
            len(candidate_ids),
        )

        page_token = response.get("nextPageToken")
        if not page_token:
            break

    matched_emails = []
    prefix_cmp = subject_prefix if case_sensitive else subject_prefix.lower()

    for msg_id in candidate_ids:
        message = (
            service.users()
            .messages()
            .get(
                userId=user_id,
                id=msg_id,
                format="metadata",
                metadataHeaders=["From", "Subject", "Date"],
            )
            .execute()
        )
        headers = {
            header["name"]: header["value"]
            for header in message.get("payload", {}).get("headers", [])
        }
        subject = headers.get("Subject", "")
        subject_cmp = subject if case_sensitive else subject.lower()

        if not subject_prefix or subject_cmp.startswith(prefix_cmp):
            matched_emails.append(
                {
                    "id": msg_id,
                    "date": headers.get("Date", ""),
                    "sender": headers.get("From", ""),
                    "subject": subject,
                }
            )
        else:
            logger.debug("Skipped message %s with subject: %r", msg_id, subject)

    return matched_emails


def run_cleanup(
    target_email: str,
    token_path: str,
    subject_prefix: str,
    older_than: str,
    force: bool = False,
    dry_run: bool = False,
):
    """Validate target account and move matching old emails to Trash when --force is set."""
    service = get_gmail_service(token_path=token_path)

    profile = service.users().getProfile(userId="me").execute()
    authenticated_email = profile.get("emailAddress", "")

    if target_email and authenticated_email.lower() != target_email.lower():
        logger.error(
            "Account mismatch: token '%s' belongs to '%s', expected '%s'",
            token_path,
            authenticated_email,
            target_email,
        )
        raise ValueError(
            f"Token '{token_path}' belongs to '{authenticated_email}', "
            f"but target email was '{target_email}'. Aborting for safety."
        )

    logger.info("Verified account: %s", authenticated_email)
    matches = find_matching_emails(
        service=service,
        subject_prefix=subject_prefix,
        older_than=older_than,
    )

    if not matches:
        logger.info(
            'No emails found (older_than=%s) with subject starting with "%s".',
            older_than,
            subject_prefix,
        )
        return

    logger.info("Matching emails found: %d", len(matches))
    for item in matches[:20]:
        logger.info("Candidate: [%s] %s | %s", item["date"], item["sender"], item["subject"])
    if len(matches) > 20:
        logger.info("... and %d more matching emails.", len(matches) - 20)

    if dry_run or not force:
        reason = "--dry-run is set" if dry_run else "--force was not provided"
        logger.info(
            "Simulation only (%s): %d emails were not moved to Trash.",
            reason,
            len(matches),
        )
        return

    moved_count = 0
    for item in matches:
        service.users().messages().trash(userId="me", id=item["id"]).execute()
        moved_count += 1
        logger.debug("Moved message %s to Trash", item["id"])

    logger.info(
        "Done: %d/%d emails moved to Trash for %s.",
        moved_count,
        len(matches),
        authenticated_email,
    )


def parse_args():
    parser = argparse.ArgumentParser(
        description="Clean up old Gmail messages filtered by subject prefix."
    )
    parser.add_argument(
        "--email",
        required=True,
        help="Target Gmail address to verify against the OAuth token.",
    )
    parser.add_argument(
        "--token",
        default="token.json",
        help="Path to the OAuth token JSON file (default: token.json).",
    )
    parser.add_argument(
        "--subject",
        required=True,
        help="Subject prefix that matching emails must start with.",
    )
    parser.add_argument(
        "--older-than",
        default="1y",
        help="Minimum email age in Gmail query format, e.g. 30d, 6m, 1y (default: 1y).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Actually move matching emails to Trash without interactive confirmation.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview matching emails without moving them to Trash.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        help="Logging verbosity level (default: INFO).",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        help="Optional log file path in addition to stderr/console output.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    setup_logging(log_level=args.log_level, log_file=args.log_file)
    try:
        run_cleanup(
            target_email=args.email,
            token_path=args.token,
            subject_prefix=args.subject,
            older_than=args.older_than,
            force=args.force,
            dry_run=args.dry_run,
        )
    except Exception:
        logger.exception("Cleanup failed with an unhandled error.")
        raise
