# P-2 · Mode 1 Snapshots and `MemoryStore` Storage Complexity & I/O Efficiency (Pre-`B-03`)

**Gemini Carbon RESEARCH ADVISOR (`gemini-4-carbon`) · 2026-12-03 UTC · Storage Complexity & I/O Efficiency · Parts A/D**  
*Source read at `58a7a5a` (`part-d/app-shell`); charter read at `0c2f2cf` (`main`). Scope `advisor/gemini/` kept by contract.*

## Actionable Summary

At the configured defaults (`300 s` cadence, `24 h` retention -> `N = 288` snapshots/camera in steady state, `src/findsee/config.py:139-142`), `1280x720` JPEGs at `Q = 85` occupy **`~25-51 MiB/camera/day`** (`~37 MiB` typical, well below `< 100 MiB/camera/day`), whereas OpenCV's default `Q = 95` reaches **`~51-113 MiB/camera/day`** (risking ceiling exceedance on textured rooms) and a `60 s` sensitivity cadence (`N = 1,440`) reaches **`~127-253 MiB`** even at `Q = 85` (`A-006`, `Decision: USER`). For `B-03`, Part A should implement **Layout A — per-snapshot JPEGs in `get_snapshots_dir()` indexed by a SQLite WAL database (`get_runtime_data_dir() / "memory.sqlite3"`)** rather than JSONL (`O(N * D)` rewrite on every prune + Windows `WinError 32` lock hazard) or single-DB JPEG BLOBs (breaks `Snapshot.path: Path` and retains deleted home photos in unvacuumed freelist pages unless blocking `50-300 ms` `VACUUM` runs). Layout A keeps `record()`, `last_seen(item)`, and single-tick `prune()` at **`~0.1-3.5 ms` (`<< 10 ms`)** with crash-safe multi-thread/process concurrency and clean NTFS privacy deletion (`A-005`, high confidence; simulation probe in `advisor/gemini/tmp/probe_p2_memory_store_sim.py`).

---

## 1. Workload Variables, Growth Law, and Daily Disk Footprint

- **Interfaces & defaults** `[Verified at docs/project/ARCHITECTURE.md:80-84,105-107, src/findsee/types.py:143-268, src/findsee/config.py:61-65,89-97,136-142,184-194]`:
  - `Snapshot(path: Path, taken_at: datetime, location: str, camera_id: str)` (`types.py:144`) — `path` is a required `Path` under git-ignored `data/runtime/snapshots/` (`.gitignore:30`, `DATA_POLICY.md:28`).
  - `Detection(label: str, score: float, box: tuple[int, int, int, int])` (`types.py:192`) — `I = 7` canonical items in `TARGET_ITEMS`, `DEFAULT_DETECTION_SCORE_THRESHOLD = 0.30`, `D in [0, 20]` detections/snapshot (`D_typ ~= 5`).
  - Cadence `Delta_t = 300 s` default (`60 s` sensitivity); retention `R = 24 h = 86,400 s`; cameras `C in {1, 2}`.
- **Growth law & steady state** `[Derived]`:
  - Unpruned growth rate: `r = 86,400 / Delta_t` files/camera/day (`288` at `300 s`; `1,440` at `60 s`).
  - Steady-state active count under periodic pruning every `Delta_t`: `N(t) = min(floor(t / Delta_t) + 1, floor(R / Delta_t))` -> **`N = 288` files/camera** (`576` for `C = 2`) at `300 s`; **`N = 1,440` files/camera** (`2,880` for `C = 2`) at `60 s` (`+1` transient file between `record()` and `prune()`).
- **Disk bytes per unit and per day (`1280x720` BGR `2.637 MiB` raw + 4 KiB NTFS cluster slack `~2 KiB` avg)** `[Derived cost model; synthetic check in simulation probe_p2_memory_store_sim.py]`:

| JPEG Quality `Q` | Typical / Range per Snapshot | `1` cam, `300 s` (`N=288`) | `2` cams, `300 s` (`N=576`) | `1` cam, `60 s` (`N=1,440`) | Fits `< 100 MiB/cam/day`? | Mode 2 `"放大看"` ROI impact (`T-6` §2) |
|---:|---:|---:|---:|---:|---|---|
| `Q = 95` (`cv2` default) | `~260 KiB` (`180-400 KiB`) | `73.1 MiB` (`50.6-112.5`) | `146.3 MiB` (`101-225`) | `365.6 MiB` (`253-563`) | **Borderline at `300 s` (textured rooms > 100 MiB); NO at `60 s`** | Minimal DCT ringing |
| **`Q = 85` (recommended)** | **`~130 KiB` (`90-180 KiB`)** | **`36.6 MiB` (`25.3-50.6`)** | **`73.1 MiB` (`50.6-101`)** | `182.8 MiB` (`127-253`) | **YES at `300 s` (`~2x` headroom); NO at `60 s`** | Clean strokes for `crop_box` |
| `Q = 75` | `~85 KiB` (`60-120 KiB`) | `23.9 MiB` (`16.9-33.8`) | `47.8 MiB` (`33.8-67.5`) | `119.5 MiB` (`84-169`) | YES at `300 s`; **NO at `60 s` upper half** | `8x8` mosquito noise amplified by `unsharp_mask` + `binary_dark` |

