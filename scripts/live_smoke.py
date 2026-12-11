from do22 import Do22, MailboxType

with Do22(language="en") as client:
    info = client.generate(MailboxType.DOMAIN)
    print(info.email)
    mailbox = client.open_mailbox(info.email)
    print(mailbox.messages())
    print(mailbox.inbox_snapshot())
    print(mailbox.delay())
    print(mailbox.delete())
