# Multi-step DCC workflow with an approval gate (preview)

This is an **optional preview** of one way to combine released DCC-MCP control,
scoped application UI, the DCC Buddy status bridge, and an external task/approval
control plane. It is not a new Skill, does not add a command, and is not packaged
PC8 acceptance evidence. Do not treat this document as proof that approvals or
late-attach events work in a packaged desktop release.

Use this reference only for a task that genuinely spans more than one step and
needs a human approval between a native DCC change and a dependent follow-up,
for example "prepare a Maya/Blender scene, wait for approval, then apply the next
change to the same scene after reconnecting."

## Authority and boundaries

- **Live MCP/API first.** Discover tools with `dccmcp search`/`describe` and act
  on the live instance through `dccmcp call`. UI automation is a fallback for a
  semantic capability the typed tools do not expose.
- **Exact PID/HWND only for scoped UI.** The unbound discovery phase uses
  runtime-advertised `list_apps`/`list_windows` metadata without capturing pixels
  or sending input. Before the first application-window observation or input,
  attest `provider=dcc-cua runtime=<version> pid=<exact-pid> hwnd=<exact-hwnd>`.
  Bind an existing exact target; do not launch a replacement DCC or grant
  desktop-wide input. Keep one `dcc-cua` task from `start_task` to `stop_task`
  for any state-dependent UI action, with fresh observation before each action
  and a post-action readback. See [UI workflows](UI_WORKFLOWS.md).
- **DCC Buddy is observability only.** Released `dcc-buddy` 0.2.2 streams
  Protocol v2 `Status`/`Orav` updates through `\\.\pipe\dcc-buddy-v1` (or
  `~/.dcc-mcp/buddy.sock`); Gateway, CLI, and adapter hooks degrade to a
  `< 2 ns` no-op when no daemon is running or `DCC_BUDDY_DISABLE=1`. A status
  overlay is a presence signal, not a task ID, approval, access grant, or
  acceptance result. Never drive a mutation because an overlay says so. On a
  headless/CI/SSH path, do not install or start the daemon; keep the no-op.
- **Desktop or CueMesh owns task and approval identity.** Use the authoritative
  task/approval API from the Desktop control plane or CueMesh for the task ID,
  run ID, approval ID, and decision. `dcc-buddy status --json`, a CLI stats
  session ID, a DCC-CUA UI session ID, and a DCC-MCP instance ID are *not*
  authoritative task or approval IDs. Never synthesize or substitute one for
  another. CueMesh approvals are scoped to a session/run and expire (the server
  uses a bounded approval TTL), so re-read the current decision before acting.
- **DCC-CUA #520 is still open.** Reconnecting Buddy sessions on late attach and
  emitting new browser/host observation events are candidate capabilities, not
  released behavior. Do not assume a late-attached daemon recovers prior
  sessions or that new event streams exist in the packaged build.

## Checkable result sequence

1. **Before the gate — native change.** With the same authorized instance and
   document, run a scoped `dccmcp search`/`describe`/`call` step (or the narrow
   `dcc-cua` UI action only when no typed tool exists). Read back the scene or
   document. Record the exact instance ID, document/scene identity, and the
   task/approval IDs read from Desktop/CueMesh. Preserve the original result;
   do not copy an approval or stats identifier into the DCC workspace.
2. **Request approval.** Ask for a decision through the authoritative
   Desktop/CueMesh task API. Stop and wait for the explicit decision; the Buddy
   overlay and status stream do not grant permission and do not unblock the next
   step. Keep the same task and session identity.
3. **After approval — reconnect to the same target.** Re-run `dccmcp list` and
   check the same instance/document is registered and ready. If a UI step is
   required, re-discover the exact PID/HWND and re-attest
   `provider=dcc-cua runtime=<version> pid=<exact-pid> hwnd=<exact-hwnd>` before
   any observation or input. A zero `live_instances` count does not prove the
   GUI application closed: diagnose the adapter or reattach the authorized
   target rather than launching a replacement. See
   [continuation identity](CONTINUATION.md).
4. **Apply the dependent step once.** Use fresh `search`/`describe` results and
   the same instance. Do not replay step 1 or guess a new slug. If the original
   target is unrecoverable only with explicit user agreement to an independent
   new task, start a new task/approval record rather than silently reusing IDs.
   **Treat an interrupted or lost response as result unknown, never as failure.**
   If a `dccmcp call` returns an error, times out, or the connection drops after
   it was sent, the DCC may already have applied the change, and the original
   request may still be running. A client-side timeout or disconnect does not
   prove cancellation: for example, cancelling work in Maya requires the running
   task to acknowledge the cancel, so a timed-out request can still finish and
   write afterwards. Before any retry, establish **both** conditions:
   1. **The original request has terminated and cannot write again.** Confirm
      through the host/task API that the in-flight task actually stopped (or was
      cancelled and acknowledged) — not merely that the client gave up waiting.
      Do not retry while the original request could still complete.
   2. **The target state is read back in the original session.** Reconnect to
      the same instance/document and read back the target to determine whether
      the dependent change is already present, fully or partially applied.

   Apply the step again only after both the terminated-request check and the
   readback confirm the change was **not** applied. If the request may still be
   running, the readback is inconclusive, or the original session cannot be
   established, stop and pause for the authoritative Desktop/CueMesh owner
   instead of issuing a second mutation; never replay on a fresh session or
   task ID.
5. **Verify the original-session result.** Read back the resulting scene or
   document on that same instance and record it against the original
   task/approval IDs. One approval yields one dependent mutation; a duplicate
   action, a second instance, or a new task ID is a failure of this flow, not a
   retry. Keep the DCC workspace state and immutable FileRef evidence separate
   from this workflow: a FileRef is a versioned artifact reference, not an
   approval or a task identity. See
   [CLI cheatsheet](CLI_CHEATSHEET.md#publish-dcc-filerefs-for-review).

## What this preview does not prove

- No packaged PC8 desktop acceptance: this document is guidance composed from
  released components, not a tested end-to-end desktop approval run.
- No foreground Blender launch and no Buddy install on a headless path; approval
  and late-attach behavior there remain candidate until DCC-CUA #520 lands in a
  release.
- No automatic fallback for missing direct discovery (CLI #34 is unreleased).
  See [CLI cheatsheet](CLI_CHEATSHEET.md#direct-discovery-on-released-cli-0234).
