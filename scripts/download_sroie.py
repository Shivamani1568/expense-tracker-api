"""Download N SROIE receipts into data/sroie/. Usage: python scripts/download_sroie.py --count 50"""
import argparse
import urllib.error
import urllib.request
from pathlib import Path

COMMIT = "27be4271b251c256f695acbade9a801bffe85994"
BASE = f"https://raw.githubusercontent.com/zzzDavid/ICDAR-2019-SROIE/{COMMIT}/data"
FILES = {"img": "jpg", "key": "json", "box": "csv"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--out", default="data/sroie")
    parser.add_argument("--no-images", action="store_true",
                        help="skip the .jpg files (training only needs text + answers)")
    args = parser.parse_args()

    out = Path(args.out)
    for i in range(args.count):
        receipt_id = f"{i:03d}"
        for folder, ext in FILES.items():
            if folder == "img" and args.no_images:
                continue
            target = out / folder / f"{receipt_id}.{ext}"
            if target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                urllib.request.urlretrieve(f"{BASE}/{folder}/{receipt_id}.{ext}", target)
            except urllib.error.HTTPError:
                print(f"\nmissing on server: {folder}/{receipt_id}.{ext}")
        print(f"downloaded {receipt_id}", end="\r")
    print(f"\nDone: {args.count} receipts in {out}/")


if __name__ == "__main__":
    main()
