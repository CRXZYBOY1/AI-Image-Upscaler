"""Read ONNX metadata without installing onnxruntime.

Parses just enough of the protobuf wire format to report, for each model:
producer, graph name, input/output tensor names+shapes, op-type histogram and
initializer total size. Enough to identify an architecture and its I/O
contract without pulling in the onnx package.

Usage: python tools/onnx_meta.py <file-or-dir> [...]
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

WIRE_VARINT, WIRE_64, WIRE_LEN, WIRE_32 = 0, 1, 2, 5


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = 0
    val = 0
    while True:
        b = buf[i]
        i += 1
        val |= (b & 0x7F) << shift
        if not b & 0x80:
            return val, i
        shift += 7


def fields(buf: bytes):
    """Yield (field_number, wire_type, payload_bytes_or_int)."""
    i = 0
    n = len(buf)
    while i < n:
        key, i = _varint(buf, i)
        fn, wt = key >> 3, key & 7
        if wt == WIRE_VARINT:
            val, i = _varint(buf, i)
            yield fn, wt, val
        elif wt == WIRE_LEN:
            ln, i = _varint(buf, i)
            yield fn, wt, buf[i:i + ln]
            i += ln
        elif wt == WIRE_64:
            yield fn, wt, buf[i:i + 8]
            i += 8
        elif wt == WIRE_32:
            yield fn, wt, buf[i:i + 4]
            i += 4
        else:
            raise ValueError(f"bad wire type {wt} at {i}")


def _str(v) -> str:
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)


def _dims(value_info: bytes) -> tuple[str, list]:
    """ValueInfoProto -> (name, [dims]) where dims may hold '?' for symbolic."""
    name = "?"
    dims: list = []
    for fn, wt, val in fields(value_info):
        if fn == 1 and wt == WIRE_LEN:
            name = _str(val)
        elif fn == 2 and wt == WIRE_LEN:  # TypeProto
            for f2, w2, v2 in fields(val):
                if f2 == 1 and w2 == WIRE_LEN:  # tensor_type
                    for f3, w3, v3 in fields(v2):
                        if f3 == 2 and w3 == WIRE_LEN:  # shape -> dims
                            shape = []
                            for f4, w4, v4 in fields(v3):
                                if f4 == 1 and w4 == WIRE_LEN:  # dim
                                    got = "?"
                                    for f5, w5, v5 in fields(v4):
                                        if f5 == 1 and w5 == WIRE_VARINT:
                                            got = v5
                                        elif f5 == 2 and w5 == WIRE_LEN:
                                            got = _str(v5)
                                        if got != "?":
                                            break
                                    shape.append(got)
                            dims = shape
    return name, dims


def inspect(path: Path) -> dict:
    buf = path.read_bytes()
    out = {
        "file": path.name,
        "bytes": len(buf),
        "producer": "",
        "producer_version": "",
        "graph": "",
        "inputs": [],
        "outputs": [],
        "ops": Counter(),
        "init_bytes": 0,
        "init_count": 0,
        "nodes": 0,
    }
    for fn, wt, val in fields(buf):
        if fn == 2 and wt == WIRE_LEN:
            out["producer"] = _str(val)
        elif fn == 3 and wt == WIRE_LEN:
            out["producer_version"] = _str(val)
        elif fn == 7 and wt == WIRE_LEN:  # GraphProto (field 8 is opset_import)
            for f2, w2, v2 in fields(val):
                if f2 == 1 and w2 == WIRE_LEN:  # NodeProto
                    out["nodes"] += 1
                    for f3, w3, v3 in fields(v2):
                        if f3 == 4 and w3 == WIRE_LEN:
                            out["ops"][_str(v3)] += 1
                elif f2 == 2 and w2 == WIRE_LEN:
                    out["graph"] = _str(v2)
                elif f2 == 5 and w2 == WIRE_LEN:  # initializer (TensorProto)
                    out["init_count"] += 1
                    for f3, w3, v3 in fields(v2):
                        if f3 == 9 and w3 == WIRE_LEN:  # raw_data
                            out["init_bytes"] += len(v3)
                elif f2 == 11 and w2 == WIRE_LEN:
                    out["inputs"].append(_dims(v2))
                elif f2 == 12 and w2 == WIRE_LEN:
                    out["outputs"].append(_dims(v2))
    return out


def show(path: Path) -> None:
    m = inspect(path)
    mb = m["bytes"] / 1048576
    print(f"\n=== {m['file']}  ({mb:.1f} MB)")
    print(f"    producer : {m['producer']} {m['producer_version']}")
    print(f"    graph    : {m['graph']}")
    print(f"    nodes    : {m['nodes']}   params: {m['init_count']} tensors / "
          f"{m['init_bytes'] / 1048576:.1f} MB")
    for label, io in (("in ", m["inputs"]), ("out", m["outputs"])):
        for name, dims in io:
            print(f"    {label}      : {name} {dims}")
    top = ", ".join(f"{op}x{n}" for op, n in m["ops"].most_common(10))
    print(f"    ops      : {top}")


def main() -> int:
    targets: list[Path] = []
    for arg in sys.argv[1:]:
        p = Path(arg)
        targets.extend(sorted(p.rglob("*.onnx")) if p.is_dir() else [p])
    if not targets:
        print(__doc__)
        return 1
    for t in targets:
        try:
            show(t)
        except Exception as e:  # a broken file should not stop the sweep
            print(f"\n=== {t.name}\n    PARSE FAILED: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
