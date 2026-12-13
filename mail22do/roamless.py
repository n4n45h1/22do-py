from __future__ import annotations

import re
import secrets
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from bs4 import BeautifulSoup
from curl_cffi import requests

from .anysolver import AnySolver, CaptchaSolution
from .client import Mail22Do
from .exceptions import APIError, HTTPError
from .mailbox import MailboxSession
from .models import MailboxType

ROAMLESS_API_URL = "https://api.roamless.com"
ROAMLESS_WEB_URL = "https://app.roamless.com"
ROAMLESS_WEB_SITE_KEY = "6LfkNSopAAAAAMiA15EROOAlGoQWvyePVZsUNg0L"
ROAMLESS_MOBILE_SITE_KEY = "6LeXryYpAAAAAEKu7addotix59ByhHqezEwGhARx"
ROAMLESS_PACKAGE_NAME = "com.roamless.roamless"
DEFAULT_SOLVER_SETTINGS: dict[str, Any] = {"routing": {"mode": "autoFastest"}}
CHROME_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
)
IOS_USER_AGENT = "Roamless/373 CFNetwork/3896.200.61 Darwin/27.2.0"

Flow = Literal["web", "ios"]


@dataclass(slots=True)
class RoamlessDevice:
    device_type: str
    device_id: str
    app_version: str
    model_name: str
    product_name: str
    os_version: str
    locale: str
    user_agent: str
    push_token: str = ""
    firebase_instance_id: str = ""
    apps_flyer_id: str = ""
    idfv: str = ""
    att: int = 2
    user_assigned_device_name: str = ""

    @classmethod
    def web(
        cls, *, locale: str = "en", user_agent: str = CHROME_USER_AGENT
    ) -> "RoamlessDevice":
        return cls(
            device_type="WEB",
            device_id=secrets.token_hex(16),
            app_version="1.0.0",
            model_name=user_agent,
            product_name="Chrome",
            os_version=user_agent,
            locale=locale,
            user_agent=user_agent,
            user_assigned_device_name="",
        )

    @classmethod
    def ios(cls, *, locale: str = "ja_JP") -> "RoamlessDevice":
        device_id = str(uuid.uuid4()).upper()
        return cls(
            device_type="APPLE",
            device_id=device_id,
            app_version="2.9.3(373)",
            model_name="iPhone14,6",
            product_name="iPhone SE (3rd generation)",
            os_version="iOS 27.2.1",
            locale=locale,
            user_agent=IOS_USER_AGENT,
            firebase_instance_id=secrets.token_hex(16).upper(),
            apps_flyer_id=f"{int(time.time() * 1000)}-{secrets.randbelow(10**10):010d}",
            idfv=device_id,
            user_assigned_device_name="iPhone",
        )

    def browser_metadata(self) -> dict[str, Any]:
        return {
            "appVersion": self.app_version,
            "deviceType": self.device_type,
            "deviceId": self.device_id,
            "deviceModelName": self.model_name,
            "deviceProductName": self.product_name,
            "userAssignedDeviceName": self.user_assigned_device_name,
            "osVersion": self.os_version,
            "pushNotificationToken": self.push_token,
            "deviceLocale": self.locale,
        }

    def ios_register_metadata(self) -> dict[str, Any]:
        return {
            "deviceType": self.device_type,
            "appsFlyerId": self.apps_flyer_id,
            "deviceLocale": self.locale,
            "osVersion": self.os_version,
            "firebaseAppInstanceId": self.firebase_instance_id,
            "trackingInfo": {"att": self.att, "idfv": self.idfv},
            "facebookEventData": {
                "advertiserTrackingEnabled": False,
                "applicationTrackingEnabled": False,
                "osVersionNumber": self.os_version.removeprefix("iOS "),
                "deviceModelName": self.product_name,
            },
        }

    def ios_login_metadata(self) -> dict[str, Any]:
        return {
            "firebaseAppInstanceId": self.firebase_instance_id,
            "deviceLocale": self.locale,
            "facebookEventData": {
                "deviceModelName": self.product_name,
                "osVersionNumber": self.os_version.removeprefix("iOS "),
                "advertiserTrackingEnabled": False,
                "applicationTrackingEnabled": False,
            },
            "deviceProductName": self.product_name,
            "trackingInfo": {"idfv": self.idfv, "att": self.att},
            "voipPushNotificationToken": "",
            "pushNotificationToken": self.push_token,
            "appVersion": self.app_version,
            "osVersion": self.os_version,
            "deviceId": self.device_id,
            "deviceType": self.device_type,
            "rootedPhone": False,
            "appsFlyerId": self.apps_flyer_id,
            "voipPushNotificationTokenType": "APNS_VOIP",
            "userAssignedDeviceName": self.user_assigned_device_name,
            "deviceModelName": self.model_name,
            "gpsCountryCode": "",
        }


