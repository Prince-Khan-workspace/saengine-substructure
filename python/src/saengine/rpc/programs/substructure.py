# SAEngine: Structural Analysis Engine
# Copyright (C) 2026 SAEngine contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Substructure's JSON-RPC methods (registered by :mod:`saengine.rpc.host`).

- ``substructure/design`` ``{projectRoot}`` -> Run All's foundation step: footings moved in,
  minimum bars given, the checks (``saengine.substructure.run.design_foundations``; in a worker
  thread, as ``substructure/report`` and ``report/build``)
- ``substructure/report`` ``{projectRoot}`` -> the design checks of the saved substructure
- ``substructure/size`` ``{projectRoot, columns?, substructureText?}`` -> footings proposed by the
  sizing assistant (in a worker thread; the editor's unsaved substructure when given)
- ``substructure/migrate`` ``{projectRoot}`` -> the substructure with the building model's footings
- ``substructure/ensure`` ``{projectRoot}`` -> moves the footings into a placeholder substructure
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from saengine.jsonable import finite
from saengine.rpc.common import (
    _import_substructure,
    substructure_size,
    warm_tanks,
)
from saengine.rpc.common import _substructure_problem as _problem
from saengine.rpc.shared import _first_line, _read_text


def substructure_report(project_root: str) -> dict[str, Any]:
    """The design checks of the project's saved substructure (see
    ``saengine.substructure.substructure_report``), or ``{"problems"}`` when a part of the
    project cannot be read.

    The result adds ``sources``: the stamp of each part file the design reads, by part id ("" for
    a missing file), taken before the design reads them, so the part list can tell when the
    checks no longer describe the project (an edit while the design runs counts as a change)."""
    from saengine.codes.registry import recording_tables
    from saengine.substructure import substructure_report as report

    texts = _substructure_texts(project_root)
    try:
        with recording_tables() as read:
            result = report(project_root)
    except ValueError as error:
        return _problem(error)
    return {**result, "sources": substructure_sources(project_root, read, texts)}


def substructure_design(project_root: str) -> dict[str, Any]:
    """Run All's foundation step (``saengine.substructure.run.design_foundations``): moves the
    building model's footings in while the substructure is the placeholder, gives foundations
    without bars the minimum mesh (``summary["barsAdded"]``) and checks them. The same answer as
    :func:`substructure_report`, with ``sources`` taken after the bars were written (they are
    part of what was checked), or ``{"problems"}``."""
    from saengine.codes.registry import recording_tables
    from saengine.substructure.run import design_foundations

    try:
        with recording_tables() as read:
            result = design_foundations(project_root)
    except ValueError as error:
        return _problem(error)
    if result.get("problems") and result.get("foundations") is None:
        return result
    return {**result, "sources": substructure_sources(project_root, read)}


#: The part files the foundation design reads, by the part ids the workbench knows them under
#: (besides the analysis results, which the part list compares by time).
SUBSTRUCTURE_SOURCES = {
    "soil": "01 Soil Report/soil-report.json",
    "settings": "02 Project Settings/project-settings.json",
    "materials": "03 Materials/materials.json",
    "objects": "04 Objects/objects.json",
    "bim": "06 BIM/bim.json",
    "substructure": "09 Substructure/substructure.json",
}


def _substructure_texts(project_root: str) -> dict[str, str | None]:
    """The texts of :data:`SUBSTRUCTURE_SOURCES` in the project (None when missing)."""
    from pathlib import Path

    texts: dict[str, str | None] = {}
    for part, relative in SUBSTRUCTURE_SOURCES.items():
        try:
            texts[part] = (Path(project_root) / relative).read_text(encoding="utf-8")
        except OSError:
            texts[part] = None
    return texts


def substructure_sources(
    project_root: str,
    code_tables: set[str] | frozenset[str] | None = None,
    texts: dict[str, str | None] | None = None,
) -> dict[str, str]:
    """The stamp of each of :data:`SUBSTRUCTURE_SOURCES` in the project ("" when missing), of
    ``texts`` when given (read before the design). R3: with ``code_tables`` (the code pack
    tables the design read) the settings' stamp leaves out the overrides of other tables
    (:func:`saengine.project.stamps.code_settings_stamp`) and ``codeTables`` lists them, so a ramp
    slope leaves the foundation checks current."""
    from saengine.library.bim import source_stamp
    from saengine.project.stamps import CODE_TABLES_KEY, code_settings_stamp, code_tables_text

    if texts is None:
        texts = _substructure_texts(project_root)
    stamps: dict[str, str] = {}
    for part, text in texts.items():
        if text is None:
            stamps[part] = ""
        elif part == "settings" and code_tables is not None:
            stamps[part] = code_settings_stamp(text, code_tables)
        else:
            stamps[part] = source_stamp(text)
    if code_tables is not None:
        stamps[CODE_TABLES_KEY] = code_tables_text(code_tables)
    return stamps


def substructure_migrate(project_root: str) -> dict[str, Any]:
    """The saved substructure with the building model's footings added (nothing is written):
    ``{"substructure", "notes", "count"}`` or ``{"problems"}``."""
    from saengine.substructure import migrate_project

    try:
        return migrate_project(project_root)
    except (OSError, ValueError) as error:
        return _problem(error)


def substructure_ensure(project_root: str) -> dict[str, Any]:
    """Writes the building model's footings into ``substructure.json`` while it is still the
    placeholder (``saengine.project.foundation_handover.ensure_migrated``)."""
    from saengine.project.foundation_handover import ensure_migrated

    return ensure_migrated(project_root)


def substructure_pile_capacity(
    project_root: str,
    *,
    kind: str = "bored",
    head_level_mm: float = -1500.0,
    diameters_mm: list[float] | None = None,
    lengths_m: list[float] | None = None,
) -> dict[str, Any]:
    """Single-pile compression and tension capacity table by diameter and length from soil boreholes."""
    from saengine.substructure import piles

    root = Path(project_root)
    soil_text = _read_text(root / "01 Soil Report/soil-report.json")
    if not soil_text:
        return {
            "tables": [],
            "rows": [],
            "notes": ["01 Soil Report/soil-report.json not found."],
            "problems": [],
        }
    try:
        profiles, _report, probs = piles.profiles_of(soil_text)
        if not profiles:
            return {
                "tables": [],
                "rows": [],
                "notes": ["No valid boreholes in soil report."],
                "problems": probs,
            }
        diams = [float(d) for d in (diameters_mm or [450.0, 500.0, 600.0, 750.0])]
        lens_mm = [float(ln) * 1000.0 for ln in (lengths_m or [10.0, 15.0, 20.0, 25.0])]
        flat_rows: list[dict[str, Any]] = []
        for prof in profiles:
            head_depth_m = max(0.0, prof.ground_level - float(head_level_mm) / 1000.0)
            tbl = piles.capacity_table(prof, kind, diams, lens_mm, head_depth_m)
            for row in tbl["rows"]:
                flat_rows.append(
                    {
                        "borehole": prof.id,
                        "diameterMm": row["D"],
                        "lengthM": round(row["L"] / 1000.0, 2),
                        "qsKn": row["Qs"],
                        "qbKn": row["Qb"],
                        "qultKn": row["Qult"],
                        "qaKn": row["Qa"],
                        "taKn": row["Ta"],
                    }
                )
        return finite({"kind": kind, "rows": flat_rows, "notes": [], "problems": probs})
    except Exception as error:  # noqa: BLE001
        return {"rows": [], "notes": [], "problems": [_first_line(error)]}


def substructure_pile_lateral(
    project_root: str,
    *,
    borehole: str | None = None,
    kind: str = "bored",
    diameter_mm: float = 600.0,
    length_m: float = 18.0,
    head_depth_m: float = 1.5,
    fixity: str = "fixed",
    my_knm: float = 250.0,
    ep_mpa: float = 25000.0,
) -> dict[str, Any]:
    """Lateral pile head stiffness, Broms soil failure capacity Hu, and p-y curve summary."""
    from saengine.substructure import pile_lateral, pile_lateral_soil, piles

    root = Path(project_root)
    soil_text = _read_text(root / "01 Soil Report/soil-report.json")
    if not soil_text:
        return {
            "stiffness": None,
            "broms": None,
            "py": [],
            "notes": ["01 Soil Report/soil-report.json not found."],
            "problems": [],
        }
    try:
        profiles, _report, probs = piles.profiles_of(soil_text)
        bh_ids = [p.id for p in profiles]
        prof = next((p for p in profiles if p.id == borehole), profiles[0] if profiles else None)
        if prof is None:
            return {
                "availableBoreholes": [],
                "stiffness": None,
                "broms": None,
                "py": [],
                "notes": ["No valid boreholes."],
                "problems": probs,
            }
        stiff = pile_lateral.head_stiffness(
            prof,
            float(head_depth_m),
            kind,
            float(diameter_mm),
            float(length_m) * 1000.0,
            float(ep_mpa),
            fixity,
            ratio=1.0,
        )
        broms = pile_lateral_soil.broms_capacity(
            prof,
            float(head_depth_m),
            float(diameter_mm) / 1000.0,
            float(length_m),
            fixity,
            float(my_knm),
        )
        py_rules = pile_lateral_soil.py_rules()
        py_rows: list[dict[str, Any]] = []
        if py_rules is not None:
            d_m = float(diameter_mm) / 1000.0
            for frac in (0.1, 0.25, 0.5, 0.75):
                z = float(head_depth_m) + float(length_m) * frac
                layer = prof.layer_at(z)
                if layer is None:
                    continue
                sigma = max(prof.sigma_v_eff(z), 5.0)
                wet = prof.water_table is not None and z >= prof.water_table
                curve = pile_lateral_soil.py_curve(layer, z, d_m, sigma, wet, py_rules)
                if curve:
                    reaction = curve[0]
                    y_max = 0.1  # [m], as the p-y curve of the ribbon (features.foundations_piles)
                    py_rows.append(
                        {
                            "zM": round(z, 2),
                            "layer": layer.soil_type,
                            "sigmaEffKpa": round(sigma, 1),
                            "yMaxMm": round(y_max * 1000.0, 2),
                            "pUltKnPerM": round(float(reaction(y_max)), 2),
                        }
                    )
        return finite(
            {
                "borehole": prof.id,
                "availableBoreholes": bh_ids,
                "stiffness": stiff,
                "broms": broms,
                "py": py_rows,
                "notes": [],
                "problems": probs,
            }
        )
    except Exception as error:  # noqa: BLE001
        return {
            "stiffness": None,
            "broms": None,
            "py": [],
            "notes": [],
            "problems": [_first_line(error)],
        }


def substructure_pile_settlement(
    project_root: str,
    *,
    borehole: str | None = None,
    kind: str = "bored",
    diameter_mm: float = 600.0,
    length_m: float = 18.0,
    head_depth_m: float = 1.5,
    load_kn: float = 800.0,
    count: int = 4,
    bg_m: float = 2.4,
    lg_m: float = 2.4,
    modulus_mpa: float = 25000.0,
) -> dict[str, Any]:
    """Single-pile elastic/tip/shaft settlement and pile-group equivalent raft settlement."""
    from saengine.substructure import pile_settlement, piles

    root = Path(project_root)
    soil_text = _read_text(root / "01 Soil Report/soil-report.json")
    if not soil_text:
        return {
            "single": None,
            "group": None,
            "notes": ["01 Soil Report/soil-report.json not found."],
            "problems": [],
        }
    try:
        profiles, _report, probs = piles.profiles_of(soil_text)
        bh_ids = [p.id for p in profiles]
        prof = next((p for p in profiles if p.id == borehole), profiles[0] if profiles else None)
        if prof is None:
            return {
                "availableBoreholes": [],
                "single": None,
                "group": None,
                "notes": ["No valid boreholes."],
                "problems": probs,
            }
        sp = piles.single_pile(
            prof, kind, float(diameter_mm) / 1000.0, float(length_m), float(head_depth_m)
        )
        single_res = pile_settlement.single_settlement(sp, float(load_kn), prof, float(modulus_mpa))
        group_res = pile_settlement.group_settlement(
            prof,
            sp,
            max(1, int(count)),
            float(bg_m),
            float(lg_m),
            float(load_kn) * max(1, int(count)),
            float(modulus_mpa),
        )
        return finite(
            {
                "borehole": prof.id,
                "availableBoreholes": bh_ids,
                "pile": sp,
                "single": single_res,
                "group": group_res,
                "notes": [],
                "problems": probs,
            }
        )
    except Exception as error:  # noqa: BLE001
        return {"single": None, "group": None, "notes": [], "problems": [_first_line(error)]}


def _grid_positions_m(
    nx: int, ny: int, spacing_mm: float, positions_m: list[list[float]] | None
) -> list[tuple[float, float]]:
    if positions_m:
        return [(float(p[0]), float(p[1])) for p in positions_m]
    nx_i, ny_i = max(1, int(nx)), max(1, int(ny))
    s_m = max(0.1, float(spacing_mm) / 1000.0)
    cx, cy = (nx_i - 1) * s_m / 2.0, (ny_i - 1) * s_m / 2.0
    return [(ix * s_m - cx, iy * s_m - cy) for ix in range(nx_i) for iy in range(ny_i)]


def _borehole_profile(root: Path, borehole: str | None) -> tuple[Any | None, list[str], list[str]]:
    from saengine.substructure import piles

    soil_text = _read_text(root / "01 Soil Report/soil-report.json")
    if not soil_text:
        return None, [], []
    profiles, _report, probs = piles.profiles_of(soil_text)
    bh_ids = [p.id for p in profiles]
    prof = next((p for p in profiles if p.id == borehole), profiles[0] if profiles else None)
    return prof, bh_ids, probs


def substructure_pile_group_interaction(
    project_root: str,
    *,
    borehole: str | None = None,
    kind: str = "bored",
    diameter_mm: float = 600.0,
    length_m: float = 18.0,
    head_depth_m: float = 1.5,
    nx: int = 3,
    ny: int = 3,
    spacing_mm: float = 1800.0,
    total_load_kn: float = 4500.0,
    mx_knm: float = 0.0,
    my_knm: float = 0.0,
    soil_modulus_mpa: float = 30.0,
    cap_stiffness: str = "rigid",
    pile_modulus_mpa: float = 25000.0,
    structure_type: str = "rcc",
    positions_m: list[list[float]] | None = None,
) -> dict[str, Any]:
    """Pile group settlement, tilt and load share by elastic interaction factors."""
    from saengine.codes.report_clauses import in_force
    from saengine.ground import settlement as soil_settlement
    from saengine.substructure import pile_settlement, piles

    root = Path(project_root)
    try:
        with in_force(root) as pack_problems:
            probs = list(pack_problems)
            prof, bh_ids, soil_probs = _borehole_profile(root, borehole)
            probs.extend(soil_probs)
            coords = _grid_positions_m(nx, ny, spacing_mm, positions_m)
            soil_col = "sand"
            extra_notes: list[str] = []
            if prof is not None:
                xs = [p[0] for p in coords]
                ys = [p[1] for p in coords]
                d_m = float(diameter_mm) / 1000.0
                bg = max(min(max(xs) - min(xs) + d_m, max(ys) - min(ys) + d_m), 0.5)
                soil_col = soil_settlement.soil_column(prof, float(head_depth_m), bg)
                sp = piles.single_pile(
                    prof, kind, float(diameter_mm) / 1000.0, float(length_m), float(head_depth_m)
                )
                ss = pile_settlement.single_settlement(
                    sp, float(total_load_kn) / max(len(coords), 1), prof, float(pile_modulus_mpa)
                )
                if ss is not None:
                    extra_notes.append(
                        f"Borehole {prof.id}: single-pile settlement at mean load is "
                        f"{ss['total']:.2f} mm ({ss.get('method', '')})."
                    )
            else:
                extra_notes.append(
                    "No soil report found: using sand/hard clay settlement limits and user Es."
                )

            res = pile_settlement.pile_group_interaction(
                coords,
                float(diameter_mm) / 1000.0,
                float(length_m),
                float(total_load_kn),
                float(soil_modulus_mpa),
                cap_stiffness=cap_stiffness,
                mx_knm=float(mx_knm),
                my_knm=float(my_knm),
                pile_modulus_mpa=float(pile_modulus_mpa),
                soil_column=soil_col,
                structure_type=structure_type,
            )
            res["borehole"] = prof.id if prof is not None else None
            res["availableBoreholes"] = bh_ids
            res["notes"] = extra_notes + res.get("notes", [])
            res["problems"] = probs
            return finite(res)
    except Exception as error:  # noqa: BLE001
        return {"checks": [], "piles": [], "notes": [], "problems": [_first_line(error)]}


def substructure_piled_raft(
    project_root: str,
    *,
    borehole: str | None = None,
    raft_b_m: float = 12.0,
    raft_l_m: float = 15.0,
    raft_thickness_mm: float = 800.0,
    founding_depth_m: float = 2.0,
    total_load_kn: float = 18000.0,
    kind: str = "bored",
    diameter_mm: float = 600.0,
    length_m: float = 18.0,
    nx: int = 4,
    ny: int = 4,
    spacing_mm: float = 3000.0,
    soil_modulus_mpa: float = 30.0,
    concrete_fc_mpa: float = 30.0,
    spring_model: str = "loadTransfer",
    target_pile_share_pct: float = 60.0,
    raft_qa_kpa: float | None = None,
    pile_qa_kn: float | None = None,
    pile_qult_kn: float | None = None,
    structure_type: str = "rcc",
    positions_m: list[list[float]] | None = None,
) -> dict[str, Any]:
    """Piled raft analysis by the Poulos-Davis-Randolph (PDR) method."""
    from saengine.codes.report_clauses import in_force
    from saengine.ground import bearing as soil_bearing
    from saengine.ground import settlement as soil_settlement
    from saengine.substructure import piles, raft

    root = Path(project_root)
    try:
        with in_force(root) as pack_problems:
            probs = list(pack_problems)
            prof, bh_ids, soil_probs = _borehole_profile(root, borehole)
            probs.extend(soil_probs)
            coords = _grid_positions_m(nx, ny, spacing_mm, positions_m)
            b_m = min(float(raft_b_m), float(raft_l_m))
            l_m = max(float(raft_b_m), float(raft_l_m))
            d_m = float(diameter_mm) / 1000.0
            df_m = max(0.0, float(founding_depth_m))
            ec_mpa = 4700.0 * math.sqrt(max(float(concrete_fc_mpa), 10.0))
            soil_col = "sand"
            extra_notes: list[str] = []

            eff_pile_qult = pile_qult_kn
            eff_pile_qa = pile_qa_kn
            eff_raft_qa = raft_qa_kpa
            eff_raft_qult: float | None = None

            if prof is not None:
                soil_col = soil_settlement.soil_column(prof, df_m, b_m)
                sp = piles.single_pile(prof, kind, d_m, float(length_m), df_m)
                if eff_pile_qult is None:
                    eff_pile_qult = float(sp["Qult"])
                if eff_pile_qa is None:
                    eff_pile_qa = float(sp["Qa"])
                allow = soil_bearing.allowable(prof, b_m, l_m, df_m)
                sh = soil_bearing.shear(prof, b_m, l_m, df_m, prof.design.factorOfSafety)
                if eff_raft_qa is None and allow.get("qa") is not None:
                    eff_raft_qa = float(allow["qa"])
                if sh.get("qu") is not None:
                    eff_raft_qult = float(sh["qu"])
                extra_notes.append(
                    f"Capacities from borehole {prof.id}: single-pile Qult = {eff_pile_qult:.0f} kN "
                    f"(Qa = {eff_pile_qa:.0f} kN); raft net qa = {(eff_raft_qa or 150.0):.0f} kPa."
                )
            else:
                extra_notes.append(
                    "No soil report found: using default capacities (pile Qult = 2400 kN, "
                    "Qa = 900 kN; raft qa = 150 kPa) unless overridden."
                )

            if eff_pile_qult is None:
                eff_pile_qult = 2400.0
            if eff_pile_qa is None:
                eff_pile_qa = eff_pile_qult / 2.5
            if eff_raft_qa is None:
                eff_raft_qa = 150.0

            res = raft.piled_raft_pdr(
                b_m,
                l_m,
                float(raft_thickness_mm) / 1000.0,
                float(total_load_kn),
                coords,
                d_m,
                float(length_m),
                float(soil_modulus_mpa),
                pile_qult_kn=float(eff_pile_qult),
                pile_qa_kn=float(eff_pile_qa),
                raft_qa_kpa=float(eff_raft_qa),
                raft_qult_kpa=eff_raft_qult,
                spring_model=spring_model,
                target_pile_share_pct=float(target_pile_share_pct),
                concrete_e_mpa=ec_mpa,
                soil_column=soil_col,
                structure_type=structure_type,
            )
            res["borehole"] = prof.id if prof is not None else None
            res["availableBoreholes"] = bh_ids
            res["notes"] = extra_notes + res.get("notes", [])
            res["problems"] = probs
            return finite(res)
    except Exception as error:  # noqa: BLE001
        return {"checks": [], "curve": [], "notes": [], "problems": [_first_line(error)]}


def substructure_downdrag(
    project_root: str,
    *,
    borehole: str | None = None,
    kind: str = "bored",
    diameter_mm: float = 600.0,
    length_m: float = 18.0,
    head_depth_m: float = 1.5,
    sustained_kn: float = 600.0,
    settling_depth_m: float | None = None,
) -> dict[str, Any]:
    """Negative skin friction (neutral point and dragload) and swelling soil uplift check."""
    from saengine.substructure import downdrag, piles

    root = Path(project_root)
    soil_text = _read_text(root / "01 Soil Report/soil-report.json")
    if not soil_text:
        return {
            "neutralPoint": None,
            "swelling": None,
            "notes": ["01 Soil Report/soil-report.json not found."],
            "problems": [],
        }
    try:
        profiles, _report, probs = piles.profiles_of(soil_text)
        bh_ids = [p.id for p in profiles]
        prof = next((p for p in profiles if p.id == borehole), profiles[0] if profiles else None)
        if prof is None:
            return {
                "availableBoreholes": [],
                "neutralPoint": None,
                "swelling": None,
                "notes": ["No valid boreholes."],
                "problems": probs,
            }
        sp = piles.single_pile(
            prof, kind, float(diameter_mm) / 1000.0, float(length_m), float(head_depth_m)
        )
        s_depth, s_note = downdrag.settling_depth(prof, settling_depth_m)
        np_res = (
            downdrag.neutral_point(prof, sp, float(sustained_kn), s_depth)
            if s_depth is not None and s_depth > 0
            else None
        )
        e_depth, e_note = downdrag.expansive_depth(prof, None)
        sw_res = (
            downdrag.swelling(prof, sp, e_depth) if e_depth is not None and e_depth > 0 else None
        )
        notes = [n for n in (s_note, e_note) if n]
        if np_res is None and sw_res is None:
            notes.append(
                "No compressible settling zone or expansive clay layer identified at this borehole."
            )
        return finite(
            {
                "borehole": prof.id,
                "availableBoreholes": bh_ids,
                "settlingDepthM": s_depth,
                "expansiveDepthM": e_depth,
                "neutralPoint": np_res,
                "swelling": sw_res,
                "notes": notes,
                "problems": probs,
            }
        )
    except Exception as error:  # noqa: BLE001
        return {
            "neutralPoint": None,
            "swelling": None,
            "notes": [],
            "problems": [_first_line(error)],
        }


def substructure_load_tests(
    project_root: str,
    *,
    diameter_mm: float = 600.0,
    length_m: float = 18.0,
    ep_mpa: float = 25000.0,
    curve_text: str | None = None,
) -> dict[str, Any]:
    """Interpret saved pile load tests and optional load:settlement curve (Davisson, Butler-Hoy, Brinch Hansen)."""
    from saengine.library.substructure import PileLoadTest, Substructure
    from saengine.substructure import load_tests

    root = Path(project_root)
    sub_text = _read_text(root / "09 Substructure/substructure.json")
    project_results: list[dict[str, Any]] = []
    notes: list[str] = []
    try:
        if sub_text:
            try:
                sub = Substructure.model_validate_json(sub_text)
                for pt in sub.pileTypes:
                    res = load_tests.pile_type_tests(sub.loadTests, pt, float(ep_mpa))
                    for item in res.get("results") or []:
                        project_results.append({"pileType": pt.id, **item})
                    notes.extend(res.get("notes") or [])
            except Exception as exc:  # noqa: BLE001
                notes.append(f"Saved load tests skipped: {_first_line(exc)}")

        calc_res: dict[str, Any] | None = None
        if curve_text and curve_text.strip():
            pts: list[list[float]] = []
            for tok in curve_text.replace(";", ",").split(","):
                tok = tok.strip()
                if not tok:
                    continue
                sep = ":" if ":" in tok else " "
                parts = [p for p in tok.split(sep) if p.strip()]
                if len(parts) >= 2:
                    pts.append([float(parts[0]), float(parts[1])])
            if len(pts) >= 2:
                d_m = float(diameter_mm) / 1000.0
                area = math.pi * d_m**2 / 4.0
                c_pts = load_tests.curve(pts)
                dav = load_tests.davisson(c_pts, d_m, float(length_m), area, float(ep_mpa))
                bh = load_tests.butler_hoy(c_pts)
                br = load_tests.brinch_hansen(c_pts)
                mock_type = type(
                    "_TmpPile",
                    (),
                    {
                        "id": "Calculator",
                        "kind": "driven",
                        "diameter": float(diameter_mm),
                        "length": float(length_m) * 1000.0,
                        "shape": "round",
                    },
                )()
                mock_test = PileLoadTest(
                    id="Custom",
                    pileType="Calculator",
                    kind="compression",
                    stage="initial",
                    points=pts,
                )
                comp = load_tests.compression(mock_test, mock_type, float(ep_mpa))
                calc_res = {
                    "points": len(pts),
                    "safeKn": comp.get("safe"),
                    "davissonKn": round(dav, 1) if dav is not None else None,
                    "butlerHoyKn": round(bh, 1) if bh is not None else None,
                    "brinchHansenKn": round(br, 1) if br is not None else None,
                    "note": comp.get("note", ""),
                }
        return finite(
            {
                "projectTests": project_results,
                "calculator": calc_res,
                "notes": notes,
                "problems": [],
            }
        )
    except Exception as error:  # noqa: BLE001
        return {
            "projectTests": [],
            "calculator": None,
            "notes": notes,
            "problems": [_first_line(error)],
        }


def substructure_pile_detailing(
    project_root: str,
    *,
    kind: str = "bored",
    diameter_mm: float = 600.0,
    fc_mpa: float = 28.0,
    fy_mpa: float = 420.0,
    placement: str = "tremie",
) -> dict[str, Any]:
    """Pile reinforcement detailing checks, minimum concrete strength, and tremie/dry mix guidance."""
    from saengine.library.substructure import Substructure
    from saengine.substructure import pile_detailing

    root = Path(project_root)
    sub_text = _read_text(root / "09 Substructure/substructure.json")
    checks_out: list[dict[str, Any]] = []
    notes: list[str] = []
    try:
        min_fc, fc_note = pile_detailing.least_fc(kind)
        # Concrete placed by tremie is placed under water or slurry.
        placed = "submerged" if placement == "tremie" else placement
        mix_note = pile_detailing.recommended_mix(float(diameter_mm), placed)
        guid = pile_detailing.guidance_note(float(diameter_mm))
        if fc_note:
            notes.append(fc_note)
        if mix_note:
            notes.append(mix_note)
        if guid:
            notes.append(guid)

        if sub_text:
            try:
                sub = Substructure.model_validate_json(sub_text)
                for pt in sub.pileTypes:
                    chks, pt_notes = pile_detailing.detailing_checks(
                        pt, float(fc_mpa), float(fy_mpa)
                    )
                    for c in chks:
                        checks_out.append({"pileType": pt.id, **c})
                    notes.extend(pt_notes)
            except Exception as exc:  # noqa: BLE001
                notes.append(f"Saved pile types skipped: {_first_line(exc)}")

        return finite(
            {
                "kind": kind,
                "minFcMpa": round(min_fc, 1),
                "recommendedMix": mix_note or "–",
                "guidance": guid or "–",
                "checks": checks_out,
                "notes": notes,
                "problems": [],
            }
        )
    except Exception as error:  # noqa: BLE001
        return {"checks": [], "notes": notes, "problems": [_first_line(error)]}


def substructure_basement_loads(project_root: str) -> dict[str, Any]:
    """At-rest earth and water pressures (Load Case H) acting on basement walls."""
    from saengine.library.bim import BuildingModel
    from saengine.library.objects import ObjectLibrary
    from saengine.library.settings import ProjectSettings, default_project_settings
    from saengine.library.substructure import Substructure
    from saengine.substructure import basement_loads

    root = Path(project_root)
    bim_text = _read_text(root / "06 BIM/bim.json")
    obj_text = _read_text(root / "04 Objects/objects.json")
    if not bim_text or not obj_text:
        return {
            "walls": [],
            "notes": [
                "06 BIM/bim.json and 04 Objects/objects.json are needed to detect basement walls."
            ],
            "problems": [],
        }
    set_text = _read_text(root / "02 Project Settings/project-settings.json")
    sub_text = _read_text(root / "09 Substructure/substructure.json")
    soil_text = _read_text(root / "01 Soil Report/soil-report.json")
    try:
        building = BuildingModel.model_validate_json(bim_text)
        objects = ObjectLibrary.model_validate_json(obj_text)
        settings = (
            ProjectSettings.model_validate_json(set_text)
            if set_text
            else default_project_settings()
        )
        sub = Substructure.model_validate_json(sub_text) if sub_text else None
        walls_by_id = {
            e.id: e for e in building.elements if hasattr(e, "bottom") and hasattr(e, "top")
        }
        pressures, notes = basement_loads.basement_pressures(
            building, objects, settings, sub, soil_text
        )
        rows = []
        for wp in pressures:
            w = walls_by_id.get(wp.wall)
            top = float(getattr(w, "top", 0.0))
            bot = float(getattr(w, "bottom", -3000.0))
            mid = (top + bot) / 2.0
            rows.append(
                {
                    "wall": wp.wall,
                    "source": wp.source,
                    "direction": [round(float(v), 3) for v in wp.direction],
                    "pTopKpa": round(float(wp.pressure(top)), 2),
                    "pMidKpa": round(float(wp.pressure(mid)), 2),
                    "pBotKpa": round(float(wp.pressure(bot)), 2),
                }
            )
        if not rows and not notes:
            notes.append("No basement walls found below the finished ground level.")
        return finite({"walls": rows, "notes": notes, "problems": []})
    except Exception as error:  # noqa: BLE001
        return {"walls": [], "notes": [], "problems": [_first_line(error)]}


def substructure_embedded_wall(
    project_root: str,
    *,
    height_m: float = 5.0,
    kind: str = "cantilever",
    support: str = "free",
    prop_depth_m: float = 1.5,
    surcharge_kpa: float = 10.0,
    water_table_m: float | None = None,
) -> dict[str, Any]:
    """Embedded excavation wall embedment, bending moment, prop force, uplift and seepage checks."""
    from saengine.substructure import earth_pressure as sub_ep
    from saengine.substructure import embedded_wall, excavation, piles

    root = Path(project_root)
    soil_text = _read_text(root / "01 Soil Report/soil-report.json")
    try:
        profiles = piles.profiles_of(soil_text)[0] if soil_text else []
        wt = float(water_table_m) if water_table_m is not None and water_table_m >= 0 else None
        if profiles:
            soil_col = sub_ep.soil_column(
                profiles,
                float(profiles[0].borehole.x),
                float(profiles[0].borehole.y),
                water_table=wt,
                surcharge=float(surcharge_kpa),
            )
        else:
            soil_col = sub_ep.soil_column(
                [],
                0.0,
                0.0,
                water_table=wt,
                surcharge=float(surcharge_kpa),
                override={"phi": 30.0, "gamma": 18.0, "c": 0.0},
            )
        res = embedded_wall.design_wall(
            soil_col,
            float(height_m),
            kind,
            support,
            float(prop_depth_m) if kind == "propped" else None,
            float(surcharge_kpa),
        )
        embed = float(res.get("d") or 0.0)
        uplift = excavation.base_uplift(soil_col, float(height_m), 1.5)
        seepage = (
            excavation.seepage_gradient(soil_col, float(height_m), embed, 2.0)
            if embed > 0
            else None
        )
        return finite(
            {
                "source": soil_col.source,
                "wall": res,
                "uplift": uplift,
                "seepage": seepage,
                "notes": list(res.get("notes") or []),
                "problems": []
                if res.get("ok", True)
                else [str(res.get("reason") or "Embedded wall equilibrium failed.")],
            }
        )
    except Exception as error:  # noqa: BLE001
        return {
            "wall": {},
            "uplift": None,
            "seepage": None,
            "notes": [],
            "problems": [_first_line(error)],
        }


def substructure_ground_slab(
    project_root: str,
    *,
    thickness_mm: float = 150.0,
    fc_mpa: float = 25.0,
    subgrade_kn_m3: float = 30000.0,
    point_load_kn: float = 50.0,
    contact_side_mm: float = 150.0,
    fy_mpa: float = 420.0,
) -> dict[str, Any]:
    """Ground-bearing slab Westergaard flexural stresses, punching shear, and shrinkage check."""
    from saengine.library.materials import concrete_modulus
    from saengine.library.substructure import GroundSlab
    from saengine.substructure import ground_slab

    try:
        fc = max(5.0, float(fc_mpa))
        e_mpa = concrete_modulus(fc)
        slab = GroundSlab(
            id="Calculator",
            outline=[[0.0, 0.0], [5000.0, 0.0], [5000.0, 5000.0], [0.0, 5000.0]],
            thickness=float(thickness_mm),
            material="C25",
            subgradeModulus=float(subgrade_kn_m3),
            pointLoad=float(point_load_kn),
            contactSide=float(contact_side_mm),
        )
        checks = ground_slab.ground_slab_checks(
            slab, fc, e_mpa, 0.2, float(subgrade_kn_m3), float(fy_mpa)
        )
        l_rel = ground_slab.relative_stiffness(
            e_mpa, float(thickness_mm), 0.2, float(subgrade_kn_m3) * 1e-6
        )
        fr = ground_slab.modulus_of_rupture(fc)
        return finite(
            {
                "eMpa": round(e_mpa, 1),
                "frMpa": round(fr, 2),
                "relativeStiffnessMm": round(l_rel, 1),
                "checks": checks,
                "notes": [],
                "problems": [],
            }
        )
    except Exception as error:  # noqa: BLE001
        return {"checks": [], "notes": [], "problems": [_first_line(error)]}


def substructure_limit_state(project_root: str) -> dict[str, Any]:
    """Inspect active code pack geotechnical limit-state partial factors and correlation factors."""
    from saengine.codes.report_clauses import in_force
    from saengine.substructure import (
        limit_state_footings,
        limit_state_piles,
        limit_state_retaining,
    )
    from saengine.substructure import (
        limit_state_geotechnics as lsg,
    )

    try:
        with in_force(project_root) as pack_problems:
            rules = lsg.rules()
            if rules is None:
                return {
                    "covered": False,
                    "designApproach": None,
                    "combinations": [],
                    "correlations": [],
                    "selected": {},
                    "notes": [
                        "The active code pack designs foundations by working/allowable stresses (no geotechnicalMethods limit-state table)."
                    ],
                    "problems": list(pack_problems),
                }
            combos = [
                c.model_dump(mode="json") if hasattr(c, "model_dump") else dict(c)
                for c in lsg.combinations()
            ]
            corrs = [
                {
                    "n": n,
                    "xiBase": lsg.correlation_factors(n, load_tests=False)[0],
                    "xiLoadTest": lsg.correlation_factors(n, load_tests=True)[0],
                }
                for n in (1, 2, 3, 4, 5, 7, 10)
            ]
            return finite(
                {
                    "covered": True,
                    "designApproach": getattr(rules, "designApproach", None),
                    "combinations": combos,
                    "correlations": corrs,
                    "selected": {
                        "footings": bool(limit_state_footings.selected()),
                        "piles": bool(limit_state_piles.selected()),
                        "retaining": bool(limit_state_retaining.selected()),
                    },
                    "notes": [],
                    "problems": list(pack_problems),
                }
            )
    except Exception as error:  # noqa: BLE001
        return {
            "covered": False,
            "combinations": [],
            "correlations": [],
            "problems": [_first_line(error)],
        }


def warm() -> None:
    """What the engine imports ahead of the first request."""
    warm_tanks()


def register(server: Any) -> None:
    """Adds Substructure's methods."""
    from saengine.rpc.host import _in_design_worker, _in_worker, _plain

    @_in_worker
    def _substructure_report_worker(params: Any) -> dict[str, Any]:
        return substructure_report(_plain(params)["projectRoot"])

    @server.feature("substructure/report")
    async def _substructure_report(params: Any) -> dict[str, Any]:
        _import_substructure()
        return await _substructure_report_worker(params)

    @_in_design_worker
    def _substructure_design_worker(params: Any) -> dict[str, Any]:
        return substructure_design(_plain(params)["projectRoot"])

    @server.feature("substructure/design")
    async def _substructure_design(params: Any) -> dict[str, Any]:
        _import_substructure()
        return await _substructure_design_worker(params)

    @_in_worker
    def _substructure_size_worker(params: Any) -> dict[str, Any]:
        args = _plain(params)
        return substructure_size(
            args["projectRoot"], args.get("columns"), args.get("substructureText")
        )

    @server.feature("substructure/size")
    async def _substructure_size(params: Any) -> dict[str, Any]:
        _import_substructure()
        return await _substructure_size_worker(params)

    @server.feature("substructure/migrate")
    def _substructure_migrate(params: Any) -> dict[str, Any]:
        return substructure_migrate(_plain(params)["projectRoot"])

    @server.feature("substructure/ensure")
    def _substructure_ensure(params: Any) -> dict[str, Any]:
        return substructure_ensure(_plain(params)["projectRoot"])

    @server.feature("substructure/pileCapacity")
    async def _substructure_pile_capacity(params: Any) -> dict[str, Any]:
        _import_substructure()

        def run(p: Any) -> dict[str, Any]:
            args = _plain(p)
            return substructure_pile_capacity(
                args["projectRoot"],
                kind=str(args.get("kind") or "bored"),
                head_level_mm=float(
                    args.get("headLevelMm") if args.get("headLevelMm") is not None else -1500.0
                ),
                diameters_mm=args.get("diametersMm"),
                lengths_m=args.get("lengthsM"),
            )

        return await _in_worker(run)(params)

    @server.feature("substructure/pileLateral")
    async def _substructure_pile_lateral(params: Any) -> dict[str, Any]:
        _import_substructure()

        def run(p: Any) -> dict[str, Any]:
            args = _plain(p)
            return substructure_pile_lateral(
                args["projectRoot"],
                borehole=args.get("borehole"),
                kind=str(args.get("kind") or "bored"),
                diameter_mm=float(args.get("diameterMm") or 600.0),
                length_m=float(args.get("lengthM") or 18.0),
                head_depth_m=float(
                    args.get("headDepthM") if args.get("headDepthM") is not None else 1.5
                ),
                fixity=str(args.get("fixity") or "fixed"),
                my_knm=float(args.get("myKnm") or 250.0),
                ep_mpa=float(args.get("epMpa") or 25000.0),
            )

        return await _in_worker(run)(params)

    @server.feature("substructure/pileSettlement")
    async def _substructure_pile_settlement(params: Any) -> dict[str, Any]:
        _import_substructure()

        def run(p: Any) -> dict[str, Any]:
            args = _plain(p)
            return substructure_pile_settlement(
                args["projectRoot"],
                borehole=args.get("borehole"),
                kind=str(args.get("kind") or "bored"),
                diameter_mm=float(args.get("diameterMm") or 600.0),
                length_m=float(args.get("lengthM") or 18.0),
                head_depth_m=float(
                    args.get("headDepthM") if args.get("headDepthM") is not None else 1.5
                ),
                load_kn=float(args.get("loadKn") or 800.0),
                count=int(args.get("count") or 4),
                bg_m=float(args.get("bgM") or 2.4),
                lg_m=float(args.get("lgM") or 2.4),
                modulus_mpa=float(args.get("modulusMpa") or 25000.0),
            )

        return await _in_worker(run)(params)

    @server.feature("substructure/pileGroupInteraction")
    async def _substructure_pile_group_interaction(params: Any) -> dict[str, Any]:
        _import_substructure()

        def run(p: Any) -> dict[str, Any]:
            args = _plain(p)
            return substructure_pile_group_interaction(
                args["projectRoot"],
                borehole=args.get("borehole"),
                kind=str(args.get("kind") or "bored"),
                diameter_mm=float(args.get("diameterMm") or 600.0),
                length_m=float(args.get("lengthM") or 18.0),
                head_depth_m=float(
                    args.get("headDepthM") if args.get("headDepthM") is not None else 1.5
                ),
                nx=int(args.get("nx") or 3),
                ny=int(args.get("ny") or 3),
                spacing_mm=float(args.get("spacingMm") or 1800.0),
                total_load_kn=float(
                    args.get("totalLoadKn") if args.get("totalLoadKn") is not None else 4500.0
                ),
                mx_knm=float(args.get("mxKnm") or 0.0),
                my_knm=float(args.get("myKnm") or 0.0),
                soil_modulus_mpa=float(args.get("soilModulusMpa") or 30.0),
                cap_stiffness=str(args.get("capStiffness") or "rigid"),
                pile_modulus_mpa=float(args.get("pileModulusMpa") or 25000.0),
                structure_type=str(args.get("structureType") or "rcc"),
                positions_m=args.get("positionsM"),
            )

        return await _in_worker(run)(params)

    @server.feature("substructure/piledRaft")
    async def _substructure_piled_raft(params: Any) -> dict[str, Any]:
        _import_substructure()

        def run(p: Any) -> dict[str, Any]:
            args = _plain(p)
            return substructure_piled_raft(
                args["projectRoot"],
                borehole=args.get("borehole"),
                raft_b_m=float(args.get("raftBM") or 12.0),
                raft_l_m=float(args.get("raftLM") or 15.0),
                raft_thickness_mm=float(args.get("raftThicknessMm") or 800.0),
                founding_depth_m=float(
                    args.get("foundingDepthM") if args.get("foundingDepthM") is not None else 2.0
                ),
                total_load_kn=float(
                    args.get("totalLoadKn") if args.get("totalLoadKn") is not None else 18000.0
                ),
                kind=str(args.get("kind") or "bored"),
                diameter_mm=float(args.get("diameterMm") or 600.0),
                length_m=float(args.get("lengthM") or 18.0),
                nx=int(args.get("nx") or 4),
                ny=int(args.get("ny") or 4),
                spacing_mm=float(args.get("spacingMm") or 3000.0),
                soil_modulus_mpa=float(args.get("soilModulusMpa") or 30.0),
                concrete_fc_mpa=float(args.get("concreteFcMpa") or 30.0),
                spring_model=str(args.get("springModel") or "loadTransfer"),
                target_pile_share_pct=float(
                    args.get("targetPileSharePct")
                    if args.get("targetPileSharePct") is not None
                    else 60.0
                ),
                raft_qa_kpa=args.get("raftQaKpa"),
                pile_qa_kn=args.get("pileQaKn"),
                pile_qult_kn=args.get("pileQultKn"),
                structure_type=str(args.get("structureType") or "rcc"),
                positions_m=args.get("positionsM"),
            )

        return await _in_worker(run)(params)

    @server.feature("substructure/downdrag")
    async def _substructure_downdrag(params: Any) -> dict[str, Any]:
        _import_substructure()

        def run(p: Any) -> dict[str, Any]:
            args = _plain(p)
            return substructure_downdrag(
                args["projectRoot"],
                borehole=args.get("borehole"),
                kind=str(args.get("kind") or "bored"),
                diameter_mm=float(args.get("diameterMm") or 600.0),
                length_m=float(args.get("lengthM") or 18.0),
                head_depth_m=float(
                    args.get("headDepthM") if args.get("headDepthM") is not None else 1.5
                ),
                sustained_kn=float(args.get("sustainedKn") or 600.0),
                settling_depth_m=args.get("settlingDepthM"),
            )

        return await _in_worker(run)(params)

    @server.feature("substructure/loadTests")
    def _substructure_load_tests(params: Any) -> dict[str, Any]:
        args = _plain(params)
        return substructure_load_tests(
            args["projectRoot"],
            diameter_mm=float(args.get("diameterMm") or 600.0),
            length_m=float(args.get("lengthM") or 18.0),
            ep_mpa=float(args.get("epMpa") or 25000.0),
            curve_text=args.get("curveText"),
        )

    @server.feature("substructure/pileDetailing")
    def _substructure_pile_detailing(params: Any) -> dict[str, Any]:
        args = _plain(params)
        return substructure_pile_detailing(
            args["projectRoot"],
            kind=str(args.get("kind") or "bored"),
            diameter_mm=float(args.get("diameterMm") or 600.0),
            fc_mpa=float(args.get("fcMpa") or 28.0),
            fy_mpa=float(args.get("fyMpa") or 420.0),
            placement=str(args.get("placement") or "tremie"),
        )

    @server.feature("substructure/basementLoads")
    def _substructure_basement_loads(params: Any) -> dict[str, Any]:
        return substructure_basement_loads(_plain(params)["projectRoot"])

    @server.feature("substructure/embeddedWall")
    async def _substructure_embedded_wall(params: Any) -> dict[str, Any]:
        _import_substructure()

        def run(p: Any) -> dict[str, Any]:
            args = _plain(p)
            return substructure_embedded_wall(
                args["projectRoot"],
                height_m=float(args.get("heightM") or 5.0),
                kind=str(args.get("kind") or "cantilever"),
                support=str(args.get("support") or "free"),
                prop_depth_m=float(args.get("propDepthM") or 1.5),
                surcharge_kpa=float(
                    args.get("surchargeKpa") if args.get("surchargeKpa") is not None else 10.0
                ),
                water_table_m=args.get("waterTableM"),
            )

        return await _in_worker(run)(params)

    @server.feature("substructure/groundSlab")
    def _substructure_ground_slab(params: Any) -> dict[str, Any]:
        args = _plain(params)
        return substructure_ground_slab(
            args["projectRoot"],
            thickness_mm=float(args.get("thicknessMm") or 150.0),
            fc_mpa=float(args.get("fcMpa") or 25.0),
            subgrade_kn_m3=float(args.get("subgradeKnM3") or 30000.0),
            point_load_kn=float(args.get("pointLoadKn") or 50.0),
            contact_side_mm=float(args.get("contactSideMm") or 150.0),
            fy_mpa=float(args.get("fyMpa") or 420.0),
        )

    @server.feature("substructure/limitState")
    def _substructure_limit_state(params: Any) -> dict[str, Any]:
        return substructure_limit_state(_plain(params)["projectRoot"])
