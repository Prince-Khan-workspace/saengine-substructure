# Working in SAEngine Substructure

This repository is one program of the SAEngine suite. It holds the code of SAEngine Substructure: its Python modules, its screens, its tests and its program definition, with the
history of those files exported from
[saengine](https://github.com/Prince-Khan-workspace/saengine) (commit `9ccef10e3e8089c45b95907ab9c144cf15bb947e`) by
`scripts/split/export.py`.

## The branches

- **`source`** is the generated export: never edit it here. Changes to exported files are made in
  `saengine` and arrive here with the next export; the exported tree keeps that repository's
  layout.
- **`main`** merges `source` and adds this repository's own files: the README status, this file,
  CONTRIBUTING.md, `suite.lock.json` (the core and shell commits this program builds with) and
  the CI workflow.

## The rules

- A program imports the shared core and itself, never another program; the shared core imports no
  program (docs/app-split-plan.md, section 6, in `saengine`).
- A program writes only its own parts in a project, and the single values its
  `programs/substructure/program.json` names under `mayEdit`; the store and engine refuse the rest.
- The project files and the package versions are pinned in `suite.lock.json`; a new version of
  core or shell is taken by changing the pin in a commit on `main`.

## Checks

`suite.lock.json` names the core and shell commits this program builds with; CI checks its shape.
The program's own tests live in the exported `python/tests` files.