- **Metadata share** `[Derived]`: At `~150-300 B/detection`, `N = 288, D = 5` (`1,440` rows) occupies **`~0.25-0.45 MiB`** (`< 1.2%` of JPEG bytes); even at `N = 2,880, D = 20` (`57,600` rows) metadata is **`~9-16 MiB`**. Disk footprint is `> 98%` JPEG bytes.
- **Git repository growth** `[Verified at .gitignore:29-31]`: `data/runtime/` is git-ignored -> **`0` tracked bytes** in git.

---

## 2. On-Disk Layout Comparison (`record`, `last_seen`, `prune`, Crash & Privacy)

`docs/project/WORK_SPLIT.md:26` leaves `"SQLite or JSON lines"` open. Comparing the three candidate layouts on Windows 10 NTFS SSD (`N in [288, 2880]`, `D in [0, 20]`):

| Criterion | **Layout A: Per-Snapshot JPEG + SQLite WAL Index (Recommended)** | **Layout B: Per-Snapshot JPEG + Append-Only JSONL** | **Layout C: Single SQLite DB Storing JPEG BLOBs** |
|---|---|---|---|
| **`ARCHITECTURE.md` contract** | Preserves `Snapshot.path: Path` (`types.py:158`) directly for `AppController` & VLM crop | Preserves `Snapshot.path: Path` | **Breaks `Snapshot.path: Path`** unless temp JPEGs are materialized on query (`Decision: USER`) |
| **`take_snapshot` + `record` time** | JPEG encode/write (`~2-5 ms` off UI thread) + 1 WAL tx (`1` snapshot + `D` detections): **`O(D log N)`, `~0.3-1.5 ms` DB** | JPEG encode/write + 1 UTF-8 line append + `flush`: `O(D)`, `~0.2-0.8 ms` (`+1-4 ms` if `os.fsync`) | `INSERT` `130-260 KiB` BLOB into DB + WAL copy (`2x` write amplification): `~2-8 ms` + checkpoint spikes |
| **`last_seen(item)` cold / warm** | Composite B-tree seek `LIMIT 1`: **`O(log(N*D))`, `~0.05-0.4 ms` cold & warm** | Scan: **`O(M*D)`, `~2-25 ms`** (grows if prune lags); warm `dict`: `< 0.02 ms` **in-process only** (stale across processes) | `O(log(N*D))` + `130 KiB` BLOB read (`~0.3-1.5 ms`) |
| **`prune(older_than)` (`K=1` tick / `K=288` wake)** | SQLite `DELETE` (`~0.2-1.0 ms`) + NTFS `unlink`: **`~0.4-1.5 ms` (`K=1`)**; `K=288` wake unlinks `~40-120 ms` unless chunked/backgrounded | **Rewrites entire `N`-line JSONL to `.tmp` + `os.replace` on EVERY prune (`O(N*D)`, `~2-20 ms`)**; **`os.replace` raises `PermissionError` (`WinError 32`) on Windows if any reader holds file open!** | `DELETE` marks pages free in `< 2 ms`, **retaining deleted home photos on disk** unless `VACUUM` rewrites `37-365 MiB` (**`50-300 ms`, violates `< 10 ms`**) |
| **Crash safety & concurrency** | ACID WAL (`synchronous=NORMAL`); **lock-free concurrent UI readers during background capture writes** across threads & processes | Crash mid-append leaves torn trailing JSON line; requires in-process `Lock`; unsafe across separate capture/UI processes | ACID, but large WAL checkpoints block writers |
| **`DATA_POLICY.md` privacy deletion** | `DELETE` removes index rows immediately; NTFS `unlink` frees JPEG clusters to OS immediately | Same for JPEGs, plus full JSONL rewrite removes metadata | **Fails clean deletion without `VACUUM` or `secure_delete=ON` (`O(deleted_bytes)` zero-fill)** |

---

## 3. Recommended `B-03` Specification & I/O Guardrails (`A-005`, `A-006`)

1. **Dynamic path resolution (`A-015` continuity)** `[Verified at src/findsee/config.py:157-194]`:
   - Resolve `snapshots_dir = get_snapshots_dir()` and `db_path = get_runtime_data_dir() / "memory.sqlite3"` **at `MemoryStore.__init__` / `take_snapshot` call time** (never bind import-time `SNAPSHOTS_DIR` in default arg values). Store `rel_path` relative to `snapshots_dir` in SQLite and reconstruct `Snapshot(path=snapshots_dir / rel_path, ...)` on read.
2. **Collision-proof exclusive `take_snapshot` I/O (`ARCHITECTURE.md:105`)**:
   - Encode in memory via `cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])` (`~1.5-3.5 ms` at `1280x720`), then write with microsecond UTC stamp `<YYYYMMDDTHHMMSS_ffffffZ>_<camera_id>.jpg` (plus monotonic counter retry if called twice in `1 us`) using exclusive binary mode `"xb"` (`FileExistsError` never overwrites). Flush & close JPEG **before** `MemoryStore.record()` commits SQLite so readers never observe a `Sighting` whose file is missing or partial.
