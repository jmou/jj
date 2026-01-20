#!/bin/bash
# Quick inspector for jj stacked table files
# Usage: ./inspect_stacked_table.sh <path-to-segment-file>

if [ $# -lt 1 ]; then
    echo "Usage: $0 <path-to-segment-file>"
    echo ""
    echo "Example:"
    echo "  $0 .jj/repo/store/extra/a7f3d4b2e1c8..."
    echo ""
    echo "To find segment files:"
    echo "  find .jj/repo/store/extra -type f ! -path '*/heads/*'"
    exit 1
fi

FILE="$1"

if [ ! -f "$FILE" ]; then
    echo "Error: File not found: $FILE"
    exit 1
fi

echo "==================================================================="
echo "Inspecting: $FILE"
echo "File size: $(stat -f%z "$FILE" 2>/dev/null || stat -c%s "$FILE" 2>/dev/null) bytes"
echo "==================================================================="
echo ""

# Use hexdump to parse the binary format
echo "File structure (first 256 bytes):"
hexdump -C "$FILE" | head -20
echo ""

# Read parent filename length (first 4 bytes, little-endian u32)
parent_len=$(od -An -t u4 -N 4 "$FILE" | tr -d ' ')
echo "Parent filename length: $parent_len"

if [ "$parent_len" -gt 0 ]; then
    # Skip 4 bytes, read parent_len bytes
    parent_name=$(dd if="$FILE" bs=1 skip=4 count=$parent_len 2>/dev/null)
    echo "Parent filename: $parent_name"
    offset=$((4 + parent_len))
else
    echo "Parent filename: (none - base segment)"
    offset=4
fi

# Read number of entries (next 4 bytes)
num_entries=$(od -An -t u4 -j $offset -N 4 "$FILE" | tr -d ' ')
echo "Number of entries: $num_entries"
echo ""

# Index section starts at offset + 4
# Each entry is 24 bytes: 20-byte key + 4-byte offset
index_offset=$((offset + 4))
index_size=$((num_entries * 24))
values_offset=$((index_offset + index_size))

echo "Index section: offset=$index_offset, size=$index_size bytes"
echo "Values section: offset=$values_offset"
echo ""
echo "==================================================================="
echo "INDEX ENTRIES (showing first 5):"
echo "==================================================================="

# Show first few entries
for i in $(seq 0 $(($num_entries < 5 ? $num_entries - 1 : 4))); do
    entry_offset=$((index_offset + i * 24))

    echo ""
    echo "Entry $((i + 1))/$num_entries:"

    # Extract key (20 bytes)
    echo -n "  CommitId: "
    dd if="$FILE" bs=1 skip=$entry_offset count=20 2>/dev/null | xxd -p -c 20

    # Extract value offset (4 bytes)
    value_ptr=$(od -An -t u4 -j $((entry_offset + 20)) -N 4 "$FILE" | tr -d ' ')
    echo "  Value offset: $value_ptr"

    # Show first few bytes of value (protobuf encoded)
    echo -n "  Value (first 32 bytes): "
    dd if="$FILE" bs=1 skip=$((values_offset + value_ptr)) count=32 2>/dev/null | xxd -p -c 32
done

if [ "$num_entries" -gt 5 ]; then
    echo ""
    echo "... ($(($num_entries - 5)) more entries not shown)"
fi

echo ""
echo "==================================================================="
echo "For full protobuf decoding, use: python inspect_stacked_table.py"
echo "==================================================================="
