# Inspecting jj Git Backend Storage

This guide shows how to inspect jj's git backend storage using both built-in commands and custom tools.

## Built-in jj Commands

jj provides several hidden debug commands for inspecting backend storage.

### 1. Inspect Stacked Table (Extra Metadata)

**Command:**
```bash
jj debug stacked-table .jj/repo/store/extra --key-size=20
```

**What it shows:**
- Total number of entries in the table
- Stats per segment level (depth of the stack)
- Number of entries in each segment
- Segment filenames (BLAKE2b-512 hashes)

**Example output:**
```
Number of entries: 42
Stats per level:
  Level 0:
    Number of entries: 1000
    Name: c9f1a3d7b2e4...
  Level 1:
    Number of entries: 500
    Name: b2e4c9f1a3d7...
  Level 2:
    Number of entries: 100
    Name: a7f3d4b2e1c8...
```

**What it doesn't show:**
- Individual commit IDs (keys)
- Protobuf-decoded values (change_id, predecessors)
- Individual entries

### 2. Inspect Commit Objects (Including Extra Metadata)

**Command:**
```bash
jj debug object commit <commit-id>
```

**What it shows:**
- All fields of the Commit struct:
  - `parents`: Parent commit IDs
  - `predecessors`: Previous versions of this commit (rewrite history)
  - `root_tree`: Tree ID (or conflict merge if conflicted)
  - `conflict_labels`: Labels for conflict sides
  - `change_id`: Stable identifier across rewrites
  - `description`: Commit message
  - `author`: Author signature (name, email, timestamp)
  - `committer`: Committer signature
  - `secure_sig`: GPG signature data (if present)

**Example:**
```bash
# Get a commit ID
jj log -r @ -T 'commit_id'

# Inspect it
jj debug object commit abc123def456...
```

**Example output:**
```rust
Commit {
    parents: [
        CommitId(hex:fedcba98...),
    ],
    predecessors: [
        CommitId(hex:123456ab...),
    ],
    root_tree: Resolved(
        TreeId(hex:789def01...),
    ),
    conflict_labels: Resolved(""),
    change_id: ChangeId(hex:abcdef12...),
    description: "Add new feature\n",
    author: Signature {
        name: "User Name",
        email: "user@example.com",
        timestamp: Timestamp { ... },
    },
    committer: Signature { ... },
    secure_sig: None,
}
```

### 3. Other Debug Object Commands

Inspect other backend objects:

```bash
# Inspect a tree
jj debug object tree <path> --revision @
jj debug object tree <path> <tree-id>

# Inspect a file
jj debug object file <path> <file-id>

# Inspect an operation
jj debug object operation <op-id>

# Inspect a view
jj debug object view --op @
```

## Custom Tools (Lower-Level Inspection)

For low-level binary inspection of stacked table files, use the custom tools:

### Python Inspector (Full Protobuf Decoding)

**Setup:**
```bash
# Install protobuf (one-time)
pip install protobuf
protoc --python_out=. git_store.proto
```

**Usage:**
```bash
# Find segment files
find .jj/repo/store/extra -type f ! -path '*/heads/*'

# Inspect a specific segment
./inspect_stacked_table.py .jj/repo/store/extra/<filename>

# Verbose mode (show raw bytes)
./inspect_stacked_table.py -v .jj/repo/store/extra/<filename>
```

**Advantages:**
- Shows individual entries (all commit IDs in the segment)
- Decodes protobuf values (change_id, predecessors, tree conflicts)
- Shows parent chain structure
- Shows raw binary data

### Bash Inspector (No Dependencies)

**Usage:**
```bash
./inspect_stacked_table.sh .jj/repo/store/extra/<filename>
```

**Advantages:**
- No dependencies (uses standard Unix tools)
- Quick overview of file structure
- Shows first few entries
- Useful for quick checks

## Comparison: Built-in vs Custom Tools

| Feature | `jj debug stacked-table` | `jj debug object commit` | Custom Python Tool | Custom Bash Tool |
|---------|-------------------------|--------------------------|-------------------|------------------|
| **Stacked table stats** | ✅ Best | ❌ | ✅ | ✅ |
| **Individual entries** | ❌ | ❌ | ✅ Best | ✅ Limited |
| **Commit metadata** | ❌ | ✅ Best | ✅ | ❌ |
| **Protobuf decoding** | ❌ | ✅ Best | ✅ | ❌ |
| **Binary format details** | ❌ | ❌ | ✅ | ✅ Best |
| **Setup required** | None | None | pip + protoc | None |
| **Speed** | Fast | Fast | Medium | Very fast |

## Recommended Workflow

### Understanding Commit Metadata

**Use built-in commands:**
```bash
# 1. Find commits you're interested in
jj log -r 'all()' -T 'commit_id ++ " " ++ description.first_line() ++ "\n"'

# 2. Inspect specific commits
jj debug object commit <commit-id>
```

This shows you:
- The commit's change_id (stable across rewrites)
- Predecessor chain (rewrite history)
- Whether the commit has tree conflicts
- All metadata jj stores for the commit

### Understanding Storage Structure

**Use debug stacked-table:**
```bash
# See how many commits and how the stacked table is organized
jj debug stacked-table .jj/repo/store/extra --key-size=20
```

This shows you:
- How many commits have extra metadata
- Stack depth (should be logarithmic)
- Segment distribution

### Low-Level Investigation

**Use custom tools when you need to:**
- See which specific commits are in which segment
- Understand the binary file format
- Debug stacked table issues
- Verify data integrity
- Learn how the storage works

```bash
# List all segments
find .jj/repo/store/extra -type f ! -path '*/heads/*'

# Inspect each segment
./inspect_stacked_table.py <segment-file>
```

## Inspecting No-GC Refs

The no-GC protection system creates refs in `.jj/repo/store/git/refs/jj/keep/`.

**Using git commands:**
```bash
cd .jj/repo/store/git  # or wherever git_target points

# List all no-GC refs
git for-each-ref refs/jj/keep/

# Count them
git for-each-ref refs/jj/keep/ | wc -l

# Show a specific ref
git show-ref refs/jj/keep/<commit-id>

# Verify a commit is protected
COMMIT_ID=abc123...
git show-ref refs/jj/keep/$COMMIT_ID
```

**Understanding output:**
```bash
$ git for-each-ref refs/jj/keep/ | head -3
abc123... commit refs/jj/keep/abc123...
def456... commit refs/jj/keep/def456...
789abc... commit refs/jj/keep/789abc...
```

Each line shows:
1. Git object ID (same as jj CommitId)
2. Object type (always "commit")
3. Ref name (always `refs/jj/keep/<commit-id>`)

**Verify GC protection:**
```bash
# Run git gc
cd .jj/repo/store/git
git gc --aggressive

# Verify commits still exist
git cat-file -t <commit-id>  # Should print "commit"
```

## Summary

**For most use cases, use the built-in commands:**
- `jj debug object commit <id>` - See all commit metadata
- `jj debug stacked-table .jj/repo/store/extra --key-size=20` - See storage stats

**Use custom tools when:**
- Learning about the storage format
- Debugging storage issues
- Needing to see individual segment contents
- Verifying data integrity

**References:**
- `STACKED_TABLE_FORMAT.md` - Binary format specification
- `inspect_stacked_table.py` - Full inspection tool
- `inspect_stacked_table.sh` - Quick inspection tool
