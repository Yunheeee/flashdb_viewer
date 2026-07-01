# -*- coding: utf-8 -*-
"""
FlashDB KVDB Parser - Parse armink/FlashDB KVDB binary files

Usage:
    python flashdb_parser.py <directory>           # Parse all db.fdb.* files
    python flashdb_parser.py <file>                 # Parse single file
    python flashdb_parser.py <directory> --hex      # Show hex values
    python flashdb_parser.py <directory> --json     # JSON output
"""

from __future__ import print_function
import os
import sys
import struct
import json
import argparse
import glob

PY2 = sys.version_info[0] == 2

# Magic bytes
SECTOR_MAGIC = b"FDB0"
KV_MAGIC = b"KV00"

# Status values
SECTOR_STORE_EMPTY = 0x7F
SECTOR_STORE_USING = 0x3F
SECTOR_STORE_FULL = 0x1F
SECTOR_DIRTY_FALSE = 0x7F
SECTOR_DIRTY_TRUE = 0x3F
KV_STATUS_WRITTEN = 0x3F
KV_STATUS_DELETED = 0x1F

# Header sizes
SECTOR_HDR_SIZE = 16
KV_HDR_SIZE = 24


def byte_val(data, offset):
    """Get integer value of a byte from data (works in both Python 2 and 3)."""
    b = data[offset]
    if isinstance(b, int):
        return b
    return ord(b)


def decode_sector_store_status(status_byte):
    if status_byte == 0xFF:
        return "UNUSED"
    elif status_byte == SECTOR_STORE_EMPTY:
        return "EMPTY"
    elif status_byte == SECTOR_STORE_USING:
        return "USING"
    elif status_byte == SECTOR_STORE_FULL:
        return "FULL"
    else:
        return "UNKNOWN(0x%02X)" % status_byte


def decode_sector_dirty_status(status_byte):
    if status_byte == 0xFF:
        return "UNUSED"
    elif status_byte == SECTOR_DIRTY_FALSE:
        return "CLEAN"
    elif status_byte == SECTOR_DIRTY_TRUE:
        return "DIRTY"
    else:
        return "UNKNOWN(0x%02X)" % status_byte


def decode_kv_status(status_byte):
    if status_byte == 0xFF:
        return "UNUSED"
    elif status_byte == KV_STATUS_WRITTEN:
        return "WRITTEN"
    elif status_byte == KV_STATUS_DELETED:
        return "DELETED"
    elif status_byte == 0x0F:
        return "PRE_DELETE"
    elif status_byte == 0x07:
        return "PRE_WRITE"
    else:
        return "UNKNOWN(0x%02X)" % status_byte


def bytes_to_int_list(raw):
    """Convert bytes/str to list of ints."""
    if PY2:
        return [ord(b) for b in raw]
    return list(raw)


def try_decode_value(raw):
    """Try to decode value as string, fall back to hex."""
    int_list = bytes_to_int_list(raw)

    if len(int_list) == 0:
        return "(empty)"

    # Try UTF-8 decode
    try:
        if PY2:
            text = raw.decode("utf-8").rstrip("\x00")
            # In Python 2, check if characters are printable by checking ord values
            printable_count = sum(1 for c in text if (32 <= ord(c) <= 126) or c in "\t\n\r")
        else:
            text = raw.decode("utf-8").rstrip("\x00")
            printable_count = sum(1 for c in text if c.isprintable() or c in "\t\n\r")
        if len(text) > 0 and printable_count / len(text) > 0.8:
            return text
    except (UnicodeDecodeError, ZeroDivisionError):
        pass

    # Try as array of uint32 (little-endian)
    if len(int_list) % 4 == 0 and len(int_list) >= 4:
        count = len(int_list) // 4
        values = struct.unpack("<%dI" % count, raw)
        if all(v < 0x100000000 for v in values):
            return "[" + ", ".join("0x%X" % v for v in values) + "]"

    # Fall back to hex
    hex_str = " ".join("%02X" % b for b in int_list[:64])
    if len(int_list) > 64:
        hex_str += "..."
    return hex_str


