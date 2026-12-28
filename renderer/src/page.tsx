/** The page the engine opens in Chrome: draws a scene frame by frame and hands each one over, raw. See docs/RENDERER.md. */
import type {ThreadGeneratorFactory} from '@revideo/core';
import {Color, Logger, PlaybackManager, PlaybackState, PlaybackStatus, SharedWebGLContext, Stage, Vector2} from '@revideo/core';
import type {View2D} from '@revideo/2d';
import {makeScene2D} from '@revideo/2d';
import {scenes} from './scenes';

export interface Job {
  scene: string;
  width: number;
  height: number;
  fps: number;
  frames: number[];                                  // the numbers of the frames wanted, in order
  background: string | null;                         // null: transparent
  fonts: {family: string; url: string}[];
  data: Record<string, unknown>;
}

const send = async (path: string, body: BodyInit) => {
  const answer = await fetch(path, {method: 'POST', body});
  if (!answer.ok) throw new Error(`the engine did not take ${path}`);
};

async function draw(job: Job): Promise<void> {
  const make = scenes[job.scene] as ThreadGeneratorFactory<View2D> | undefined;
  if (!make) throw new Error(`there is no scene '${job.scene}'`);
  for (const {family, url} of job.fonts) {
    try { document.fonts.add(await new FontFace(JSON.stringify(family), `url(${url})`).load()); }
    catch { throw new Error(`the font '${family}' cannot be read`); }
  }

  const playback = new PlaybackManager(), status = new PlaybackStatus(playback), stage = new Stage(), logger = new Logger();
  let wrong = '';
  logger.onLogged.subscribe(entry => { if (entry.level === 'error') wrong ||= entry.message; });
  const size = new Vector2(job.width, job.height), look = {size, resolutionScale: 1};
  const description: any = makeScene2D(job.scene, make);
  const scene = new description.klass({...description, ...look, playback: status, logger, sharedWebGLContext: new SharedWebGLContext(logger), experimentalFeatures: false});
  playback.setup([scene]);
  stage.configure({...look, colorSpace: 'srgb', background: job.background === null ? null : new Color(job.background)});
  playback.fps = job.fps;
  playback.state = PlaybackState.Rendering;
  scene.reload(look);
  scene.variables.updateSignals(job.data);
  await playback.recalculate();
  await playback.reset();
  await playback.seek(0);

  // read from a canvas of its own that lives in memory: from the one that is drawn it takes three times as long
  const flat = document.createElement('canvas');
  flat.width = job.width;
  flat.height = job.height;
  const paper = flat.getContext('2d', {willReadFrequently: true, alpha: job.background === null})!;
  let at = 0, sent = Promise.resolve();
  for (const wanted of job.frames) {
    for (; at < wanted && !playback.finished; at++) await playback.progress();       // (after its end, the last frame stays)
    await stage.render(playback.currentScene, playback.previousScene);
    if (wrong) throw new Error(wrong);
    if (job.background === null) paper.clearRect(0, 0, job.width, job.height);
    paper.drawImage(stage.finalBuffer, 0, 0);
    const pixels = paper.getImageData(0, 0, job.width, job.height).data;
    await sent;
    sent = send('/frame', new Blob([pixels]));                                       // a Blob: fifteen times faster than the bare bytes
  }
  await sent;
}

fetch('/here').catch(() => {});                          // never answered: when it closes, the engine knows this page is gone
fetch('/job').then(answer => answer.json()).then(draw)
  .then(() => send('/done', ''), error => send('/failed', String(error?.message ?? error).slice(0, 2000)));
