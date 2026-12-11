from mail22do import Mail22Do

ADDRESS = "name@linshiyou.com"

with Mail22Do(language="en") as client:
    mailbox = client.open_mailbox(ADDRESS)
    for summary in mailbox.messages():
        print(summary.timestamp, summary.sender, summary.subject)