def parse_sector(data, filename):
    """Parse a single sector from raw bytes (bytearray)."""
    if len(data) < SECTOR_HDR_SIZE:
        raise ValueError("File too small: %d bytes" % len(data))

    # Parse sector header
    store_status_byte = byte_val(data, 0)
    dirty_status_byte = byte_val(data, 1)
    magic = bytes(data[4:8])
    combined = struct.unpack_from("<I", bytes(data[8:12]), 0)[0]

    if magic != SECTOR_MAGIC:
        raise ValueError("Invalid sector magic: %r (expected %r)" % (magic, SECTOR_MAGIC))

    sector = {
        "filename": filename,
        "file_size": len(data),
        "store_status": decode_sector_store_status(store_status_byte),
        "dirty_status": decode_sector_dirty_status(dirty_status_byte),
        "combined": combined if combined != 0xFFFFFFFF else -1,
        "kv_entries": [],
    }

    # Parse KV entries
    offset = SECTOR_HDR_SIZE
    while offset + KV_HDR_SIZE <= len(data):
        # Check KV magic
        magic = bytes(data[offset + 4: offset + 8])
        if magic != KV_MAGIC:
            break

        status_byte = byte_val(data, offset)
        total_len = struct.unpack_from("<I", bytes(data[offset + 8: offset + 12]), 0)[0]
        crc32 = struct.unpack_from("<I", bytes(data[offset + 12: offset + 16]), 0)[0]
        name_len = byte_val(data, offset + 16)
        value_len = struct.unpack_from("<I", bytes(data[offset + 20: offset + 24]), 0)[0]

        # Sanity checks
        if total_len == 0 or total_len > len(data) or name_len == 0 or name_len > 64:
            break

        if offset + total_len > len(data):
            break

        # Extract name
        name_start = offset + KV_HDR_SIZE
        name = bytes(data[name_start: name_start + name_len]).decode("ascii", errors="replace")

        # Extract value
        value_start = name_start + name_len
        value_raw = bytes(data[value_start: value_start + value_len])

        entry = {
            "offset": offset,
            "status": decode_kv_status(status_byte),
            "name": name,
            "value_raw": value_raw,
            "value_len": value_len,
            "total_len": total_len,
            "crc32": crc32,
        }
        sector["kv_entries"].append(entry)

        # Move to next entry
        offset += total_len

    return sector


def get_value_str(entry):
    return try_decode_value(entry["value_raw"])


def get_value_hex(entry):
    int_list = bytes_to_int_list(entry["value_raw"])
    return " ".join("%02X" % b for b in int_list)


