# C-A3 handback to Claude MAIN

E0 only, Windows CPU, conda findsee, Gradio 6.32, local weights, shared A3 edits against ebeda8b.
No human capture, camera, installs, weight downloads or git mutations. Ran the Mode 1 CLI on
127.0.0.1:7864 with FINDSEE_DATA_DIR under work/tmp/A-20261212T1527Z-codex-5cd3/data.
Verified listener PID 16648 before stopping only that PID. The conda wrapper exited 1 as expected.
No 7864 listener remained. The existing 7862 demo was left alone.

## Loopback results

Gradio client, direct handle_file(path), unique room names. Letterboxed the nine sorted web JPEGs
and repeated phone_01.jpg last, one second each at 640 x 480, 5 fps. Each codec used 50 frames.
POST upload, POST queue join, GET queue data and all five final image GETs returned HTTP 200.
Times below are single wall-clock calls including queue and client overhead. Do not compare codec
speed from these runs. The first photo call took 43.805 s including lazy loading.

| Input | Seconds on successful sequence | Status | Table rows in order (all source 照片登錄, Dec 13 local) |
|---|---:|---|---|
| phone_01.jpg | 0.523 | 已儲存，找到：杯子 | Photo 00:30:48 杯子 77% |
| mp4v MP4 | 13.599 | 取樣 10 張，儲存 3 張；找到：杯子、遙控器、手機。 | mp4v 00:31:11 杯子 70%, 遙控器 98%, 手機 95% |
| MJPG AVI | 2.141 | 取樣 10 張，儲存 3 張；找到：杯子、遙控器、手機。 | MJPG 00:31:14 杯子 71%, 遙控器 97%, 手機 95% |

Both gr.Video inputs delivered readable paths. No transcoded file observed. Original and cached
SHA-256 matched for each container. The cup answer on the phone fixture warrants checking against
annotations. These checks measure plumbing only. Browser playback was outside this HTTP test.

| Query | Seconds | Response | Image bytes |
|---|---:|---|---:|
| phone | 0.197 | 12/13 00:31 登錄的「MJPG」照片中有「手機」。 | 16184 |
| remote | 0.259 | 12/13 00:31 登錄的「MJPG」照片中有「遙控器」。 | 19564 |
| cup | 0.205 | 12/13 00:31 登錄的「MJPG」照片中有「杯子」。 | 16872 |
| keys | 0.072 | 目前找不到「鑰匙」的最近記錄，請稍後再試。 | none |

Phone handoff after cataract preset (0.123 s) returned 已轉入模式二：手機 (custom) in 0.230 s.
Original and enhanced crops returned 8202 and 13114 bytes. Initial nested video/subtitles client
payloads failed after 0.150 and 0.155 s despite HTTP 200, before application callbacks. Server error
was “Value error, The 'meta' field must be explicitly provided in the input data and be equal to
{'_type': 'gradio.FileData'}.” Direct file input resolved both. No remaining test blocker.

## Ranked review findings for lead decision

1. **High, data loss.** eval/eval_mode1_lastseen.py:491-507, 548-571. A supplied empty directory can
   acquire unrelated files during slow detector startup. Even if run_script rejects the now nonempty
   directory, finally removes its contents. Concurrent runs can delete one another's stores. Acquire
   an exclusive run-owned subdirectory and remove only that directory after successful acquisition.
2. **High, retention notice.** src/findsee/mode1/ui.py:91-99, 109-120. The notice says the video
   is never stored. Gradio cached both complete uploads even on failed validation and left both after
   PID termination (AVI 1562804 bytes, MP4 460551). DATA_POLICY permits temporary cache. Disclose
   caching before upload, distinguish it from indexed frames, and clean stale owned caches after
   interrupted sessions. Avoid blindly unlinking a callback path shared by concurrent requests.
3. **Medium, evaluation reproducibility.** eval/eval_mode1_lastseen.py:372-381,405 and
   src/findsee/mode1/backend.py:63-66,222-225. A 1439-minute capture expires if inference and
   following steps take over a minute, so identical scripts can score differently by CPU speed.
   Inject a fixed evaluation clock into retention for the run and test a simulated 61 s delay.
4. **Medium, partial persistence.** src/findsee/mode1/backend.py:156-165. If the second record
   fails, the first SQLite commit remains. A locked JPEG can interrupt the rollback loop, mask the
   original error and expose a partial result. Commit all winners in one transaction and handle
   unlink errors per path with retry markers. Test a failed second write and a locked first file.
5. **Medium, offline loading.** src/findsee/mode1/detect.py:68. CLIP receives a registry name
   instead of the checked file path. A corrupt cached file can trigger a registry download attempt.
   Verify the pinned digest, fail closed and pass the local path directly to clip.load.
6. **Medium, evidence attribution.** eval/eval_mode1_detect.py:818-821,856-858. An injected
   detector can ignore --verify clip while the record claims clip. Reject incompatible factories
   or report requested and effective verification separately, with a fake-factory regression.
7. **Low, annotation overwrite race.** scripts/annotate_mode1.py:206-209. Two concurrent init
   calls can both pass exists() and the second replace loses the first output. Use atomic
   no-overwrite publication for init, retaining replace for edits.
8. **Low, sampling.** src/findsee/mode1/backend.py:129-132. At 0.9999999 s the tolerance admits
   a frame but floor division yields -1, leaving next_sample unchanged. The next frame is sampled
   again. Clamp the increment to at least one interval and test the boundary.

Only the cache observation was reproduced live. Other findings are static review scenarios.
