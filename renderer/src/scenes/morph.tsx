/** A drawing that becomes another one, piece by piece. data: moves (what each piece does, in the order they are painted). */
import type {View2D} from '@revideo/2d';
import {Path} from '@revideo/2d';
import {all, createRef, easeInCubic, easeInOutCubic, easeOutCubic, useScene, waitFor} from '@revideo/core';

/** Pixels from the middle of the picture. A piece without `from` grows out of its middle; one without `to` shrinks into it. */
interface Move {
  from: string | null;
  to: string | null;
  middle: [number, number];
  color: [string, string];
  width: [number, number];                           // of its stroke; 0: it is a fill
  alpha: [number, number];
  at: number;                                        // seconds
  long: number;
}

export default function* (view: View2D) {
  const moves = useScene().variables.get<Move[]>('moves', [])();
  yield* all(...moves.map(move => piece(view, move)));
}

function* piece(view: View2D, {from, to, middle: [x, y], color, width, alpha, at, long}: Move) {
  const path = createRef<Path>(), line = width[0] > 0 || width[1] > 0;
  view.add(<Path ref={path} data={from ?? to ?? ''} lineWidth={width[0]} lineCap={'round'} lineJoin={'round'} opacity={alpha[0]}
    fill={line ? null : color[0]} stroke={line ? color[0] : null} />);
  const node = path();
  const small = {scale: 0, position: [x, y] as [number, number]}, full = {scale: 1, position: [0, 0] as [number, number]};
  if (from === null) { node.scale(small.scale); node.position(small.position); }
  yield* waitFor(at);
  if (from !== null && to !== null) {
    yield* all(node.data(to, long, easeInOutCubic), node.lineWidth(width[1], long), node.opacity(alpha[1], long),
      line ? node.stroke(color[1], long) : node.fill(color[1], long));
    return;
  }
  const end = from === null ? full : small, ease = from === null ? easeOutCubic : easeInCubic;
  yield* all(node.scale(end.scale, long, ease), node.position(end.position, long, ease));
}
