"""包导入冒烟测试。"""

import reqpilot


def test_reqpilot_importable() -> None:
    assert reqpilot is not None
