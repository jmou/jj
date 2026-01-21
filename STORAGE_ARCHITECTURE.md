# jj Storage Architecture: Stacked Tables vs Individual Files

## Your Understanding: Mostly Correct! ✅

Your summary is accurate with one clarification:

> "stacked table is a key-value database encoded as a chain of files logarithmically decreasing in size"

**Clarification:** The chain goes from **newest (smallest) to oldest (largest)**. New writes create small segments that reference larger parent segments. The depth stays logarithmic due to auto-squashing.

## What Uses Stacked Tables?

**Only the git backend's extra metadata uses stacked tables.**

### Git Backend Extra Metadata (Stacked Table)

**Location:** `.jj/repo/store/extra/`

**Structure:**
```
.jj/repo/store/extra/
├── heads/
│   └── a7f3d...  (current head pointer - empty marker file)
├── a7f3d...      (newest segment: 50 entries, parent: b2e4c...)
├── b2e4c...      (older segment: 200 entries, parent: c9f1a...)
└── c9f1a...      (base segment: 1000 entries, no parent)
```

**Key-Value Mapping:**
- **Key:** CommitId (20 bytes, git SHA-1)
- **Value:** Protobuf-encoded `git_store.Commit`
  - `change_id`: Stable commit identifier
  - `predecessors`: Rewrite history
  - `root_tree`: Tree conflict data (legacy)
  - `uses_tree_conflict_format`: Format flag

**Why stacked tables?**
- Efficient versioned updates
- O(log n) lookup
- Append-only (safe for concurrent writes)
- Automatic compaction

## What DOESN'T Use Stacked Tables?

### Operation Log (Individual Files)

**Location:** `.jj/repo/op_store/`

**Structure:**
```
.jj/repo/op_store/
├── operations/
│   ├── abc123... (operation 1)
│   ├── def456... (operation 2)
│   └── 789abc... (operation 3)
└── views/
    ├── fedcba... (view 1)
    ├── 321fed... (view 2)
    └── ba9876... (view 3)
```

**Storage Format:**
- Each operation: Individual protobuf file
- Filename: BLAKE2b-512 hash (128 hex chars)
- Content: `simple_op_store.Operation` protobuf
- Each view: Individual protobuf file
- Filename: BLAKE2b-512 hash (128 hex chars)
- Content: `simple_op_store.View` protobuf

**Why individual files?**
- Operations form a DAG (not a linear chain)
- Each operation references parent operation(s)
- Random access by operation ID is primary pattern
- No need for range queries or sequential scans
- Simpler concurrent access (no locking needed)

### Operation Heads

**Location:** `.jj/repo/op_heads/`

**Structure:**
```
.jj/repo/op_heads/
└── heads
    ├── abc123...  (head 1 - empty marker file)
    ├── def456...  (head 2 - empty marker file during concurrent ops)
    └── ...
```

**Purpose:**
- Tracks current operation head(s)
- Multiple heads during concurrent operations
- Resolved on next operation
- Simple directory of empty files (filenames are operation IDs)

## Complete Storage Layout

```
.jj/repo/
├── store/                      # Commit/tree/blob storage
│   ├── type                    # "git"
│   ├── git_target              # Path to .git
│   ├── git/                    # Git repository
│   │   ├── objects/            # Git objects (commits, trees, blobs)
│   │   ├── refs/
│   │   │   └── jj/keep/        # No-GC protection refs
│   │   └── ...
│   └── extra/                  # 🔥 STACKED TABLE (git backend only)
│       ├── heads/
│       │   └── <hash>          # Current head marker
│       ├── <hash>              # Segment file (newest)
│       ├── <hash>              # Segment file (middle)
│       └── <hash>              # Segment file (oldest/base)
├── op_store/                   # 📄 INDIVIDUAL FILES
│   ├── operations/
│   │   ├── <hash>              # Operation protobuf file
│   │   ├── <hash>              # Operation protobuf file
│   │   └── ...
│   └── views/
│       ├── <hash>              # View protobuf file
│       ├── <hash>              # View protobuf file
│       └── ...
├── op_heads/                   # 📄 INDIVIDUAL FILES (empty markers)
│   └── heads/
│       ├── <hash>              # Current operation head
│       └── ...
└── working_copy/               # Working copy state
    └── ...
```

## Why Different Storage Strategies?

### Stacked Tables (Git Backend Extra Metadata)

**Use case:** Metadata for every commit
- **Access pattern:** Lookup by commit ID, sequential writes
- **Growth:** Grows with commit count (potentially millions)
- **Updates:** Append-only (new commits add entries)
- **Concurrency:** Multiple writers need safe updates
- **Solution:** Stacked table with logarithmic consolidation

### Individual Files (Operations)

**Use case:** Operation history DAG
- **Access pattern:** Random access by operation ID
- **Growth:** Grows slowly (one per jj command)
- **Updates:** Rare (operations are immutable)
- **Concurrency:** Each operation is a new file (no conflicts)
- **Solution:** Simple directory of content-addressed files

### Individual Files (Views)

**Use case:** Repository state snapshots
- **Access pattern:** Lookup by view ID (from operation)
- **Growth:** Grows with operations (deduplicated)
- **Updates:** None (views are immutable)
- **Concurrency:** No conflicts (content-addressed)
- **Solution:** Simple directory of content-addressed files

## Summary Table

| Data | Storage Type | Location | Key | Value | Why |
|------|-------------|----------|-----|-------|-----|
| **Extra metadata** | Stacked table | `store/extra/` | CommitId (20B) | Protobuf | High volume, sequential writes |
| **Operations** | Individual files | `op_store/operations/` | OpId (64B) | Protobuf | DAG structure, random access |
| **Views** | Individual files | `op_store/views/` | ViewId (64B) | Protobuf | Referenced by ops, immutable |
| **Op heads** | Directory | `op_heads/heads/` | OpId filename | Empty file | Simple marker files |
| **Git objects** | Git's packfiles | `store/git/objects/` | SHA-1 | Git object | Native git storage |

## Key Insights

1. **Stacked tables are NOT used for operation log** - Operations use simple individual files
2. **Stacked tables are ONLY for git backend** - Specific to extra metadata storage
3. **Different access patterns require different storage** - No one-size-fits-all
4. **Operations form a DAG, not a chain** - Individual files are more natural
5. **Extra metadata grows with commits** - Stacked tables handle scale better

## Verification Commands

```bash
# Check extra metadata (stacked table)
jj debug stacked-table .jj/repo/store/extra --key-size=20

# Count operations (individual files)
ls .jj/repo/op_store/operations/ | wc -l

# Count views (individual files)
ls .jj/repo/op_store/views/ | wc -l

# Count op heads
ls .jj/repo/op_heads/heads/ | wc -l

# Inspect an operation
jj debug object operation <op-id>
```

Your understanding was excellent - the only correction is that operations use individual files, not stacked tables!
