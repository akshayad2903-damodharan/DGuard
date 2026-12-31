"""Generate the paired company demonstration locally."""
from pathlib import Path
from dguard.dashboard.company import generate

if __name__ == "__main__":
    generate(Path("data/company"))