@dataclass(slots=True, frozen=True)
class RoamlessTokens:
    access_token: str
    refresh_token: str
    expires_in: int
    guest: bool = False


@dataclass(slots=True, frozen=True)
class RoamlessAccountResult:
    email: str
    password: str
    verification_code: str
    tokens: RoamlessTokens
    user: dict[str, Any] = field(default_factory=dict)
    esim: dict[str, Any] = field(default_factory=dict)
    sip_credentials: dict[str, Any] = field(default_factory=dict)
    captcha: dict[str, CaptchaSolution] = field(default_factory=dict)


class RoamlessClient:
    """Minimal client for the Roamless calls captured in the HAR file."""

    def __init__(
        self,
        *,
        base_url: str = ROAMLESS_API_URL,
        device: RoamlessDevice | None = None,
        session: Any | None = None,
        timeout: float = 30,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.device = device or RoamlessDevice.web()
        self.timeout = timeout
        self.session = session or requests.Session(impersonate="chrome136")
        self.access_token = ""

    def close(self) -> None:
        close = getattr(self.session, "close", None)
        if close is not None:
            close()

    def __enter__(self) -> "RoamlessClient":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _headers(self, *, authorized: bool = False) -> dict[str, str]:
        headers = {
            "accept": "application/json",
            "content-type": "application/json",
            "user-agent": self.device.user_agent,
        }
        if self.device.device_type == "APPLE":
            version, build = self.device.app_version.split("(", 1)
            headers.update(
                {
                    "x-app-build": build.rstrip(")"),
                    "x-app-version": version,
                    "x-platform": "ios",
                }
            )
        if authorized:
            if not self.access_token:
                raise APIError("Roamless access token is not set")
            headers["authorization"] = f"Bearer {self.access_token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        authorized: bool = False,
    ) -> dict[str, Any]:
        response = self.session.request(
            method,
            f"{self.base_url}/{path.lstrip('/')}",
            params=params,
            json=json_body,
            headers=self._headers(authorized=authorized),
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            try:
                payload = response.json()
            except ValueError:
                payload = {"body": response.text[:1000]}
            message = (
                payload.get("error")
                or payload.get("message")
                or "Roamless request failed"
            )
            raise HTTPError(
                response.status_code,
                str(message),
                body=response.text[:1000],
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise APIError(
                "Roamless returned invalid JSON", status_code=response.status_code
            ) from exc
        if not isinstance(data, dict):
            raise APIError(
                "Roamless returned an unexpected JSON shape",
                status_code=response.status_code,
            )
        if data.get("status") not in {None, 0}:
            raise APIError(
                str(data.get("error") or data.get("message") or "Roamless API failed"),
                status_code=response.status_code,
                payload=data,
            )
        return data

    def check_email(self, email: str) -> None:
        self._request(
            "GET",
            "/account/v1/sign-up/check-email",
            params={"email": email.strip()},
        )

    def get_signup_attempt(self, email: str) -> dict[str, Any]:
        return self._request(
            "GET",
            "/account/v4/sign-up/get-attempt",
            params={"email": email.strip(), "attemptType": "RESEND_VERIFICATION"},
        )

    def register(
        self,
        email: str,
        password: str,
        captcha_token: str,
        *,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "identifierType": "EMAIL",
            "identifierValue": email.strip(),
            "password": password,
            "captchaAction": "register",
            "captchaToken": captcha_token,
            "deviceType": self.device.device_type,
            "deviceLocale": self.device.locale,
        }
        if self.device.device_type == "APPLE":
            body.update(self.device.ios_register_metadata())
        if extra:
            body.update(extra)
        return self._request("POST", "/account/v1/sign-up/register", json_body=body)

    def request_verification_code(self, email: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/account/v1/verification/send-verification-mail",
            json_body={
                "identifier": email.strip(),
                "identifierType": "EMAIL",
                "verificationMailType": "VERIFICATION",
            },
        )

    def verify_email(self, email: str, code: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/account/v1/verification/verify",
            json_body={
                "identifier": email.strip(),
                "identifierType": "EMAIL",
                "verificationMailType": "VERIFICATION",
                "code": code,
            },
        )

    def login(self, email: str, password: str, captcha_token: str) -> RoamlessTokens:
        body: dict[str, Any]
        if self.device.device_type == "APPLE":
            body = self.device.ios_login_metadata()
            captcha_action = "authenticateWithPassword"
        else:
            body = self.device.browser_metadata()
            body["irClickId"] = ""
            captcha_action = "login"
        body.update(
            {
                "username": email.strip(),
                "password": password,
                "captchaToken": captcha_token,
                "captchaAction": captcha_action,
            }
        )
        data = self._request("POST", "/account/v2/sign-in/login", json_body=body)
        payload = data.get("payload") or {}
        self.access_token = str(payload.get("accessToken") or "")
        return RoamlessTokens(
            access_token=self.access_token,
            refresh_token=str(payload.get("refreshToken") or ""),
            expires_in=int(payload.get("expiresIn") or 0),
            guest=bool(payload.get("guest")),
        )

    def user(self) -> dict[str, Any]:
        path = (
            "/account/v4/user"
            if self.device.device_type == "APPLE"
            else "/account/v1/user"
        )
        return self._request("GET", path, authorized=True).get("payload") or {}

    def update_user(
        self, *, first_name: str, last_name: str, country_code: str
    ) -> dict[str, Any]:
        if self.device.device_type == "APPLE":
            return self._request(
                "PUT",
                "/account/v4/user",
                json_body={
                    "countryCode": country_code,
                    "lastName": last_name,
                    "firstName": first_name,
                },
                authorized=True,
            )
        return self._request(
            "POST",
            "/account/v1/user",
            json_body={
                "firstName": first_name,
                "lastName": last_name,
                "countryCode": country_code,
            },
            authorized=True,
        )

    def assign_sim(self) -> dict[str, Any]:
        return (
            self._request(
                "POST", "/esim/profile/assign-sim", json_body={}, authorized=True
            ).get("payload")
            or {}
        )

    def esim_infos(self) -> list[dict[str, Any]]:
        path = (
            "/esim/v3/esim-infos"
            if self.device.device_type == "APPLE"
            else "/esim/v2/esim-infos"
        )
        payload = self._request("GET", path, authorized=True).get("payload")
        return payload if isinstance(payload, list) else []

    def sip_credentials(self) -> dict[str, Any]:
        return (
            self._request(
                "GET", "/account/v4/user/sip-credentials", authorized=True
            ).get("payload")
            or {}
        )


def generate_password() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    return (
        "".join(secrets.choice(alphabet) for _ in range(10))
        + str(secrets.randbelow(10))
        + "#!"
    )


def captcha_task_for(
    flow: Flow, purpose: Literal["register", "login"]
) -> dict[str, Any]:
    if flow == "web":
        return {
            "type": "ReCaptchaV3EnterpriseTokenProxyLess",
            "websiteURL": (
                f"{ROAMLESS_WEB_URL}/sign-up/second-step"
                if purpose == "register"
                else f"{ROAMLESS_WEB_URL}/sign-in"
            ),
            "websiteKey": ROAMLESS_WEB_SITE_KEY,
            "pageTitle": "Roamless",
            "pageAction": "LOGIN"
            if purpose == "register"
            else "authenticateWithPassword",
            "minScore": 0.9,
        }
    return {
        "type": "ReCaptchaMobileTokenProxyLess",
        "websiteKey": ROAMLESS_MOBILE_SITE_KEY,
        "appPackageName": ROAMLESS_PACKAGE_NAME,
        "pageAction": "register"
        if purpose == "register"
        else "authenticateWithPassword",
    }


def verification_code_from_text(*parts: str | None) -> str:
    for part in parts:
        if not part:
            continue
        text = BeautifulSoup(part, "html.parser").get_text(" ") if "<" in part else part
        match = re.search(r"\b(\d{6})\b", text)
        if match:
            return match.group(1)
    raise APIError("could not find a 6-digit verification code in the message")


def wait_for_verification_code(
    mailbox: MailboxSession,
    *,
    since: int,
    timeout: float = 300,
    interval: float = 5,
) -> str:
    messages = mailbox.wait_messages(
        timeout=timeout,
        interval=interval,
        since=since,
        subject_contains="verification",
        sender_contains="roamless",
    )
    if not messages:
        raise TimeoutError("Roamless verification mail did not arrive")
    content = mailbox.message_content(
        messages[-1].message_id, include_html=True, include_eml=True
    )
    parsed = content.parsed_eml
    return verification_code_from_text(
        content.subject,
        content.html,
        parsed.text if parsed else None,
        parsed.html if parsed else None,
    )


def create_roamless_account(
    *,
    mail_client: Mail22Do,
    solver: AnySolver,
    roamless: RoamlessClient | None = None,
    flow: Flow = "web",
    email: str | None = None,
    password: str | None = None,
    first_name: str = "User",
    last_name: str = "User",
    country_code: str = "JP",
    mail_timeout: float = 300,
    mail_interval: float = 5,
    solver_timeout: float = 180,
    solver_settings: dict[str, Any] | None = None,
    update_profile: bool = True,
    assign_sim: bool = True,
    fetch_sip_credentials: bool = True,
) -> RoamlessAccountResult:
    device = (
        roamless.device
        if roamless
        else (RoamlessDevice.ios() if flow == "ios" else RoamlessDevice.web())
    )
    client = roamless or RoamlessClient(device=device)
    mailbox = (
        mail_client.open_mailbox(email)
        if email
        else mail_client.create_mailbox(MailboxType.GMAIL)
    )
    email = mailbox.email
    password = password or generate_password()
    captcha: dict[str, CaptchaSolution] = {}
    solver_settings = solver_settings or DEFAULT_SOLVER_SETTINGS

    client.check_email(email)
    register_solution = solver.solve(
        captcha_task_for(flow, "register"),
        settings=solver_settings,
        timeout=solver_timeout,
    )
    captcha["register"] = register_solution
    if register_solution.user_agent:
        client.device.user_agent = register_solution.user_agent
    client.register(email, password, register_solution.token)

    sent_at = int(time.time()) - 30
    client.request_verification_code(email)
    code = wait_for_verification_code(
        mailbox,
        since=sent_at,
        timeout=mail_timeout,
        interval=mail_interval,
    )
    client.verify_email(email, code)

    login_solution = solver.solve(
        captcha_task_for(flow, "login"),
        settings=solver_settings,
        timeout=solver_timeout,
    )
    captcha["login"] = login_solution
    if login_solution.user_agent:
        client.device.user_agent = login_solution.user_agent
    tokens = client.login(email, password, login_solution.token)

    user = (
        client.update_user(
            first_name=first_name, last_name=last_name, country_code=country_code
        ).get("payload")
        or {}
        if update_profile
        else client.user()
    )
    esim = client.assign_sim() if assign_sim else {}
    sip = client.sip_credentials() if fetch_sip_credentials else {}
    return RoamlessAccountResult(
        email=email,
        password=password,
        verification_code=code,
        tokens=tokens,
        user=user,
        esim=esim,
        sip_credentials=sip,
        captcha=captcha,
    )
