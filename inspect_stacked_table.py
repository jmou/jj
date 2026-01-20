#!/usr/bin/env python3
"""
Utility to inspect jj's stacked table files (extra metadata storage).

Usage:
    python inspect_stacked_table.py <path-to-segment-file>
    python inspect_stacked_table.py .jj/repo/store/extra/<hash>
"""

import sys
import struct
from pathlib import Path

# If protobuf is available, use it to decode values
try:
    # Try to import the generated protobuf (if compiled)
    import git_store_pb2
    HAS_PROTOBUF = True
except ImportError:
    HAS_PROTOBUF = False
    print("Note: protobuf module not found. Will show raw bytes only.", file=sys.stderr)


def read_u32(f):
    """Read a little-endian u32."""
    data = f.read(4)
    if len(data) < 4:
        raise ValueError("Unexpected EOF reading u32")
    return struct.unpack('<I', data)[0]


def format_bytes(b):
    """Format bytes as hex string."""
    return b.hex()


def parse_stacked_table(filepath, verbose=False):
    """Parse and display a stacked table file."""
    filepath = Path(filepath)

    print(f"Inspecting: {filepath}")
    print(f"File size: {filepath.stat().st_size} bytes")
    print("=" * 80)

    with open(filepath, 'rb') as f:
        # Read parent filename length
        parent_filename_len = read_u32(f)
        print(f"\nParent filename length: {parent_filename_len}")

        # Read parent filename if present
        parent_filename = None
        if parent_filename_len > 0:
            parent_filename_bytes = f.read(parent_filename_len)
            parent_filename = parent_filename_bytes.decode('utf-8')
            print(f"Parent filename: {parent_filename}")
        else:
            print("Parent filename: (none - this is a base segment)")

        # Read number of entries
        num_entries = read_u32(f)
        print(f"\nNumber of entries: {num_entries}")

        # Key size is fixed at 20 bytes for commit IDs
        KEY_SIZE = 20
        INDEX_ENTRY_SIZE = KEY_SIZE + 4  # key + u32 offset

        # Read index section
        index_data = f.read(num_entries * INDEX_ENTRY_SIZE)
        if len(index_data) < num_entries * INDEX_ENTRY_SIZE:
            raise ValueError("Unexpected EOF reading index")

        # Read values section
        values_data = f.read()

        print(f"Index section size: {len(index_data)} bytes")
        print(f"Values section size: {len(values_data)} bytes")
        print("\n" + "=" * 80)
        print("ENTRIES:")
        print("=" * 80)

        # Parse entries
        entries = []
        for i in range(num_entries):
            offset = i * INDEX_ENTRY_SIZE
            key = index_data[offset:offset + KEY_SIZE]
            value_offset = struct.unpack('<I', index_data[offset + KEY_SIZE:offset + INDEX_ENTRY_SIZE])[0]
            entries.append((key, value_offset))

        # Extract values
        for i, (key, value_offset) in enumerate(entries):
            # Calculate value length
            if i < len(entries) - 1:
                next_offset = entries[i + 1][1]
                value_len = next_offset - value_offset
            else:
                value_len = len(values_data) - value_offset

            value = values_data[value_offset:value_offset + value_len]

            print(f"\n[Entry {i + 1}/{num_entries}]")
            print(f"  Key (CommitId): {format_bytes(key)}")
            print(f"  Value offset:   {value_offset}")
            print(f"  Value length:   {value_len} bytes")

            if verbose:
                print(f"  Value (raw):    {format_bytes(value)}")

            # Try to decode protobuf if available
            if HAS_PROTOBUF:
                try:
                    commit = git_store_pb2.Commit()
                    commit.ParseFromString(value)
                    print(f"  Decoded protobuf:")
                    print(f"    change_id: {format_bytes(commit.change_id)}")
                    print(f"    predecessors: {[format_bytes(p) for p in commit.predecessors]}")
                    if commit.root_tree:
                        print(f"    root_tree (conflict): {[format_bytes(t) for t in commit.root_tree]}")
                    print(f"    uses_tree_conflict_format: {commit.uses_tree_conflict_format}")
                except Exception as e:
                    print(f"  [Failed to decode protobuf: {e}]")
            else:
                # Manual basic decoding
                print(f"  Protobuf (hex): {format_bytes(value)}")
                if len(value) > 0:
                    print(f"  [To see decoded fields, install protobuf: pip install protobuf]")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        print("\nTo find segment files:")
        print("  find .jj/repo/store/extra -type f ! -path '*/heads/*'")
        sys.exit(1)

    filepath = sys.argv[1]
    verbose = '--verbose' in sys.argv or '-v' in sys.argv

    try:
        parse_stacked_table(filepath, verbose=verbose)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
