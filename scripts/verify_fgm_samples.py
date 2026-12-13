#!/usr/bin/env python3
"""Check that every added sound sample in a built ROM reads back its exact bytes.

usage: python scripts/verify_fgm_samples.py [ssb64asm_extra.z64]

Run from the repo root after a build (it reads the generated src/FGM.asm and the
.aifc files it names). For each add_sound / add_sound_advanced call, in order, it
follows the sample's wavetable entry (raw-data offset + size) in the ROM and compares
those bytes with the .aifc's sample data. This covers smashremix_extra/audio/fgm_dedup.py,
which points duplicate samples at one shared copy, and any layout change that would
leave a wavetable pointing at the wrong data (the game would play noise, not crash).
Exits 1 on any mismatch.
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from smashremix_extra.audio.fgm_dedup import CALL, sample_bytes  # noqa: E402

ENTRY_STRIDE = 0xA8  # predictors_extended entries (FGM.asm write_sounds)
RAW_SAMPLE_DATA_PTR = 0x3D754  # FGM.asm: read32 RAW_SAMPLE_DATA, ..., 0x3D754
# Each entry's wavetable: 0, 0, raw offset, raw size, 0x570 (FGM.asm write_sounds)
ENTRY = re.compile(rb"\x00{8}(....)(....)\x00\x00\x05\x70", re.S)


def main():
    rom_path = sys.argv[1] if len(sys.argv) > 1 else "ssb64asm_extra.z64"
    rom = open(rom_path, "rb").read()

    names = []
    for line in open("src/FGM.asm", encoding="utf-8"):
        m = CALL.match(line)
        if m:
            args = [a.strip() for a in m.group(2).split(",")]
            names.append(args[0] if m.group(1) == "add_sound" else args[1])
    if not names:
        sys.exit("no add_sound calls in src/FGM.asm: run character_appender.py first")
    expected = [sample_bytes(os.path.join("src", n + ".aifc")) for n in names]

    # The entry table: the first run of matches ENTRY_STRIDE apart, one per sample.
    hits = {m.start() for m in ENTRY.finditer(rom)}
    table = next((p for p in sorted(hits)
                  if all(p + k * ENTRY_STRIDE in hits for k in range(len(names)))), None)
    if table is None:
        sys.exit("wavetable entries not found: FGM.asm's layout changed, update this script")
    entries = [struct.unpack(">II", rom[table + k * ENTRY_STRIDE + 8:table + k * ENTRY_STRIDE + 16])
               for k in range(len(names))]

    # RAW_SAMPLE_DATA: the sample data base the game reads (FGM.asm: read32 ... 0x3D754).
    # Take it from the ROM, never infer it from where a sample was found: that would
    # hide an error that shifts every offset by the same amount.
    raw = int.from_bytes(rom[RAW_SAMPLE_DATA_PTR:RAW_SAMPLE_DATA_PTR + 4], "big")

    bad = [(k + 1, names[k]) for k, (off, size) in enumerate(entries)
           if rom[raw + off:raw + off + size] != expected[k]]
    shared = len(entries) - len({off for off, _ in entries})
    for num, name in bad[:20]:
        print(f"MISMATCH: sample {num} {name}")
    print(f"{len(names) - len(bad)} of {len(names)} samples read back exactly "
          f"({shared} share another sample's data)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
