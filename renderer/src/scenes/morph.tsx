/** A drawing that becomes another one, piece by piece. data: moves (what each piece does, in the order they are painted). */
import type {View2D} from '@revideo/2d';
import {Path} from '@revideo/2d';
import {all, Color, createRef, easeInCubic, easeInOutCubic, easeOutCubic, linear, useScene, waitFor} from '@revideo/core';

/** Pixels from the middle of the picture. A piece without `from` grows out of its middle; one without `to` shrinks into it. */
interface Move {
  from: string | null;
  to: string | null;
  middle: [number, number];
  color: [string, string];
  lit: [string, string];                             // the same two with light on them: it changes from one to the other there
  width: [number, number];                           // of its stroke; 0: it is a fill
  alpha: [number, number];
  at: number;                                        // seconds
  long: number;
}

const GLOW = [0.3, 0.72];                            // shares of its way in which a piece lights up and cools down

export default function* (view: View2D) {
  const moves = useScene().variables.get<Move[]>('moves', [])();
  yield* all(...moves.map(move => piece(view, move)));
}

function* piece(view: View2D, {from, to, middle: [x, y], color, lit, width, alpha, at, long}: Move) {
  const path = createRef<Path>(), line = width[0] > 0 || width[1] > 0;
  view.add(<Path ref={path} data={from ?? to ?? ''} lineWidth={width[0]} lineCap={'round'} lineJoin={'round'} opacity={alpha[0]}
    fill={line ? null : color[0]} stroke={line ? color[0] : null} />);
  const node = path();
  const small = {scale: 0, position: [x, y] as [number, number]}, full = {scale: 1, position: [0, 0] as [number, number]};
  if (from === null) { node.scale(small.scale); node.position(small.position); }
  const inks = (_from: unknown, _to: unknown, p: number) => p < 0.5
    ? Color.lerp(color[0], lit[0], Math.max(p - GLOW[0], 0) / (0.5 - GLOW[0]), 'oklab')
    : Color.lerp(lit[1], color[1], Math.min((p - 0.5) / (GLOW[1] - 0.5), 1), 'oklab');
  yield* waitFor(at);
  if (from !== null && to !== null) {
    yield* all(node.data(to, long, easeInOutCubic), node.lineWidth(width[1], long), node.opacity(alpha[1], long, p => (p < 0.5 ? 0 : 1)),
      line ? node.stroke(color[1], long, linear, inks) : node.fill(color[1], long, linear, inks));
    return;
  }
  const end = from === null ? full : small, ease = from === null ? easeOutCubic : easeInCubic;
  yield* all(node.scale(end.scale, long, ease), node.position(end.position, long, ease));
}
