from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "lab" / "devices"
POST = ROOT / "lab" / "scenarios" / "post-change"
INVENTORY = ROOT / "inventory" / "lab.yml"
RULES = ROOT / "rules" / "baseline.yml"
STANDARDS = ROOT / "rules" / "software_standards.yml"


def lab_text(device: str, filename: str, root: Path = LAB) -> str:
    return (root / device / filename).read_text(encoding="utf-8")


@pytest.fixture
def lab_text_fn():
    return lab_text
