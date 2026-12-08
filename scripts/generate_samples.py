"""Write the fictional demo agreements (real DOCX with OOXML comments/tracked changes, text PDF, scanned PDF) to sample_documents/."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.utils.sample_docs import ALL_SAMPLES, TEST_PAIR  # noqa: E402

out = ROOT / "sample_documents"
out.mkdir(exist_ok=True)
for name, fn in {**ALL_SAMPLES, **TEST_PAIR}.items():
    (out / name).parent.mkdir(exist_ok=True)
    (out / name).write_bytes(fn())
    print("wrote", out / name)
