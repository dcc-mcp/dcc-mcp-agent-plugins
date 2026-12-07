#!/usr/bin/env node
// The versioned npm payload owns the Python helper and canonical Skill bytes.
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const explicit = process.env.DCC_SKILLS_PYTHON;
const candidates = explicit ? [[explicit, []]] : process.platform === 'win32'
  ? [['py', ['-3']], ['python', []], ['python3', []]]
  : [['python3', []], ['python', []]];
const python = candidates.find(([command, prefix]) => {
  const check = spawnSync(command, [...prefix, '-c',
    'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'],
  { stdio: 'ignore', windowsHide: true, timeout: 5000 });
  return !check.error && check.status === 0;
});
if (!python) {
  process.stderr.write('Python 3.10+ is required; set DCC_SKILLS_PYTHON to its executable.\n');
  process.exit(1);
}
const helper = path.join(__dirname, '..', 'skills', 'dcc-cua', 'scripts', 'shared_skill_links.py');
const result = spawnSync(python[0], [...python[1], helper, ...process.argv.slice(2)],
  { stdio: 'inherit', windowsHide: true });
if (result.error) process.stderr.write(`${result.error.message}\n`);
process.exit(result.status === null ? 1 : result.status);
