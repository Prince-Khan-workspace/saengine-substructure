# SAEngine Substructure

The engineer places and designs foundations on a plan of the columns, grid and boreholes: footings, rafts, piles, pile caps and tie beams. Loads come from the support reactions of the analysis, and soil capacity from the soil report or the project settings. The program also checks retaining walls, excavations, slopes, slabs on grade and machine foundations.

> **Status: first export, 0.1.0.** This repository holds the code of SAEngine Substructure: its Python modules, its screens, its tests and its program definition; the history of its files comes from [saengine](https://github.com/Prince-Khan-workspace/saengine), at commit `9ccef10e3e80`. Exported files are edited there and arrive here with the next export; this repository's own files are described in [AGENTS.md](AGENTS.md).

## Tabs

| Tab | What is on it |
| --- | --- |
| **Footings** | Foundation plan, isolated, combined and strip footings, rafts, tie beams, Size Footings, slabs on grade, machine foundations and their check results. |
| **Piles** | Pile types, pile grid and placement, axial capacity, lateral load, settlement, downdrag and static load tests. |
| **Pile Caps** | Pile layouts, cap flexure, shear and punching, group capacity and settlement, and pile loads. |
| **Retaining** | Retaining and basement walls, excavations with their walls and supports, and slopes. |

## What the code already does

These exist in the single app today and move here.

- Shows a foundation plan with columns, boreholes and foundations coloured by utilisation, beside Data and Results views. ([substructureEditor.ts](https://github.com/Prince-Khan-workspace/saengine/blob/beta/workbench/src/vs/workbench/contrib/saengineSubstructure/browser/substructureEditor.ts))
- Designs isolated, combined and strip footings and tie beams, with bearing under service combinations and strength under factored combinations. ([shallow.py](https://github.com/Prince-Khan-workspace/saengine/blob/beta/python/src/saengine/substructure/shallow.py))
- Proposes footing sizes, thicknesses and bars for the columns of an analysed model. ([sizing.py](https://github.com/Prince-Khan-workspace/saengine/blob/beta/python/src/saengine/substructure/sizing.py))
- Works out the axial capacity of a single pile at a borehole. ([piles.py](https://github.com/Prince-Khan-workspace/saengine/blob/beta/python/src/saengine/substructure/piles.py))
- Shares column loads among the piles of a group, and checks the group and its cap. ([pilecap.py](https://github.com/Prince-Khan-workspace/saengine/blob/beta/python/src/saengine/substructure/pilecap.py))
- Analyses rafts as a meshed plate on Winkler springs with OpenSees; by default the springs carry no tension. ([raft.py](https://github.com/Prince-Khan-workspace/saengine/blob/beta/python/src/saengine/substructure/raft.py))
- Designs retaining and basement walls for stability and reinforcement per metre run. ([retaining_walls.py](https://github.com/Prince-Khan-workspace/saengine/blob/beta/python/src/saengine/substructure/retaining_walls.py))
- Analyses staged excavations as an embedded wall on soil springs, with its struts, anchors and rakers, where the code pack has an excavation support table. ([excavation_support.py](https://github.com/Prince-Khan-workspace/saengine/blob/beta/python/src/saengine/substructure/excavation_support.py))
- Checks slopes on 2D sections by limit equilibrium of slices, using the methods set in the code pack. ([slope_stability.py](https://github.com/Prince-Khan-workspace/saengine/blob/beta/python/src/saengine/substructure/slope_stability.py))

## Project files

**Edits or publishes**

- 09 Substructure/substructure.json: foundations, pile types, piles, tie beams, load tests, retaining walls, excavations, slopes, slabs on grade and machine foundations
- 09 Substructure/substructure.results/summary.json and report.json: foundation check results
- 09 Substructure/exports/: files written by the foundation report and detailing tools

**Reads, never edits**

| What | From |
| --- | --- |
| Support reactions per case and the analysis model (08 FEM/model.results, model.osmodel) | [SAEngine FEM](https://github.com/Prince-Khan-workspace/saengine-fem) |
| Borehole layers, bearing, settlement and pile data (01 Soil Report/soil-report.json) | [SAEngine Soil](https://github.com/Prince-Khan-workspace/saengine-soil) |
| Column and wall positions, grid and storeys (06 BIM/bim.json) | [SAEngine 3D BIM](https://github.com/Prince-Khan-workspace/saengine-bim) |
| Object types (04 Objects/objects.json) and materials (03 Materials/materials.json) | [SAEngine Libraries](https://github.com/Prince-Khan-workspace/saengine-libraries) |
| Code pack, load combinations and foundation settings (02 Project Settings/project-settings.json) | [SAEngine Codes](https://github.com/Prince-Khan-workspace/saengine-codes) |
| Pipes and drains for the check of foundations against services (07 MEP/mep.json) | [SAEngine Plumbing](https://github.com/Prince-Khan-workspace/saengine-plumbing) |

## The work, in order

1. Move the reinforced-concrete and steel calculations used here into [SAEngine Core](https://github.com/Prince-Khan-workspace/saengine-core); this covers most of the 99 imports from FEM and design.
2. Move the soil calculations shared with the Soil program into [SAEngine Core](https://github.com/Prince-Khan-workspace/saengine-core).
3. Agree the schema of the support reactions that FEM publishes, and replace direct reads of its result files with it.
4. Publish the foundation geometry, springs and check results with a schema, so FEM, BOQ and Drawings no longer import this package.
5. Clean the editor's imports: it takes helpers from the Soil folder in 5 lines and plan drawing from the MEP folder in 1 line; the shared ones belong in [SAEngine Shell](https://github.com/Prince-Khan-workspace/saengine-shell).
6. Create the repository with file history, pin [SAEngine Core](https://github.com/Prince-Khan-workspace/saengine-core) and [SAEngine Shell](https://github.com/Prince-Khan-workspace/saengine-shell) versions, and build an installer that includes the solver and mesher needed for rafts.

## Done when

- [ ] scripts/ci/check_imports.py reports no import from substructure or the foundations_* files into another program.
- [ ] The installed program opens the Sample Frame and checks its foundations from the published reactions with no other SAEngine program installed.
- [ ] The Sample Frame's foundation checks give the same results as in the single app.
- [ ] A project without analysis results opens for editing and states that reactions are missing.

## What has to be untangled first

150 imports in this program's code reach into another program today.

| With | Imports | Repair |
| --- | ---: | --- |
| [SAEngine FEM](https://github.com/Prince-Khan-workspace/saengine-fem) | 99 | Move the shared concrete and steel calculations (section capacity, detailing rules, bars, punching, strut-and-tie, slab flexure and method selection), the check row types in design.check (25 imports), and the meshing and combination helpers into the core. Read reactions as a published result. |
| [SAEngine Soil](https://github.com/Prince-Khan-workspace/saengine-soil) | 38 | Move the bearing, settlement, pile and soil profile calculations that both programs use into the core. Read the boreholes and the engineer's soil choices from soil-report.json. |
| [SAEngine Drawings](https://github.com/Prince-Khan-workspace/saengine-drawings) | 12 | Eight import report.clauses: use saengine.codes.citations in the core instead. Move the bar schedule, cage and detailing functions used by the foundation detailing tools into the core. |
| [SAEngine Plumbing](https://github.com/Prince-Khan-workspace/saengine-plumbing) | 1 | The retaining wall design uses the concrete flexure and crack width functions of plumbing.tanks: move those functions into the core. |

<details>
<summary>Code that moves in</summary>

| Path in the single app | What |
| --- | --- |
| [`python/src/saengine/substructure`](https://github.com/Prince-Khan-workspace/saengine/tree/beta/python/src/saengine/substructure) | Foundation, pile, raft, retaining wall, excavation and slope calculations |
| [`python/src/saengine/features`](https://github.com/Prince-Khan-workspace/saengine/tree/beta/python/src/saengine/features) | Only the files named foundations_* |
| [`workbench/src/vs/workbench/contrib/saengineSubstructure`](https://github.com/Prince-Khan-workspace/saengine/tree/beta/workbench/src/vs/workbench/contrib/saengineSubstructure) | The plan, data and results editor and its data panels |
| [`python/tests`](https://github.com/Prince-Khan-workspace/saengine/tree/beta/python/tests) | Only the test_substructure_* files, test_design_footing.py, test_p1_excavation_support.py, test_pile_static.py and test_l8_geotech.py |

</details>

## Not here

- Boreholes, laboratory tests and the soil report: in [SAEngine Soil](https://github.com/Prince-Khan-workspace/saengine-soil)
- The building's analysis and support reactions: in [SAEngine FEM](https://github.com/Prince-Khan-workspace/saengine-fem)
- Design of columns and structural walls above the foundation: in [SAEngine FEM](https://github.com/Prince-Khan-workspace/saengine-fem)
- Water tank design: in [SAEngine Plumbing](https://github.com/Prince-Khan-workspace/saengine-plumbing)
- Foundation sheets and the project's bar bending schedule: in [SAEngine Drawings](https://github.com/Prince-Khan-workspace/saengine-drawings)
- Excavation and foundation quantities: in [SAEngine BOQ](https://github.com/Prince-Khan-workspace/saengine-boq)

## The suite

| | |
| --- | --- |
| Shared | [Core](https://github.com/Prince-Khan-workspace/saengine-core) · [Shell](https://github.com/Prince-Khan-workspace/saengine-shell) |
| Hub | [Hub](https://github.com/Prince-Khan-workspace/saengine-hub) |
| Setup | [Soil](https://github.com/Prince-Khan-workspace/saengine-soil) · [Codes](https://github.com/Prince-Khan-workspace/saengine-codes) · [Libraries](https://github.com/Prince-Khan-workspace/saengine-libraries) |
| Modeling | [Floor Plan](https://github.com/Prince-Khan-workspace/saengine-floorplan) · [3D BIM](https://github.com/Prince-Khan-workspace/saengine-bim) |
| MEP | [Plumbing](https://github.com/Prince-Khan-workspace/saengine-plumbing) · [HVAC](https://github.com/Prince-Khan-workspace/saengine-hvac) · [Electrical](https://github.com/Prince-Khan-workspace/saengine-electrical) · [Fire](https://github.com/Prince-Khan-workspace/saengine-fire) · [Coordination](https://github.com/Prince-Khan-workspace/saengine-coordination) |
| Analysis | [FEM](https://github.com/Prince-Khan-workspace/saengine-fem) · **Substructure** |
| Deliverables | [BOQ](https://github.com/Prince-Khan-workspace/saengine-boq) · [Drawings](https://github.com/Prince-Khan-workspace/saengine-drawings) |

The programs install and run separately. They work on the same project folder.

## Licence

AGPL-3.0. See [LICENSE](LICENSE).
