from mail22do import Mail22Do, MailboxType

with Mail22Do(language="en") as client:
    info = client.generate(MailboxType.DOMAIN)
    print(info.email)
    mailbox = client.open_mailbox(info.email)
    print(mailbox.messages())
    print(mailbox.inbox_snapshot())
    print(mailbox.delay())
    print(mailbox.delete())
