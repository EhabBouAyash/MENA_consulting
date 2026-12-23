"""Email companies in companies.csv that have an address, a message, and contacted=no.

Sends through Gmail's SMTP server, from ehab@bayesrow.com when that address is set up
as "Send mail as" on the Gmail account. Marks contacted=yes only after a send succeeds.
"""
import smtplib
import ssl
import sys
import time
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
from pathlib import Path

from config import COMPANIES_PATH, ENV_PATH, load_env
from export import read_rows, write_rows
from notes import clean_email

PAUSE_SECONDS = 8
FROM_NAME = "Ehab Bou Ayash"
DEFAULT_FROM = "ehab@bayesrow.com"


def setting(name, default=""):
    import os

    return os.environ.get(name, default).strip()


def ready(row):
    """Why this row should be skipped, or empty if it can be emailed."""
    if (row.get("contacted") or "").strip().lower() in {"yes", "y", "true", "1"}:
        return "already contacted"
    if (row.get("fit_measure") or "").strip().lower() == "low":
        return "low fit"
    if not clean_email(row.get("email")):
        return "no email"
    if not (row.get("outreach_message") or "").strip():
        return "no message"
    return ""


def subject_for(row):
    company = (row.get("company_name") or "").strip() or "your team"
    return f"A small pilot for {company}"


def build_message(row, mail_from):
    message = EmailMessage()
    message["From"] = formataddr((FROM_NAME, mail_from))
    message["To"] = clean_email(row.get("email"))
    message["Subject"] = subject_for(row)
    message["Reply-To"] = mail_from
    message.set_content(row["outreach_message"].strip() + "\n")
    return message


def send_one(smtp, message):
    smtp.send_message(message)


def connect():
    load_env()
    host = setting("SMTP_HOST", "smtp.gmail.com")
    port = int(setting("SMTP_PORT", "587") or "587")
    user = setting("SMTP_USER")
    password = setting("SMTP_PASSWORD")
    mail_from = setting("MAIL_FROM", DEFAULT_FROM) or DEFAULT_FROM
    if not user or not password:
        raise SystemExit(
            "Add these lines to overlay/.env, save, and run again:\n"
            "  SMTP_USER=your Gmail address\n"
            "  SMTP_PASSWORD=the 16-character Google app password\n"
            "  MAIL_FROM=ehab@bayesrow.com\n"
            "SMTP_USER must be the real Gmail address, not ehab@bayesrow.com."
        )
    if "@" not in parseaddr(mail_from)[1]:
        raise SystemExit("MAIL_FROM in overlay/.env is not an email address.")
    smtp = smtplib.SMTP(host, port, timeout=30)
    smtp.ehlo()
    smtp.starttls(context=ssl.create_default_context())
    smtp.ehlo()
    smtp.login(user, password)
    return smtp, mail_from


def plan(rows):
    send, skip = [], []
    for index, row in enumerate(rows):
        reason = ready(row)
        if reason:
            skip.append((row, reason))
        else:
            send.append(index)
    return send, skip


def main(argv):
    path = COMPANIES_PATH
    rows = read_rows(path)
    if not rows:
        print(f"No companies in {path.name}.")
        return 0
    send, skip = plan(rows)
    print(f"{len(send)} to email, {len(skip)} skipped.")
    for row, reason in skip:
        print(f"  skip  {row.get('company_name') or '(no name)'}: {reason}")
    for index in send:
        row = rows[index]
        print(f"  send  {row['company_name']}  <{clean_email(row.get('email'))}>")
    if not send:
        return 0
    if "--yes" not in argv:
        try:
            answer = input("Type send to email these companies, or anything else to cancel: ").strip().lower()
        except EOFError:
            answer = ""
        if answer != "send":
            print("Cancelled. Nothing was sent.")
            return 0

    smtp, mail_from = connect()
    sent = 0
    try:
        for position, index in enumerate(send):
            row = rows[index]
            address = clean_email(row.get("email"))
            try:
                send_one(smtp, build_message(row, mail_from))
            except smtplib.SMTPException as err:
                print(f"Stopped at {row['company_name']} <{address}>: {err}")
                print("Companies already sent are marked contacted. The rest were left unchanged.")
                return 1
            row["contacted"] = "yes"
            write_rows(path, rows)
            sent += 1
            print(f"Sent to {row['company_name']} and marked contacted.")
            if position < len(send) - 1:
                time.sleep(PAUSE_SECONDS)
    finally:
        try:
            smtp.quit()
        except smtplib.SMTPException:
            pass
    print(f"Done. {sent} emailed. Replies are yours to follow up.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
