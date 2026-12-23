"""MediaPipe nạp Matplotlib chỉ để vẽ minh họa, phần FocusCam không dùng.

Bỏ nó thì bản cài nhẹ hơn và không phải dựng bộ đệm phông ở mỗi lần mở.
"""

import sys
from types import ModuleType

for name in ("matplotlib", "matplotlib.pyplot"):
    sys.modules[name] = ModuleType(name)
sys.modules["matplotlib"].pyplot = sys.modules["matplotlib.pyplot"]  # type: ignore[attr-defined]