def print_sector(sector, show_hex=False):
    """Pretty-print a sector's contents."""
    print("  +---------------------------------------------------")
    print("  | File: %s" % sector["filename"])
    print("  | Size: %d bytes (%d KB)" % (sector["file_size"], sector["file_size"] // 1024))
    print("  | Sector Status: %s | Dirty: %s" % (sector["store_status"], sector["dirty_status"]))
    if sector["combined"] >= 0:
        print("  | Combined next sector: %d" % sector["combined"])
    print("  | KV entries: %d" % len(sector["kv_entries"]))
    print("  +---------------------------------------------------")

    if not sector["kv_entries"]:
        print("    (empty sector, no KV data)")
        return

    for i, entry in enumerate(sector["kv_entries"], 1):
        icon = "[V]" if entry["status"] == "WRITTEN" else "[X]"
        print("    [%d] %s %s" % (i, icon, entry["name"]))
        print("        Offset: 0x%04X | Status: %s | Length: %d" % (
            entry["offset"], entry["status"], entry["total_len"]))

        if show_hex:
            print("        Value (hex): %s" % get_value_hex(entry))
        else:
            print("        Value: %s" % get_value_str(entry))

        print("        Value length: %d bytes" % entry["value_len"])
        print()


def to_json(sectors):
    """Convert sectors to JSON output."""
    result = []
    for sector in sectors:
        sector_dict = {
            "filename": sector["filename"],
            "file_size": sector["file_size"],
            "store_status": sector["store_status"],
            "dirty_status": sector["dirty_status"],
            "combined_next_sector": sector["combined"] if sector["combined"] >= 0 else None,
            "kv_entries": [],
        }
        for entry in sector["kv_entries"]:
            entry_dict = {
                "offset": "0x%04X" % entry["offset"],
                "status": entry["status"],
                "name": entry["name"],
                "value_len": entry["value_len"],
                "total_len": entry["total_len"],
                "crc32": "0x%08X" % entry["crc32"],
                "value": get_value_str(entry),
                "value_hex": get_value_hex(entry),
            }
            sector_dict["kv_entries"].append(entry_dict)
        result.append(sector_dict)
    return json.dumps(result, indent=2, ensure_ascii=False)


def find_fdb_files(directory):
    """Find all db.fdb.* files in a directory."""
    pattern = os.path.join(directory, "db.fdb.*")
    files = glob.glob(pattern)
    def sort_key(f):
        try:
            return int(f.rsplit(".", 1)[-1])
        except (ValueError, IndexError):
            return 0
    return sorted(files, key=sort_key)


def main():
    parser = argparse.ArgumentParser(
        description="FlashDB KVDB Parser - Parse armink/FlashDB KVDB binary files",
    )
    parser.add_argument("path", help="FlashDB file or directory path")
    parser.add_argument("--hex", action="store_true", help="Show hex values")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--all", action="store_true", help="Show all sectors including empty")

    args = parser.parse_args()

    path = args.path

    # Determine if file or directory
    if os.path.isfile(path):
        files = [path]
    elif os.path.isdir(path):
        files = find_fdb_files(path)
        if not files:
            print("Error: No db.fdb.* files found in %s" % path, file=sys.stderr)
            sys.exit(1)
    else:
        print("Error: Path not found: %s" % path, file=sys.stderr)
        sys.exit(1)

    # Parse all files
    sectors = []
    for filepath in files:
        try:
            with open(filepath, "rb") as f:
                raw = f.read()
            # Convert to bytearray for consistent indexing behavior in Python 2/3
            data = bytearray(raw)
            sector = parse_sector(data, os.path.basename(filepath))
            sectors.append(sector)
        except ValueError as e:
            print("Warning: Failed to parse %s: %s" % (filepath, e), file=sys.stderr)

    # Filter empty sectors unless --all
    if args.all:
        display_sectors = sectors
    else:
        display_sectors = [s for s in sectors if s["kv_entries"]]

    # Output
    if args.json:
        print(to_json(display_sectors))
    else:
        print("=" * 56)
        print("  FlashDB KVDB Parser")
        print("=" * 56)
        total_entries = sum(len(s["kv_entries"]) for s in sectors)
        print("  %d partition files, %d with data" % (len(sectors), len(display_sectors)))
        print("  Total KV entries: %d" % total_entries)
        print("=" * 56)
        print()

        for sector in display_sectors:
            print_sector(sector, show_hex=args.hex)

        # Summary table
        if len(display_sectors) > 1:
            print("=" * 56)
            print("  Summary")
            print("=" * 56)
            all_entries = {}
            for sector in display_sectors:
                for entry in sector["kv_entries"]:
                    name = entry["name"]
                    if name not in all_entries:
                        all_entries[name] = []
                    all_entries[name].append({
                        "file": sector["filename"],
                        "value": get_value_hex(entry) if args.hex else get_value_str(entry),
                        "status": entry["status"],
                    })

            for name, entries in all_entries.items():
                print("  %s:" % name)
                for e in entries:
                    print("    [%s] %s = %s" % (e["file"], e["status"], e["value"]))
                print()


if __name__ == "__main__":
    main()
