# Stacked Table File Format

This document describes jj's stacked table format used for extra metadata storage.

## Overview

Stacked tables are log-structured, versioned key-value stores used by the git backend to store jj-specific metadata that doesn't fit in git's native format.

**Location**: `.jj/repo/store/extra/`

**File naming**: Files are named by BLAKE2b-512 hash (128 hex characters)

## Binary File Format

```
┌─────────────────────────────────────────────┐
│ Header Section                              │
├─────────────────────────────────────────────┤
│ parent_filename_len: u32 (little-endian)    │  4 bytes
│ parent_filename: [u8] (UTF-8, optional)     │  variable (if len > 0)
│ num_entries: u32 (little-endian)            │  4 bytes
├─────────────────────────────────────────────┤
│ Index Section                               │
├─────────────────────────────────────────────┤
│ Entry 0:                                    │
│   key: [u8; 20]        (CommitId)           │  20 bytes
│   value_offset: u32    (little-endian)      │  4 bytes
│ Entry 1:                                    │
│   key: [u8; 20]                             │  20 bytes
│   value_offset: u32                         │  4 bytes
│ ...                                         │
│ Entry N-1:                                  │
│   key: [u8; 20]                             │  20 bytes
│   value_offset: u32                         │  4 bytes
├─────────────────────────────────────────────┤
│ Values Section                              │
├─────────────────────────────────────────────┤
│ value_0: [u8]  (protobuf encoded)           │  variable
│ value_1: [u8]  (protobuf encoded)           │  variable
│ ...                                         │
│ value_N-1: [u8] (protobuf encoded)          │  variable
└─────────────────────────────────────────────┘
```

### Details

1. **Parent Filename Length** (4 bytes)
   - Little-endian u32
   - If 0, this is a base segment (no parent)
   - If > 0, indicates length of parent filename

2. **Parent Filename** (variable, optional)
   - UTF-8 encoded string
   - Only present if parent_filename_len > 0
   - References another segment file

3. **Number of Entries** (4 bytes)
   - Little-endian u32
   - Count of entries in THIS segment only (not including parent)

4. **Index Section** (num_entries × 24 bytes)
   - Sorted array of (key, offset) pairs
   - Each entry is 24 bytes:
     - 20 bytes: CommitId (SHA-1 hash)
     - 4 bytes: Little-endian u32 offset into values section
   - Keys are sorted for binary search

5. **Values Section** (variable)
   - Concatenated protobuf-encoded values
   - Each value is a serialized `git_store.Commit` message
   - Value length = next_offset - current_offset (or end_of_file for last entry)

## Protobuf Schema

Values are encoded using Protocol Buffers with this schema:

```protobuf
message Commit {
  bytes change_id = 4;                  // Stable commit identifier (20 bytes)
  repeated bytes predecessors = 2;      // Previous commit IDs in rewrite history
  repeated bytes root_tree = 1;         // Tree IDs for conflicts (alternating +/-)
  bool uses_tree_conflict_format = 10;  // Format version flag
}
```

## Stacked Architecture

Segments form a linked list via parent references:

```
heads/a7f3d... (current head marker)
    ↓
a7f3d4b2e1c8... (100 entries, parent: b2e4c9f1a3d7...)
    ↓
b2e4c9f1a3d7... (500 entries, parent: c9f1a3d7b2e4...)
    ↓
c9f1a3d7b2e4... (1000 entries, no parent)
```

**Lookup algorithm**:
1. Binary search current segment
2. If not found, recursively search parent
3. Continue until found or reach base segment

**Auto-squashing**: When a new segment has > half the entries of its parent, they are merged to keep depth O(log n).

## Inspection Tools

### Quick Inspection (Bash)

```bash
./inspect_stacked_table.sh .jj/repo/store/extra/<filename>
```

Shows:
- File structure (hex dump)
- Parent reference
- Number of entries
- First 5 index entries
- Raw hex values

### Full Inspection (Python)

```bash
# Basic (no protobuf decoding)
./inspect_stacked_table.py .jj/repo/store/extra/<filename>

# With protobuf decoding
# First, compile the protobuf:
protoc --python_out=. git_store.proto
pip install protobuf

# Then run:
./inspect_stacked_table.py .jj/repo/store/extra/<filename>
```

Shows:
- All entries with decoded protobuf fields
- change_id, predecessors, conflict trees

### Finding Segment Files

```bash
# Find all segment files
find .jj/repo/store/extra -type f ! -path '*/heads/*'

# Find current head(s)
ls .jj/repo/store/extra/heads/

# Follow parent chain
./inspect_stacked_table.py <head-file> | grep "Parent filename"
```

## Example Output

```
Inspecting: .jj/repo/store/extra/a7f3d4b2e1c8...
File size: 5432 bytes
================================================================================

Parent filename length: 128
Parent filename: b2e4c9f1a3d7...

Number of entries: 42

Index section size: 1008 bytes
Values section size: 4296 bytes

================================================================================
ENTRIES:
================================================================================

[Entry 1/42]
  Key (CommitId): 0123456789abcdef0123456789abcdef01234567
  Value offset:   0
  Value length:   28 bytes
  Decoded protobuf:
    change_id: fedcba9876543210fedcba9876543210fedcba98
    predecessors: []
    uses_tree_conflict_format: True
```

## Manual Inspection with Standard Tools

### Using hexdump

```bash
# View first 256 bytes
hexdump -C .jj/repo/store/extra/<filename> | head -20

# Extract parent filename length
od -An -t u4 -N 4 <filename>

# Extract number of entries (skip parent section first)
od -An -t u4 -j 4 -N 4 <filename>  # if no parent
```

### Using dd and xxd

```bash
FILE=.jj/repo/store/extra/<filename>

# Read first entry's key (offset 8 if no parent, skip 4 + parent_len + 4 otherwise)
dd if="$FILE" bs=1 skip=8 count=20 2>/dev/null | xxd -p -c 20

# Read first entry's value offset
dd if="$FILE" bs=1 skip=28 count=4 2>/dev/null | od -An -t u4
```

## Key Properties

- **Immutable**: Segments are never modified after creation
- **Content-Addressed**: Filenames are hashes of contents
- **Sorted Keys**: Enables O(log n) binary search
- **Logarithmic Depth**: Auto-squashing keeps parent chain short
- **Concurrent-Safe**: Multiple heads can exist; merged on next write

## References

- Implementation: `lib/src/stacked_table.rs`
- Backend integration: `lib/src/git_backend.rs`
- Protobuf schema: `lib/src/protos/git_store.proto`
