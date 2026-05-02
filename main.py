from datetime import datetime
import os
import json
import base64
import sys
from email.mime.text import MIMEText

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
SCHEDULE_FILE = "scheduled_emails.json"


def get_gmail_service():
    creds = None

    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(
            "credentials.json",
            SCOPES
        )
        creds = flow.run_local_server(port=0)

        with open("token.json", "w", encoding="utf-8") as token:
            token.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def load_email_input(file_path="email_input.txt"):
    with open(file_path, "r", encoding="utf-8") as f:
        text = f.read()

    lines = text.splitlines()

    to = ""
    subject = ""
    send_at = ""
    body_lines = []
    is_body = False

    for line in lines:
        if line.startswith("TO:"):
            to = line.replace("TO:", "").strip()
        elif line.startswith("SUBJECT:"):
            subject = line.replace("SUBJECT:", "").strip()
        elif line.startswith("SEND_AT:"):
            send_at = line.replace("SEND_AT:", "").strip()
        elif line.startswith("本文:"):
            is_body = True
        elif is_body:
            body_lines.append(line)

    body = "\n".join(body_lines).strip()

    if not to:
        raise ValueError("TO が設定されていません。")
    if not subject:
        raise ValueError("SUBJECT が設定されていません。")
    if not send_at:
        raise ValueError("SEND_AT が設定されていません。")
    if not body:
        raise ValueError("本文が設定されていません。")

    return to, subject, send_at, body


def create_message(to, subject, body):
    message = MIMEText(body, "plain", "utf-8")
    message["to"] = to
    message["subject"] = subject

    raw_message = base64.urlsafe_b64encode(
        message.as_bytes()
    ).decode("utf-8")

    return {"raw": raw_message}


def create_draft(service, to, subject, body):
    message = create_message(to, subject, body)

    draft = service.users().drafts().create(
        userId="me",
        body={"message": message}
    ).execute()

    return draft


def save_schedule(draft_id, to, subject, send_at):
    data = []

    if os.path.exists(SCHEDULE_FILE):
        with open(SCHEDULE_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
            if content:
                data = json.loads(content)

    data.append({
        "draft_id": draft_id,
        "to": to,
        "subject": subject,
        "send_at": send_at,
        "status": "scheduled"
    })

    with open(SCHEDULE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def send_draft(service, draft_id):
    sent = service.users().drafts().send(
        userId="me",
        body={"id": draft_id}
    ).execute()

    return sent
def send_due_emails():
    if not os.path.exists(SCHEDULE_FILE):
        print("予約データがありません。")
        return

    with open(SCHEDULE_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    service = get_gmail_service()
    now = datetime.now()

    updated = False

    for item in data:
        if item["status"] != "scheduled":
            continue

        send_time = datetime.strptime(item["send_at"], "%Y-%m-%d %H:%M")

        if now >= send_time:
            print(f"送信中: {item['subject']}")

            try:
                send_draft(service, item["draft_id"])
                item["status"] = "sent"
                updated = True
                print("送信完了")
            except Exception as e:
                print(f"送信エラー: {e}")

    if updated:
        with open(SCHEDULE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
def main():
    if len(sys.argv) > 1 and sys.argv[1] == "send":
        print("予約メール送信処理を開始...")
        send_due_emails()
        return

    print("メール内容を読み込み中...")

    to, subject, send_at, body = load_email_input()

    print("Gmail下書きを作成中...")

    service = get_gmail_service()
    draft = create_draft(service, to, subject, body)

    draft_id = draft.get("id")

    print("予約リストに保存中...")

    save_schedule(draft_id, to, subject, send_at)

    print("完了しました！")
    print("Gmailに下書きを作成しました。")
    print("予約リストに保存しました。")
    print(f"送信予定日時: {send_at}")
    print(f"Draft ID: {draft_id}")


if __name__ == "__main__":
    main()