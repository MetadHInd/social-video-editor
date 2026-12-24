# Revideo, trimmed

A copy of the packages `core` and `2d` of [Revideo](https://github.com/midrender/revideo) 0.11.0, commit
`a0b158b6a1ad10e595b3df93fd05ade58ffe90da`, under the MIT license in [LICENSE](LICENSE). It is kept here, pinned, by this project.

What was taken out, because the engine does it or does not use it:

- `core`: the renderer, the player, the exporters, the plugins and the project (`renderer/src/page.tsx` drives the scene instead).
- `2d`: the editor, the tests and the nodes `Video`, `Audio`, `Media`, `Rive`, `Latex` and `CodeBlock`.
- Everything else of the repository: telemetry, server, FFmpeg wrapper, command line, player and examples.

What was changed: `AssetInfo` lives in `core/src/scenes/Scene.ts`; `Scene2D` has no media; the hooks for hot reloading are gone.
