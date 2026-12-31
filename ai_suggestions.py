#!/usr/bin/env python3
"""Optional terminal helper. No account credentials pass through the ClarityWise web server."""
import argparse
import getpass
import http.client
import json
import os
import re
import subprocess
import sys
import warnings
from pathlib import Path

PROVIDERS = {
    "openai": ("OPENAI_API_KEY", "gpt-5-mini", "api.openai.com", "/v1/responses"),
    "anthropic": ("ANTHROPIC_API_KEY", "claude-sonnet-4-6", "api.anthropic.com", "/v1/messages"),
}


def prepare(prompt):
    header, _, raw = prompt.strip().partition("\n")
    if (
        not header.startswith("Review these sentences for clarity and concision.")
        or len(header) > 700
    ):
        raise ValueError("Use Copy prompt in ClarityWise first.")
    try:
        rows = json.loads(raw)
    except ValueError:
        raise ValueError("Copy the complete ClarityWise prompt again.") from None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 25:
        raise ValueError("Choose 1 to 25 sentences in ClarityWise.")
    mapping = {}
    batch = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != {"id", "text"}
            or not all(isinstance(v, str) and v.strip() for v in row.values())
            or row["id"] in mapping.values()
        ):
            raise ValueError("Invalid sentence data. Copy the prompt again.")
        key = str(len(mapping) + 1)
        mapping[key] = row["id"]
        batch.append({"id": key, "text": row["text"]})
    return header + "\n" + json.dumps(batch, ensure_ascii=False, indent=2), mapping


def generate(provider, model, key, prompt):
    _, _, host, path = PROVIDERS[provider]
    headers = {"Content-Type": "application/json"}
    body = {"model": model}
    if provider == "openai":
        headers["Authorization"] = "Bearer " + key
        body.update(input=prompt, store=False, max_output_tokens=8192)
    else:
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        body.update(messages=[{"role": "user", "content": prompt}], max_tokens=8192)
    conn = http.client.HTTPSConnection(host, timeout=120)
    try:
        conn.request("POST", path, json.dumps(body).encode(), headers)
        response = conn.getresponse()
        if response.status != 200:
            hint = {
                401: "Check your developer API key.",
                403: "Check API access for this model.",
                404: "Check the model ID.",
                429: "Check your quota, billing or rate limit.",
            }
            raise ValueError(
                f"HTTP {response.status}. "
                + hint.get(response.status, "Check your model and API billing.")
            )
        data = json.loads(response.read())
    except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
        raise ValueError(
            "Request failed. Check your connection and API settings. No automatic retry."
        ) from None
    finally:
        conn.close()
    if provider == "openai":
        if data.get("status") != "completed":
            raise ValueError("OpenAI did not complete the request. Try fewer sentences.")
        return "".join(
            part["text"]
            for item in data["output"]
            if item["type"] == "message"
            for part in item["content"]
            if part["type"] == "output_text"
        )
    if data.get("stop_reason") != "end_turn":
        raise ValueError("Claude did not complete the request. Try fewer sentences.")
    return "".join(block["text"] for block in data["content"] if block["type"] == "text")


def restore_ids(answer, mapping):
    try:
        rows = json.loads(
            re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", answer.strip(), flags=re.I)
        )
    except ValueError:
        raise ValueError("The model did not return JSON. Try a smaller batch.") from None
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array from the model.")
    remaining = mapping.copy()
    result = []
    for item in rows:
        if (
            not isinstance(item, dict)
            or str(item.get("id")) not in remaining
            or not isinstance(item.get("revision"), str)
            or not item["revision"].strip()
            or not isinstance(item.get("reason", ""), str)
        ):
            raise ValueError("Invalid response or repeated sentence ID. Try a smaller batch.")
        result.append(
            dict(
                id=remaining.pop(str(item["id"])),
                revision=item["revision"],
                reason=item.get("reason", ""),
            )
        )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("provider", choices=PROVIDERS)
    p.add_argument("--model", help="Override the provider model ID.")
    p.add_argument(
        "--file",
        type=Path,
        help="Read a saved prompt instead of the Mac clipboard. Print JSON to standard output.",
    )
    args = p.parse_args()
    if not sys.stdin.isatty():
        raise ValueError("Run this helper interactively in a terminal.")
    if args.file:
        prompt = args.file.read_text(encoding="utf-8")
    else:
        if sys.platform != "darwin":
            raise ValueError("Use --file prompt.txt outside macOS.")
        prompt = subprocess.check_output(["pbpaste"]).decode("utf-8")
    outgoing, mapping = prepare(prompt)
    env, default, host, _ = PROVIDERS[args.provider]
    model = args.model or default
    # Escape terminal controls in previews, including copied text.
    preview = "".join(c if c.isprintable() or c == "\n" else repr(c)[1:-1] for c in outgoing)
    print(preview, file=sys.stderr)
    print(
        f"Send {len(mapping)} sentence(s) to {host} using {model}? API charges may apply. [y/N] ",
        end="",
        file=sys.stderr,
        flush=True,
    )
    if input().strip().lower() not in ("y", "yes"):
        print("Cancelled. Nothing sent.", file=sys.stderr)
        return
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        key = os.environ.get(env) or getpass.getpass(env + " (hidden): ").strip()
    if not key or not key.isascii() or not key.isprintable():
        raise ValueError("Enter a valid developer API key.")
    results = restore_ids(generate(args.provider, model, key, outgoing), mapping)
    if not results:
        print("No changes suggested. Nothing to import.", file=sys.stderr)
        return
    output = json.dumps(results, ensure_ascii=False, indent=2)
    if args.file:
        print(output)
    else:
        subprocess.run(["pbcopy"], input=output.encode("utf-8"), check=True)
        print(
            f"Copied {len(results)} suggestions. Paste them into ClarityWise and choose Import suggestions.",
            file=sys.stderr,
        )


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        sys.exit("Cancelled. Use an interactive terminal with hidden key input.")
    except (
        ValueError,
        OSError,
        subprocess.SubprocessError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        sys.exit(
            str(exc)
            if type(exc) is ValueError
            else "Check your prompt file, clipboard or API response."
        )
