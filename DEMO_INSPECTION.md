# Demo: Inspecting jj Git Backend Storage

This demonstrates the built-in commands for inspecting jj's git backend storage.

## Setup

```bash
# Create a test repository with git backend
jj git init test-repo
cd test-repo

# Make some commits
echo "file1" > file1.txt
jj commit -m "Add file1"

echo "file2" > file2.txt
jj commit -m "Add file2"

echo "file3" > file3.txt
jj commit -m "Add file3"
```

## Inspecting Stacked Table Storage

### View Storage Statistics

```bash
jj debug stacked-table .jj/repo/store/extra --key-size=20
```

**Expected output:**
```
Number of entries: 4
Stats per level:
  Level 0:
    Number of entries: 4
    Name: a7f3d4b2e1c89f5a3d7b2e4c9f1a3d7b2e4c9f1a3d7b2e4c9f1a3d7b2e4c9f1a3d7b2e4c9f1a3d7b2e4c9f1a3d7b2e4c9f1a3d7b2e4c9f1a3d7b2e4c9f1a3d7b2e4c9f1
```

**What this tells us:**
- **Number of entries: 4** - Four commits have extra metadata (root + 3 new commits)
- **Stats per level** - Shows the stacked table structure
  - Level 0 is the base segment
  - More levels appear as the table grows and gets squashed
- **Name** - BLAKE2b-512 hash of the segment file

### As Repository Grows

After making 100+ commits, you might see:

```
Number of entries: 103
Stats per level:
  Level 0:
    Number of entries: 64
    Name: c9f1a3d7b2e4...
  Level 1:
    Number of entries: 32
    Name: b2e4c9f1a3d7...
  Level 2:
    Number of entries: 7
    Name: a7f3d4b2e1c8...
```

The logarithmic depth (3 levels for 103 entries) shows the auto-squashing working correctly.

## Inspecting Individual Commits

### Get a Commit ID

```bash
# Show recent commits with IDs
jj log -r 'all()' -T 'commit_id ++ " " ++ description.first_line() ++ "\n"' --limit 5
```

**Output:**
```
abc123def456789... Add file3
def456789abc123... Add file2
789abc123def456... Add file1
000000000000000... (root)
```

### Inspect Commit Metadata

```bash
jj debug object commit abc123def456789...
```

**Expected output:**
```rust
Commit {
    parents: [
        CommitId(
            hex:def456789abc123def456789abc123def456789a,
        ),
    ],
    predecessors: [],
    root_tree: Resolved(
        TreeId(
            hex:fedcba9876543210fedcba9876543210fedcba98,
        ),
    ),
    conflict_labels: Resolved(
        "",
    ),
    change_id: ChangeId(
        hex:1a2b3c4d5e6f7890abcdef1234567890abcdef12,
    ),
    description: "Add file3\n",
    author: Signature {
        name: "Your Name",
        email: "you@example.com",
        timestamp: Timestamp {
            timestamp: MillisSinceEpoch(
                1737417600000,
            ),
            tz_offset: 0,
        },
    },
    committer: Signature {
        name: "Your Name",
        email: "you@example.com",
        timestamp: Timestamp {
            timestamp: MillisSinceEpoch(
                1737417600000,
            ),
            tz_offset: 0,
        },
    },
    secure_sig: None,
}
```

**Key fields explained:**

- **parents**: Parent commit(s) - forms the commit DAG
- **predecessors**: Previous versions of this commit (empty for new commits)
- **root_tree**: Tree object ID (or conflict merge if conflicted)
- **conflict_labels**: Labels for conflict sides (empty string when resolved)
- **change_id**: Stable identifier - stays the same when you amend/rebase
- **description**: Commit message
- **author/committer**: Who created/committed and when
- **secure_sig**: GPG signature (None if not signed)

### Inspect After Rewrite

```bash
# Amend the commit
jj describe -m "Add file3 (updated message)"

# Get the new commit ID
NEW_ID=$(jj log -r @ -T commit_id --no-graph)

# Inspect it
jj debug object commit $NEW_ID
```

**Key observation in output:**
```rust
Commit {
    ...
    predecessors: [
        CommitId(
            hex:abc123def456789...,  // <-- Old commit ID!
        ),
    ],
    change_id: ChangeId(
        hex:1a2b3c4d5e6f7890abcdef1234567890abcdef12,  // <-- Same change_id!
    ),
    description: "Add file3 (updated message)\n",  // <-- New message
    ...
}
```

**What this shows:**
- `change_id` remains the same (stable identifier)
- `predecessors` now contains the old commit ID (rewrite history)
- Commit ID (SHA-1) is different because content changed

## Inspecting Tree Conflicts

When commits have conflicted trees:

```bash
# Create a conflict (simplified example)
jj merge conflict-a conflict-b

# Get the merge commit ID
MERGE_ID=$(jj log -r @ -T commit_id --no-graph)

# Inspect it
jj debug object commit $MERGE_ID
```

**Output with conflict:**
```rust
Commit {
    ...
    root_tree: Merge {
        removes: [
            TreeId(hex:base123...),
        ],
        adds: [
            TreeId(hex:side1abc...),
            TreeId(hex:side2def...),
        ],
    },
    conflict_labels: Merge {
        removes: [
            "base",
        ],
        adds: [
            "side1",
            "side2",
        ],
    },
    ...
}
```

**What this shows:**
- `root_tree` is a Merge, not Resolved (contains multiple tree IDs)
- Multiple trees: base (removed) and two sides (added)
- `conflict_labels` provides names for each side

## Inspecting Git References (No-GC Protection)

```bash
# Go to the git repository
cd .jj/repo/store/git

# List all no-GC refs
git for-each-ref refs/jj/keep/ | head -5
```

**Output:**
```
abc123def456... commit refs/jj/keep/abc123def456...
def456789abc... commit refs/jj/keep/def456789abc...
789abc123def... commit refs/jj/keep/789abc123def...
...
```

**Count protected commits:**
```bash
git for-each-ref refs/jj/keep/ | wc -l
```

**Output:**
```
42
```

This shows 42 commits are protected from garbage collection.

**Verify a specific commit is protected:**
```bash
COMMIT_ID=abc123def456...
git show-ref refs/jj/keep/$COMMIT_ID
```

**Output:**
```
abc123def456... refs/jj/keep/abc123def456...
```

If the ref exists, the commit is protected from GC.

## Summary

**The built-in commands provide:**

1. **`jj debug stacked-table`**
   - Storage statistics
   - Stack depth and segment distribution
   - Overall health check

2. **`jj debug object commit`**
   - Complete commit metadata
   - Decoded protobuf fields
   - Human-readable format
   - All jj-specific data (change_id, predecessors, conflicts)

3. **Git commands** (for no-GC refs)
   - List protected commits
   - Verify GC protection
   - Count refs

**You typically don't need custom tools** unless you're:
- Learning the binary format
- Debugging storage internals
- Verifying data integrity at the file level
- Developing jj itself
