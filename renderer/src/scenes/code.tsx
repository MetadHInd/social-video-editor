/** A piece of code that turns into another one, and into another… data: steps (texts), change, hold (seconds), size, font, colors. */
import type {View2D} from '@revideo/2d';
import {Code} from '@revideo/2d';
import {createRef, easeInOutCubic, useScene, waitFor} from '@revideo/core';

/** A family as CSS wants it: between quotes unless it is one of the generic ones. */
const family = (name: string) => /^(monospace|serif|sans-serif|system-ui)$/.test(name) ? name : JSON.stringify(name);

export default function* (view: View2D) {
  const data = useScene().variables;
  const steps = data.get<string[]>('steps', [''])(), change = data.get('change', 0.8)(), hold = data.get('hold', 0.8)();
  const code = createRef<Code>();
  view.add(<Code ref={code} fontSize={data.get('size', 40)()} fontFamily={family(data.get('font', 'monospace')())} code={steps[0]} />);
  yield* waitFor(hold);
  for (const step of steps.slice(1)) {
    yield* code().code(step, change, easeInOutCubic);
    yield* waitFor(hold);
  }
}
