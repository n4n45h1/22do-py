from mail22do import Mail22Do, MailboxType

with Mail22Do(language="en") as client:
    mailbox = client.create_mailbox(MailboxType.DOMAIN)
    print(f"Temporary address: {mailbox.email}")

    messages = mailbox.wait_messages(timeout=300, interval=5, subject_contains="verify")
    if not messages:
        print("No matching message arrived")
        raise SystemExit(1)

    message = mailbox.message_content(messages[0].message_id)
    print(message.subject)
    print(message.parsed_eml.text if message.parsed_eml else "")