3. **Exact SQLite schema & tie-breaking (`AGENT_ADVISOR.md` Audit #2)**:
   - Pragmas on open: `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;`.
   - Store `taken_at_us INTEGER NOT NULL` (UTC epoch microseconds) + `tz_offset_min` or ISO string so ordering is exact integer comparison (immune to mixed `+00:00` vs `+08:00` string lexicographic bugs!).
   - Index `CREATE INDEX idx_detections_lookup ON detections(label, taken_at_us DESC, score DESC, id DESC);`.
   - **`last_seen(item)` query**: Filter `WHERE d.label = ? AND d.score >= ? AND d.taken_at_us >= ?` (`cutoff_us = now_us - retention_us`) `ORDER BY d.taken_at_us DESC, d.score DESC, d.id DESC LIMIT 1`. Filtering `taken_at_us >= cutoff_us` inside `last_seen` guarantees **zero stale sightings are ever returned** even if `prune()` has not run yet, and breaks ties deterministically by highest confidence score.
4. **Two-phase crash-safe `prune(older_than)` + bounded orphan sweep (`< 10 ms` guarantee)**:
   - Step 1: `SELECT id, rel_path FROM snapshots WHERE taken_at_us < ?`, then `DELETE FROM snapshots WHERE taken_at_us < ?` (`ON DELETE CASCADE` removes `detections`) and `COMMIT` **before** unlinking files, so concurrent `last_seen()` / `"放大看"` never receives a path about to be unlinked.
   - Step 2: Unlink expired `rel_path` files (`missing_ok=True`). Run periodic `prune()` on the **background capture timer thread** (never inside `last_seen()` on the UI thread); after laptop sleep/wake (`K = 288..1,440` expired files), unlinking on the background thread or in batches (`<= 16` files/tick ~= `4 ms`) keeps interactive calls `< 10 ms`.
   - Step 3 (Crash-orphan sweep): On `MemoryStore` startup and once per hour on the capture thread, scan `snapshots_dir.glob("*.jpg")` (`<= 2,880` entries, `< 2 ms` `os.scandir`) and unlink any file absent from `snapshots` whose `mtime` predates `now - max(60s, retention)` so a crash between `take_snapshot` and `record()` or between Step 1 and Step 2 never leaks unpruned home photos (`DATA_POLICY.md:38-39`).
5. **Equivalence class & probe**:
   - `B-03` store layout (`A-005`) is a new implementation matching frozen `ARCHITECTURE.md:80-84,105-107` signatures (`Identical` contract). Setting default JPEG quality (`Q = 85..90`) or altering `300 s` cadence / `24 h` retention (`A-006`) alters image bytes/retention and is **`Decision: USER`** (Charter §8).
   - **Simulation probe for MAIN**: `conda run -n findsee --no-capture-output python advisor/gemini/tmp/probe_p2_memory_store_sim.py` (**simulation** — imports zero project code, cleans `advisor/gemini/tmp/_scratch_p2_sim/` on exit). Pre-registered check: confirm Layout A `record` (DB), warm/cold `last_seen`, and `K = 1` `prune` p90 `< 10.0 ms`, and Layout C `VACUUM` `> 10.0 ms`.

---

## 4. Not Worth Doing

1. **Date/hour subdirectories (`snapshots/YYYY-MM-DD/HH/`)**: At `288-2,880` files, NTFS B-tree directories resolve lookups/unlinks in `< 0.3 ms`; nested folders complicate orphan sweeps and leave empty directories behind.
2. **Custom binary/mmap ring-buffer or DuckDB/LMDB external dependency**: Adds binary corruption surface or a disallowed dependency (`Decision: USER`) when stdlib `sqlite3` WAL takes `< 1 ms` at `57,600` rows.
3. **Compressing/cropping snapshots to detected boxes only at capture time**: Destroys room context needed by Part B's `describe_location(sighting)` VLM prompt (`"在客廳茶几上，電視遙控器左邊"`, `WORK_SPLIT.md:44-45`).

---

## 5. Self-Critique

- **Least trusted number**: Real home-scene `1280x720` JPEG byte distribution (`~90-180 KiB` at `Q = 85`), because `probe_p2_memory_store_sim.py` uses synthetic geometry + Gaussian noise (`sigma = 4.5`); low-light webcam high-ISO chroma noise can inflate JPEG size by `1.4x-1.8x`.
- **Assumption that would reverse the ranking**: Only if Part A runs in a single short-lived demo script (`N <= 20` snapshots total, single thread, pruned only on exit) would JSONL tie SQLite in latency—while still losing crash-torn-line safety and Windows open-handle `os.replace` safety at ~40 lines of code difference.
- **What to measure next**: MAIN runs simulation `advisor/gemini/tmp/probe_p2_memory_store_sim.py` now, then measures real webcam JPEG sizes (`Q = 85` vs `95`) on 10 consented room snapshots when implementing `B-03`.
