# Repository development tools

These tools run from a trusted repository checkout. The published Skills use
the independently installed CLI and accept local tutorial evidence.

- The release workflow uses `dcc_gateway.py install-cli` to verify the pinned CLI
  against its official manifest. Use `check_cli.py` to check a development
  installation and its gateway.
- Run `uv run scripts/development/read_tutorial.py --help` from the repository
  root for the optional public-video evidence collector. Review the source URL,
  local destination and requested frames before collecting evidence. The
  collector uses the pinned yt-dlp dependency, and frame extraction also
  requires FFmpeg and ffprobe.
- Run `python scripts/development/validate_skill_dir.py /absolute/path/to/skill`
  with Core installed for schema validation and the optional import adoption
  lint. The distributed validation tool performs Core schema validation.
