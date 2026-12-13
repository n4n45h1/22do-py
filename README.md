# 22do-py

[22.do](https://22.do) のブラウザ内部 API を使う非公式 Python ラッパーです。公開されている公式 API (`/api/v2`) は使いません。

Python 3.10 以上。Cloudflare 対策として `curl_cffi` の Chrome フィンガープリントを利用します。

## インストール

```sh
python -m pip install .
```

## クイックスタート

```python
from mail22do import Mail22Do, MailboxType

with Mail22Do(language="ja") as client:
    mailbox = client.create_mailbox(MailboxType.DOMAIN)
    print(mailbox.email)

    messages = mailbox.wait_messages(timeout=300, interval=5)
    if messages:
        message = mailbox.message_content(messages[0].message_id)
        print(message.subject)
        print(message.parsed_eml.text)
```

既存・カスタムアドレスを開く場合:

```python
with Mail22Do(language="en") as client:
    mailbox = client.open_mailbox("name@linshiyou.com")
    for message in mailbox.messages():
        print(message.timestamp, message.sender, message.subject)
```

生成できる種類:

```python
client.create_mailbox(MailboxType.RANDOM)  # /action/mailbox/create
client.create_mailbox(MailboxType.GMAIL)  # /action/mailbox/gmail
client.create_mailbox(MailboxType.MICROSOFT)  # /action/mailbox/microsoft
client.create_mailbox(MailboxType.DOMAIN)  # /action/mailbox/domain
```

## Roamless 自動登録

HAR で確認した Roamless の新規登録・メール認証・ログイン・プロフィール更新・eSIM/SIP 取得を自動化する例です。22.do の `MailboxType.GMAIL` と [AnySolver](https://anysolver.com) の reCAPTCHA Enterprise 解決を使います。

```sh
export ANYSOLVER='your-anysolver-key'
python scripts/roamless_signup.py --flow web --redact
```

通常の JSON 出力にはアカウントパスワード、ログイントークン、eSIM 有効化コード、SIP パスワードが含まれます。`--redact` はログやCI向けにそれらを伏せます。

```python
from mail22do import AnySolver, Mail22Do, create_roamless_account

with Mail22Do(language="en") as mail, AnySolver("key") as solver:
    account = create_roamless_account(
        mail_client=mail,
        solver=solver,
        flow="web",  # iOS HAR の完全再現ではなく、AnySolver 対応の Web Enterprise 経路
    )
    print(account.email, account.esim.get("iccid"))
```

`flow="ios"` は HAR の iOS メタデータとモバイル reCAPTCHA キーを使いますが、AnySolver の mobile task は現状 Android のみ対応なので未保証です。`web` は登録時 `LOGIN`、ログイン時 `authenticateWithPassword` の action を使います。

## 内部エンドポイント対応表

| 内部 API | メソッド |
|---|---|
| `POST /action/mailbox/create` | `client.generate_random()` |
| `POST /action/mailbox/gmail` | `client.generate_gmail()` |
| `POST /action/mailbox/microsoft` | `client.generate_microsoft()` |
| `POST /action/mailbox/domain` | `client.generate_domain()` |
| `POST /action/mailbox/login` | `client.login(email)` |
| `POST /action/mailbox/account` | `client.account(email)` |
| `POST /action/mailbox/change` | `client.change(email)` / `mailbox.change()` |
| `POST /action/mailbox/delay` | `client.delay(email)` / `mailbox.delay()` |
| `POST /action/mailbox/delete` | `client.delete(email)` / `mailbox.delete()` |
| `POST /action/mailbox/applyToken` | `client.apply_token(email)` / `mailbox.token()` |
| `POST /action/mailbox/message` | `client.list_messages(email)` / `mailbox.messages()` |
| `POST /action/mailbox/deleteMessage` | `client.delete_message(id)` |
| `POST /action/mailbox/download` | `client.download_eml(view_id)` |
| `GET /{lang}/inbox/` | `client.inbox_snapshot(email)` |
| `GET /{lang}/content/{id}` | `client.content(id)` |
| `GET /view/{viewId}` | `client.view_html(view_id)` |

未対応の内部 action が増えた場合は `client.post_action("actionName", payload)` でそのまま叩けます。

## メッセージ取得

`mailbox.messages(lastime=0)` は現在保存されている一覧を返します。`lastime` は内部 API の仕様どおり「その時刻より新しい」メッセージだけを返します。

```python
summary = mailbox.wait_messages(
    timeout=180,
    interval=5,
    subject_contains="verification",
)[0]

content = mailbox.message_content(
    summary.message_id,
    include_html=True,
    include_eml=True,
)

print(content.subject)
print(content.view_url)
print(content.html)  # /view/{viewId} の HTML
print(content.raw_eml)  # RFC822 の生バイト
print(content.parsed_eml.text)
print(content.parsed_eml.attachments)
```

## 注意

- 22.do と Cognition/Devin/このリポジトリは無関係です。内部 API は予告なく変わる可能性があります。
- サイトの表示と同じ範囲で、利用を許可された受信メールのみを扱ってください。
- `delete()` と `delete_message()` は取り消せません。`delete_message()` は現状、存在しない ID でも成功を返すことがあります。
- ポーリング間隔は必要以上に短くしないでください。

## 開発

```sh
python -m pip install -e '.[dev]'
python -m ruff check .
python -m ruff format --check .
python -m pytest
```

実サイトを叩く最小確認は `scripts/live_smoke.py` にあります。

## ライセンス

MIT License. See [LICENSE](LICENSE).
