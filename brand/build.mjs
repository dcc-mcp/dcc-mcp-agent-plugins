// Offline art export only. Packaging uses the checked-in PNGs.
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';

if (!process.argv[2]) throw new Error('Pass the root of the artwork checkout');
const artwork = resolve(process.argv[2]);
const { Resvg } = createRequire(resolve(artwork, 'package.json'))('@resvg/resvg-js');
const read = name => readFileSync(resolve(artwork, 'studio', name), 'utf8');
const { color, theme } = JSON.parse(read('system.json'));
const write = (name, data) => writeFileSync(new URL(name, import.meta.url), data);
const png = svg => new Resvg(svg, { font: { loadSystemFonts: false } }).render().asPng();
const assets = '../plugins/dcc-mcp/assets/';
const footer = 'DIGITAL CONTENT CREATION | AGENT PLUGINS | MODEL CONTEXT PROTOCOL';

// Studio's 32-unit capital grid (tools/identity.mjs), extended for this footer.
// Outlines keep the same spacing on machines without the design fonts.
const letters = {
  A: [30, 'M1 32L13 0H17L29 32M6 22H24'],
  C: [28, 'M26 5C21 -2 1 -4 1 16S21 34 26 27'],
  D: [28, 'M2 0H11C33 0 33 32 11 32H2Z'],
  E: [25, 'M23 0H2V32H23M2 15H19'],
  G: [30, 'M26 5C21 -2 1 -4 1 16S22 34 27 28V18H16'],
  I: [6, 'M3 0V32'],
  L: [23, 'M2 0V32H23'],
  M: [36, 'M2 32V0H4L18 21L32 0H34V32'],
  N: [31, 'M2 32V0H4L27 32H29V0'],
  O: [31, 'M16 0C-4 0 -4 32 16 32S36 0 16 0Z'],
  P: [26, 'M2 32V0H14C29 0 29 19 14 19H2'],
  R: [27, 'M2 32V0H14C29 0 29 19 14 19H2M15 19L26 32'],
  S: [26, 'M24 4C18 -2 2 -2 2 7C2 18 24 12 24 24C24 34 7 34 1 28'],
  T: [27, 'M0 0H27M13.5 0V32'],
  U: [29, 'M2 0V19C2 37 27 37 27 19V0'],
  X: [29, 'M1 0L28 32M28 0L1 32'],
  '|': [9, 'M4 -5V37'],
};

function caption(palette) {
  const inks = [palette.text, palette.success, palette.action];
  let x = 0;
  const words = footer.split(' | ').map((text, index) => {
    const strokes = [...text].map(char => {
      if (char === ' ') { x += 16; return ''; }
      const [width, path] = letters[char];
      const glyph = `<path transform="translate(${x})" d="${path}"/>`;
      x += width + 10;
      return glyph;
    });
    if (index < 2) {
      x += 26;
      strokes.push(`<path stroke="${palette.secondary}" transform="translate(${x})" d="${letters['|'][1]}"/>`);
      x += 45;
    }
    return `<g stroke="${inks[index]}">${strokes.join('')}</g>`;
  });
  return `<g aria-label="${footer}" transform="translate(78 481) scale(${1044 / (x - 10)} .54)" fill="none" stroke-width="6.8" stroke-linejoin="round">${words.join('\n')}</g>`;
}

function mark(id, source, x, y, scale) {
  const paths = read(`brand/${source}.svg`).split('</title>')[1].split('</svg>')[0].trim();
  return `<g id="${id}" transform="translate(${x} ${y}) scale(${scale})" stroke-linejoin="round" stroke-linecap="round">${paths}</g>`;
}

function distribution(rail, ports, y, radius, stroke, fill, width) {
  const nodes = ports.map(x => `<circle cx="${x}" cy="${y}" r="${radius}"/>`);
  return `<g data-capability-motif="four-port-distribution" stroke="${stroke}" stroke-width="${width}" fill="${fill}">
  <path fill="none" stroke-linecap="round" d="${rail}"/>
  ${nodes.join('\n  ')}
</g>`;
}

function lockup(mode) {
  const palette = theme[mode];
  const paper = mode === 'dark' ? palette.canvas : palette.panel;
  const rail = 'M423 346H806Q850 346 850 390M491 346Q535 346 535 390M596 346Q640 346 640 390M701 346Q745 346 745 390';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="560" viewBox="0 0 1200 560" role="img" aria-label="DCC-MCP · AGENT PLUGINS">
<title>DCC-MCP · AGENT PLUGINS</title>
<desc>${footer}</desc>
<rect width="1200" height="560" rx="24" fill="${paper}"/>
${mark('family', 'family/dcc-mcp-wordmark-' + mode, 87, 50, 2.86)}
${mark('buddy', 'buddy/mark-' + mode, 314, 296, 1.16)}
${distribution(rail, [535, 640, 745, 850], 394, 13, palette.success, paper, 8)}
${caption(palette)}
</svg>\n`;
}

const icon = `<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
<rect width="512" height="512" rx="112" fill="${color.ink}"/>
${mark('family', 'family/mark-dark', 39, 35, 3.12)}
${mark('buddy', 'buddy/mark-dark', 315, 106, 1.6)}
${distribution('M184 297V306Q184 344 140 344Q96 344 96 398M184 306Q184 344 228 344H372Q416 344 416 398M184 306C184 355 203 337 203 398M265 344Q309 344 309 398', [96, 203, 309, 416], 402, 18, theme.dark.success, color.ink, 16)}
</svg>`;

const light = lockup('light');
write('dcc-mcp-agent-plugins.svg', light);
write(assets + 'logo.png', png(light));
write(assets + 'logo-dark.png', png(lockup('dark')));
write(assets + 'icon.png', png(icon));
