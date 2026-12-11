from do22 import Do22

ADDRESS = "name@linshiyou.com"

with Do22(language="en") as client:
    mailbox = client.open_mailbox(ADDRESS)
    for summary in mailbox.messages():
        print(summary.timestamp, summary.sender, summary.subject)
