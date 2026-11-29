# Repeatable backpack modeling

Rebuild the three showcase backpacks as editable geometry in Blender, Maya, or
3ds Max. The installed `dcc-mcp` skill includes the batch runner, recipe,
[native verification guide](backpack-modeling/references/rebuild.md), and
[hard-surface A/B guide](backpack-modeling/references/hard-surface.md) with its
Blender fixture. The [source manifest](backpack-modeling/source.json) pins the
exact DCC-CUA commit and file hashes. Run the bundled files directly from the
skill installation.

For a hand-built demonstration, use the [native UI plan and workflow index](backpack-modeling/references/native-ui.md).
Observe the current modeling context, group known toolbar actions and shortcuts into a bounded CUA plan, and verify each geometry milestone in the application. The installed index compiler takes reviewed operation notes from multiple DCCs and writes a separate version- and mode-scoped knowledge root for each profile.

From a writable workspace, use Python 3.10 or newer and replace the example
script path with the installed path. Choose a new output directory.

```bash
python "/path/to/installed/dcc-mcp/references/backpack-modeling/scripts/run.py" --help
python "/path/to/installed/dcc-mcp/references/backpack-modeling/scripts/run.py" blender --executable blender --output backpack-build
```

For Maya, use `maya` with `mayapy`. For 3ds Max on Windows, use `max` with
`3dsmaxbatch`. Use the full executable path if the binary is outside `PATH`.
Follow the bundled host-specific instructions and check the saved
scene and its independent reopen receipt before reporting completion.

Run the hard-surface guide's commands from the bundled recipe directory so
its `scripts/` paths resolve in this installation.

```bash
cd "/path/to/installed/dcc-mcp/references/backpack-modeling"
```

For a recorded application UI run, follow the project-owned
[cua-cli skill](https://github.com/dcc-mcp/dcc-cua/tree/main/skills/cua-cli).
Keep one authorized exact-window task for delivery and confirm the result with
application readback. If delivery is uncertain, inspect that document before
sending further input.
