
from app.graph_client import MicrosoftGraphClient


def main():
    print("Starting EmailOps...")
    print("Connecting to Microsoft Outlook...")

    graph_client = MicrosoftGraphClient()
    emails = graph_client.get_latest_emails(limit=5)

    print("\nSuccessfully connected to Outlook.")
    print(f"Retrieved {len(emails)} emails.\n")

    for index, email in enumerate(emails, start=1):
        subject = email.get("subject") or "(No subject)"
        print(f"{index}. {subject}")


if __name__ == "__main__":
    main()
