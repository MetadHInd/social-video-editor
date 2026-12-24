// Packs the page and the scenes in one file, which goes with the engine: src/social_video_editor/data/renderer/page.js
// node build.mjs          writes it          node build.mjs --check   says whether it is up to date
import esbuild from 'esbuild';
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const out = fileURLToPath(new URL('../src/social_video_editor/data/renderer/page.js', import.meta.url));
const NOTICED = ['culori', 'parse-svg-path'];        // packages inside the page: each one has its notice in THIRD_PARTY_NOTICES.md
const made = await esbuild.build({
  absWorkingDir: here, entryPoints: ['src/page.tsx'], bundle: true, write: false, minify: true, format: 'iife', target: 'chrome120', charset: 'ascii',
  tsconfig: 'tsconfig.json', legalComments: 'none', metafile: true, logLevel: 'warning',
  banner: {js: '/* social-video-editor: built by renderer/build.mjs. Contains Revideo, culori and parse-svg-path (MIT): THIRD_PARTY_NOTICES.md */'},
});
const page = made.outputFiles[0].text;
const inside = Object.entries(Object.values(made.metafile.outputs)[0].inputs).filter(([file, {bytesInOutput}]) => bytesInOutput && file.includes('node_modules/'))
  .map(([file]) => file.split('node_modules/').pop().split('/').slice(0, file.split('node_modules/').pop().startsWith('@') ? 2 : 1).join('/'));
const unknown = [...new Set(inside)].filter(name => !NOTICED.includes(name));
if (unknown.length) { console.error(`without a notice in THIRD_PARTY_NOTICES.md (and in NOTICED): ${unknown.join(', ')}`); process.exit(1); }
if (process.argv.includes('--check')) {
  let kept = '';
  try { kept = readFileSync(out, 'utf8'); } catch { /* not built yet */ }
  if (kept.replaceAll('\r\n', '\n') !== page) { console.error('page.js is not up to date: run `npm run build` in renderer/'); process.exit(1); }
  console.log('page.js is up to date');
} else {
  mkdirSync(dirname(out), {recursive: true});
  writeFileSync(out, page);
  console.log(`page.js: ${(page.length / 1024).toFixed(0)} KB`);
}
