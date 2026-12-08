"""Download the official Census ACS PUMS files used by solve.py and verify checksums."""
import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "data"
BASE = "https://www2.census.gov/programs-surveys/acs/data/pums/{y}/1-Year/{f}"
FILES = [(y, f) for y in (2024, 2023) for f in ("csv_ptx.zip", "csv_htx.zip")]
DOCS = [
    "https://www2.census.gov/programs-surveys/acs/tech_docs/pums/data_dict/PUMS_Data_Dictionary_2024.txt",
    "https://www2.census.gov/programs-surveys/acs/tech_docs/pums/data_dict/PUMS_Data_Dictionary_2023.txt",
    "https://www2.census.gov/programs-surveys/acs/tech_docs/pums/accuracy/2024AccuracyPUMS.pdf",
]
# SHA-256 published on the competition Overview page (2024 files)
SHA256 = {
    (2024, "csv_ptx.zip"): "42ad7127988234d7dd30c23df8ada371b2135b5db912d2e634a6f901477afe63",
    (2024, "csv_htx.zip"): "59274006389de6f8d6ee5f6e2eb48f7f1ccd4d3c9f730df857be641d5ef65b94",
}


def fetch(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        print("downloading", url)
        urllib.request.urlretrieve(url, dest)


def main() -> None:
    for y, f in FILES:
        dest = ROOT / str(y) / f
        fetch(BASE.format(y=y, f=f), dest)
        want = SHA256.get((y, f))
        if want:
            got = hashlib.sha256(dest.read_bytes()).hexdigest()
            assert got == want, f"checksum mismatch for {dest}: {got}"
            print("checksum OK", dest)
    for url in DOCS:
        fetch(url, ROOT / "docs" / url.rsplit("/", 1)[1])


if __name__ == "__main__":
    main()
