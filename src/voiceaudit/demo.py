import subprocess
import sys
from pathlib import Path

from .benchmark import benchmark
from .simulate.generator import write_fixtures


def main():
    output = Path("artifacts")
    write_fixtures(output / "fixtures")
    subprocess.run([sys.executable, "-m", "pytest", "-q"], check=True)
    benchmark(output)


if __name__ == "__main__":
    main()
