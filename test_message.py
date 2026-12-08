#!/usr/bin/env python3
import argparse
import math

from bot import answer_question


def parse_position(value: str):
    try:
        lat, lon = value.split(",")
        lat, lon = float(lat.strip()), float(lon.strip())
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "--position must be in 'latitude,longitude' format (e.g. 49.4432,1.0993)"
        ) from exc

    if (
        not math.isfinite(lat)
        or not math.isfinite(lon)
        or not (-90 <= lat <= 90)
        or not (-180 <= lon <= 180)
    ):
        raise argparse.ArgumentTypeError(
            "--position must contain a latitude between -90 and 90 "
            "and a longitude between -180 and 180"
        )
    return lat, lon


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Tests a Meshtastic message by calling the bot logic directly, "
            "without sending it over the radio network."
        )
    )
    parser.add_argument(
        "message",
        help='Message to test, e.g.: "/search latest Raspberry Pi 5 model"',
    )
    parser.add_argument(
        "--position",
        type=parse_position,
        help=(
            "Optional: position in 'latitude,longitude' format "
            "(latitude -90..90, longitude -180..180)"
        ),
    )
    args = parser.parse_args()

    print(f"Message: {args.message}")
    if args.position is not None:
        print(f"Position: {args.position[0]}, {args.position[1]}")

    answers = answer_question(args.message, args.position)
    print("\nBot response:\n")

    for index, chunk in enumerate(answers, start=1):
        print(f"--- Part {index}/{len(answers)} ---")
        print(chunk)
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
