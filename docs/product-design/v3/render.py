"""Screenshot a v3 HTML page to PNG with headless Edge.

Run: python docs/product-design/v3/render.py <page.html> <out.png> [width=1440] [height=900]
Rendering is done in the system temp folder (Edge stalls writing into OneDrive),
then the PNG is copied to <out.png>. Output is 2x for sharpness.
"""
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EDGE = shutil.which("msedge") or r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def render(page: Path, out: Path, width: int = 1440, height: int = 900) -> bool:
    with tempfile.TemporaryDirectory(prefix="v3render-") as tmp:
        shot = Path(tmp) / "shot.png"
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--force-device-scale-factor=2", f"--window-size={width},{height}",
                        "--virtual-time-budget=6000", f"--user-data-dir={Path(tmp) / 'profile'}",
                        f"--screenshot={shot}", page.resolve().as_uri()],
                       check=False, capture_output=True, timeout=90)
        # the Edge launcher can return before the file is written
        for _ in range(150):
            if shot.exists() and shot.stat().st_size > 0:
                time.sleep(0.3)
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(shot, out)
                return True
            time.sleep(0.2)
    return False


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit(__doc__)
    ok = render(Path(args[0]), Path(args[1]), *(int(a) for a in args[2:4]))
    print("rendered" if ok else "FAILED", args[1])
    sys.exit(0 if ok else 1)
