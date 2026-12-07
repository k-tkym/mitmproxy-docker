#!/usr/bin/env python3
"""Extract HTTP messages from a mitmproxy flow dump."""

import argparse
import copy
import sys
from pathlib import Path
from typing import Optional


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert a mitmproxy flow dump into request/response .raw files."
    )
    parser.add_argument(
        "input",
        nargs="?",
        type=Path,
        default=Path("flows"),
        help="mitmproxy flow dump or HAR file (default: flows)",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("raw_flows"),
        help="directory for extracted files (default: raw_flows)",
    )
    parser.add_argument(
        "--raw-bodies",
        action="store_true",
        help="preserve Content-Encoding instead of decoding bodies for readability",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite existing flow_NNN.raw files",
    )
    return parser


def extract_flows(
    input_file: Path,
    output_dir: Path,
    *,
    decode_bodies: bool = True,
    force: bool = False,
) -> tuple[int, int]:
    from mitmproxy import exceptions, http, io
    from mitmproxy.net.http import http1

    if not input_file.is_file():
        raise FileNotFoundError(f"input flow dump not found: {input_file}")

    output_dir.mkdir(parents=True, exist_ok=True)
    extracted = 0
    skipped = 0

    try:
        with input_file.open("rb") as source:
            for flow in io.FlowReader(source).stream():
                if not isinstance(flow, http.HTTPFlow):
                    skipped += 1
                    continue

                request = copy.deepcopy(flow.request)
                if decode_bodies:
                    request.decode(strict=False)
                raw = http1.assemble_request(request)

                if flow.response is not None:
                    response = copy.deepcopy(flow.response)
                    if decode_bodies:
                        response.decode(strict=False)
                    raw += b"\r\n\r\n" + http1.assemble_response(response)

                extracted += 1
                output_file = output_dir / f"flow_{extracted:03d}.raw"
                mode = "wb" if force else "xb"
                with output_file.open(mode) as destination:
                    destination.write(raw)
    except exceptions.FlowReadException as exc:
        raise ValueError(f"unable to read {input_file}: {exc}") from exc

    return extracted, skipped


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        extracted, skipped = extract_flows(
            args.input,
            args.output_dir,
            decode_bodies=not args.raw_bodies,
            force=args.force,
        )
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.split(".", 1)[0] == "mitmproxy":
            parser.exit(
                1,
                "error: mitmproxy is not installed; run this script with "
                "the mitmproxy Docker image as documented in README.md\n",
            )
        raise
    except FileExistsError as exc:
        parser.exit(
            1,
            f"error: refusing to overwrite {exc.filename}; "
            "use --force to replace existing files\n",
        )
    except (FileNotFoundError, IsADirectoryError, OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")

    print(
        f"Extracted {extracted} HTTP flows into {args.output_dir}"
        f" (skipped {skipped} non-HTTP flows)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
