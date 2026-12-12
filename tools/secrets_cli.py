#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import argparse
import getpass
from pathlib import Path

from .default import (
    CONFIG_PATH,
    OWMB_ENC_MATERIAL_MARKER,
    OWMB_ENC_SECRET_MARKER,
)
from .secrets import (
    assert_no_markers,
    decrypt_text,
    encrypt_payload,
    transform_tree,
)


def cmd_encrypt_value(args: argparse.Namespace, marker: str) -> None:
    if sys.stdin.isatty():
        value = getpass.getpass("Value: ").encode("utf-8")
    else:
        value = sys.stdin.buffer.read()
    print(encrypt_payload(value, marker, config_path=CONFIG_PATH, wrap=args.wrap))


def cmd_decrypt_value(args: argparse.Namespace) -> None:
    text = args.value if args.value is not None else sys.stdin.read()
    print(decrypt_text(text, config_path=CONFIG_PATH), end="")


def add_transform_subcommand(
    sub,
    name: str,
    *,
    direction: str,
    secrets: bool,
    materials: bool,
    help_text: str,
) -> None:
    p = sub.add_parser(name, help=help_text, description=help_text)
    p.add_argument(
        "paths", nargs="+", type=Path, help="files/directories to modify in place"
    )
    p.add_argument(
        "--wrap",
        type=int,
        default=0,
        metavar="N",
        help="ciphertext line width for encryption (0: one line); JSON is escaped",
    )
    p.set_defaults(
        func=lambda args: transform_tree(
            args.paths,
            direction=direction,
            include_secrets=secrets,
            include_materials=materials,
            config_path=CONFIG_PATH,
            wrap=args.wrap,
        )
    )


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description="Encrypt/decrypt OWMB secret markers using external master keys",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Editing formats (ordinary generation rejects plaintext markers):\n"
            "  OWMB_PLAIN_SECRET_V1{password} -> OWMB_ENC_SECRET_V1{ciphertext}\n"
            "  OWMB_PLAIN_MATERIAL_V1{private-key} -> OWMB_ENC_MATERIAL_V1{ciphertext}\n"
            "  In JSON, put the entire marker in a JSON string.\n"
            "  Plain markers trim surrounding whitespace and cannot contain '}'.\n"
            "  For arbitrary values use encrypt or encrypt-material via stdin.\n\n"
            "Examples (run from repository root):\n"
            "  python3 -m tools.secrets encrypt-all config.json materials/\n"
            "  python3 -m tools.secrets decrypt-marked-all config.json materials/\n"
            "  umask 077\n"
            "  python3 -m tools.secrets decrypt < client.conf > /private/client.conf\n\n"
            "Tree commands modify files in place; decrypt removes wrappers,\n"
            "decrypt-marked keeps plaintext wrappers for re-encryption.\n"
            "Use tree commands for JSON files, not raw stdin text substitution.\n"
            "Decrypt requires existing master keys; encrypt may create missing keys.\n"
            "Never publish decrypted files or commit plaintext editing markers."
        ),
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser(
        "encrypt",
        help="read ordinary secret from stdin/TTY and print OWMB_ENC_SECRET_V1 marker",
    )
    p.add_argument(
        "--wrap",
        type=int,
        default=0,
        metavar="N",
        help="ciphertext line width (0: one line); escape newlines when pasting into JSON",
    )
    p.set_defaults(func=lambda args: cmd_encrypt_value(args, OWMB_ENC_SECRET_MARKER))

    p = sub.add_parser(
        "encrypt-material",
        help="read key material from stdin and print OWMB_ENC_MATERIAL_V1 marker",
    )
    p.add_argument(
        "--wrap",
        type=int,
        default=0,
        metavar="N",
        help="ciphertext line width (0: one line); escape newlines when pasting into JSON",
    )
    p.set_defaults(func=lambda args: cmd_encrypt_value(args, OWMB_ENC_MATERIAL_MARKER))

    p = sub.add_parser(
        "decrypt",
        help="decrypt raw text from argument/stdin without modifying input files",
    )
    p.add_argument("value", nargs="?")
    p.set_defaults(func=cmd_decrypt_value)

    add_transform_subcommand(
        sub,
        "encrypt-secrets",
        direction="encrypt",
        secrets=True,
        materials=False,
        help_text="OWMB_PLAIN_SECRET_V1 -> OWMB_ENC_SECRET_V1",
    )
    add_transform_subcommand(
        sub,
        "decrypt-secrets",
        direction="decrypt",
        secrets=True,
        materials=False,
        help_text="decrypt secret markers and remove OWMB marker wrappers",
    )
    add_transform_subcommand(
        sub,
        "encrypt-materials",
        direction="encrypt",
        secrets=False,
        materials=True,
        help_text="OWMB_PLAIN_MATERIAL_V1 -> OWMB_ENC_MATERIAL_V1",
    )
    add_transform_subcommand(
        sub,
        "decrypt-materials",
        direction="decrypt",
        secrets=False,
        materials=True,
        help_text="decrypt material markers and remove OWMB marker wrappers",
    )
    add_transform_subcommand(
        sub,
        "encrypt-all",
        direction="encrypt",
        secrets=True,
        materials=True,
        help_text="encrypt all plaintext OWMB markers",
    )
    add_transform_subcommand(
        sub,
        "decrypt-all",
        direction="decrypt",
        secrets=True,
        materials=True,
        help_text="decrypt all OWMB markers and remove OWMB marker wrappers",
    )
    add_transform_subcommand(
        sub,
        "decrypt-marked-secrets",
        direction="decrypt-marked",
        secrets=True,
        materials=False,
        help_text="OWMB_ENC_SECRET_V1 -> OWMB_PLAIN_SECRET_V1",
    )
    add_transform_subcommand(
        sub,
        "decrypt-marked-materials",
        direction="decrypt-marked",
        secrets=False,
        materials=True,
        help_text="OWMB_ENC_MATERIAL_V1 -> OWMB_PLAIN_MATERIAL_V1",
    )
    add_transform_subcommand(
        sub,
        "decrypt-marked-all",
        direction="decrypt-marked",
        secrets=True,
        materials=True,
        help_text="decrypt encrypted OWMB markers into plaintext OWMB markers",
    )

    p = sub.add_parser(
        "assert-no-markers",
        help="fail if any marker remains; does not detect unmarked plaintext secrets",
    )
    p.add_argument("paths", nargs="+", type=Path)
    p.set_defaults(func=lambda args: assert_no_markers(args.paths))

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
