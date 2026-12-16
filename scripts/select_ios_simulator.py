from __future__ import annotations

import json
import re
import subprocess


def runtime_version(runtime: str) -> tuple[int, ...]:
    """从 CoreSimulator runtime 标识中提取可比较的 iOS 版本号。"""

    match = re.search(r"iOS-(\d+(?:-\d+)*)$", runtime)
    return tuple(int(part) for part in match.group(1).split("-")) if match else ()


result = subprocess.run(
    ["xcrun", "simctl", "list", "devices", "available", "-j"],
    check=True,
    capture_output=True,
    text=True,
)
devices_by_runtime = json.loads(result.stdout)["devices"]

candidates: list[tuple[bool, tuple[int, ...], dict[str, object]]] = []
for runtime, devices in devices_by_runtime.items():
    for device in devices:
        if "iPhone" not in str(device.get("name", "")):
            continue
        candidates.append((device.get("state") == "Booted", runtime_version(runtime), device))

if not candidates:
    raise SystemExit("No available iPhone Simulator runtime was found in Xcode")

_, version, selected = max(candidates, key=lambda item: (item[0], item[1]))
print(f"{selected['udid']}|{selected['name']}|{'.'.join(map(str, version))}")
