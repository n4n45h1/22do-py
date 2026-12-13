from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict

from mail22do import AnySolver, Mail22Do, create_roamless_account


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create and activate a Roamless account using 22.do Gmail + AnySolver"
    )
    parser.add_argument("--flow", choices=["web", "ios"], default="web")
    parser.add_argument("--email", help="Existing 22.do-readable Gmail-style mailbox")
    parser.add_argument("--password", help="Account password; generated when omitted")
    parser.add_argument("--first-name", default="User")
    parser.add_argument("--last-name", default="User")
    parser.add_argument("--country-code", default="JP")
    parser.add_argument("--mail-timeout", type=float, default=300)
    parser.add_argument("--mail-interval", type=float, default=5)
    parser.add_argument("--solver-timeout", type=float, default=180)
    parser.add_argument(
        "--solver-mode",
        choices=["autoCheapest", "autoFastest", "autoMostReliable"],
        default="autoFastest",
    )
    parser.add_argument("--skip-profile", action="store_true")
    parser.add_argument("--skip-esim", action="store_true")
    parser.add_argument("--skip-sip", action="store_true")
    parser.add_argument(
        "--redact",
        action="store_true",
        help="Mask account, token, activation and SIP secrets in the JSON output",
    )
    args = parser.parse_args()

    api_key = os.environ.get("ANYSOLVER") or os.environ.get("ANYSOLVER_API_KEY")
    if not api_key:
        raise SystemExit("Set ANYSOLVER or ANYSOLVER_API_KEY")

    with Mail22Do(language="en") as mail, AnySolver(api_key) as solver:
        result = create_roamless_account(
            mail_client=mail,
            solver=solver,
            flow=args.flow,
            email=args.email,
            password=args.password,
            first_name=args.first_name,
            last_name=args.last_name,
            country_code=args.country_code,
            mail_timeout=args.mail_timeout,
            mail_interval=args.mail_interval,
            solver_timeout=args.solver_timeout,
            solver_settings={"routing": {"mode": args.solver_mode}},
            update_profile=not args.skip_profile,
            assign_sim=not args.skip_esim,
            fetch_sip_credentials=not args.skip_sip,
        )

    output = asdict(result)
    output["captcha"] = {
        name: {
            "task_id": solution.task_id,
            "provider": solution.provider,
            "cost": solution.cost,
            "user_agent": solution.user_agent,
        }
        for name, solution in result.captcha.items()
    }
    if args.redact:
        output["password"] = "***"
        output["tokens"]["access_token"] = "***"
        output["tokens"]["refresh_token"] = "***"
        if "activationCode" in output.get("esim", {}):
            output["esim"]["activationCode"] = "***"
        if "password" in output.get("sip_credentials", {}):
            output["sip_credentials"]["password"] = "***"
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
