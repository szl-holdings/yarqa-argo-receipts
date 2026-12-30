# Publishing the Argo demo

The read-only workflow checks pull requests against the running Space, then checks
the deployed files and Linux receipt on main, daily, and on manual dispatch. It
does not receive an upload credential. A PR plan can legitimately include changes.
A main check succeeds only once the deployed projection and live receipt match.

Space README.md comes from HF_SPACE_README.md. The GitHub overview, .github/
and ops/ remain repository-only. Hugging Face owns .gitattributes. All other
tracked regular files are compared as Git blobs, including the public Argo data.
The checker rejects symlinks, submodules, incomplete inventories and LFS entries.
There is no deletion or force-push mode.

In a reviewed checkout of the new main commit, with Python 3.12 and Git:

    python -m unittest discover -s ops
    python ops/space_sync.py --base "$(git rev-parse HEAD^1)"

Review the printed path list, including any new files. For a release, use a
trusted operator environment with huggingface_hub installed and an existing
login authorized to write this Space. Supply the full Space commit observed
in the plan. Do not put tokens on the command line.

    python ops/space_sync.py --base "$(git rev-parse HEAD^1)" --publish-to-parent "$SPACE_COMMIT"

The publisher reads bytes from the Git objects, verifies main, and performs
one parent-guarded Hub commit. Once the Space finishes rebuilding, run:

    python ops/space_sync.py

A failed or interrupted upload can have succeeded on the Hub. Inspect the
current Hub revision before retrying. If there is unexpected drift, compare
the two immutable trees and reconcile the source through review. Never
silently reset the Space. A rollback needs a reviewed revert and verification
of the previous source and working runtime. A broken build may require manual
recovery from the last known good Space revision before the verifier can run.

The reference digest belongs to the pinned Linux CPU demo only. A receipt
change requires an explicit review of inputs, pipeline and reference results.
Agreement does not establish the freshness of separately captured live data.

## Offline control-size regression

The main page's buttons, button links, query chips, audience tabs and text input
share a 44-by-44 CSS-pixel minimum, including desktop and coarse-pointer layouts.
The control-size check renders the actual page and styles plus representative
dynamic controls in an isolated browser, with all network requests blocked:

    python ops/check_responsive_controls.py

It requires Python Playwright and its Chromium installation. An existing browser
binary can be selected explicitly with `--chromium /path/to/chromium`; no server,
pipeline, model or live ocean-source request is needed. The browser check is
optional tooling, separate from the pinned CPU demo environment and its tests.

The check covers nine viewport sizes with mouse and touch pointers, visible
keyboard focus, native disabled behavior, wrapping long labels, and viewport
containment. Its negative control renders a real 40-pixel button and requires
rejection. It checks control geometry only: it does not qualify backend actions,
WebGL, live deployment parity or all accessibility requirements. Scrollable data
tables, clipped metadata and the separate estate monitor remain independent
follow-up work; this change does not mark the whole surface responsive or ready
for production.
