from pathlib import Path

import dguard


def test_import_uses_local_package():
    root = Path(__file__).resolve().parents[1]
    assert Path(dguard.__file__).resolve() == root / "src" / "dguard" / "__init__.py"
