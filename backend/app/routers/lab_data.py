from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
import io
import hashlib
from app.database import get_db
from app.models import BoreholeProfile, SoilLayer, Project
from app.schemas import BoreholeProfileOut, BoreholeProfileUpdate, SoilLayerUpdate, SoilLayerCreate
from app.services.lab_data import build_template, parse_uploaded_workbook_auto, validate_layer_ranges, validate_borehole_ranges, check_clay_silt_missing_void_ratio, check_layer_continuity
from app.services.soil_rock_interpretation import interpret_borehole
from app.config import logger

router = APIRouter(prefix="/api/lab-data", tags=["lab-data"])

# Lab sheets are small structured spreadsheets (a few hundred KB to a few MB
# even for a large multi-borehole report) -- 20MB is generous headroom, not
# a tight limit. Rejecting oversized files immediately with a clear message
# beats a slow parse that eventually times out or exhausts memory. Genuine
# streaming/chunked upload (resumable, progress mid-transfer on the SERVER
# side) isn't warranted at this file size -- see this feature's playbook
# entry for why that was scoped out.
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@router.get("/template")
def download_template():
    logger.info("[lab_data] Serving Excel template download.")
    content = build_template()
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=raahigeo_lab_data_template.xlsx"},
    )


@router.post("/upload")
async def upload_lab_data(
    file: UploadFile = File(...),
    force: bool = Form(False),
    db: Session = Depends(get_db),
):
    if not file.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(400, "Please upload an .xlsx file (use the downloaded template).")

    file_bytes = await file.read()

    if len(file_bytes) == 0:
        raise HTTPException(400, "The uploaded file is empty.")
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        mb = len(file_bytes) / (1024 * 1024)
        raise HTTPException(413, f"File is {mb:.1f} MB -- the limit is {MAX_UPLOAD_BYTES // (1024*1024)} MB. "
                                  f"Split it into smaller sheets, or contact support if a genuinely larger file is needed.")

    file_hash = hashlib.sha256(file_bytes).hexdigest()
    if not force:
        existing = db.query(BoreholeProfile).filter(BoreholeProfile.source_file_hash == file_hash).all()
        if existing:
            names = ", ".join(sorted({p.borehole_id for p in existing}))
            raise HTTPException(
                409,
                f"This exact file was already uploaded (borehole(s): {names}, on "
                f"{existing[0].created_at:%d %b %Y}). Re-upload with force=true if this is "
                f"intentional (e.g. a legitimate re-import).",
            )

    logger.info(f"[lab_data] Parsing uploaded file: {file.filename} ({len(file_bytes)/1024:.0f} KB)")

    try:
        # openpyxl parsing is CPU-bound and synchronous -- run it in FastAPI's
        # threadpool so it doesn't block the single asyncio event loop (and
        # therefore every OTHER concurrent request) for its duration. Real
        # impact depends on file size; see the playbook entry's benchmark for
        # how much the tier-reparse fix (below) already cut this down.
        parsed = await run_in_threadpool(parse_uploaded_workbook_auto, file_bytes)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.exception("[lab_data] Failed to parse uploaded workbook.")
        raise HTTPException(500, f"Could not read the Excel file: {e}")

    # PERFORMANCE / CRASH-SAFETY FIX (21 Aug 2026, see PROJECT_STATUS.md):
    # a real-world multi-borehole file (4 boreholes x ~52 layers = 208 rows)
    # was failing with a plain client-side "network error" -- while a
    # smaller single-borehole file uploaded fine every time. Root cause:
    # this endpoint used to (1) db.commit() everything, then (2) call
    # db.refresh() once per profile, then (3) let Pydantic's
    # BoreholeProfileOut.model_validate(p) walk the ORM `p.layers`
    # relationship -- which lazy-loads with a FRESH query per profile
    # because SQLAlchemy expires all attributes after commit() by default.
    # For 4 boreholes that's 1 commit + 4 refreshes + 4 lazy-load queries
    # AFTER the slow part (the actual writes) was already done -- extra
    # round-trips that scale with borehole count, on Render free tier's
    # already-slow first-request disk I/O. Rare with 1 borehole, real with 4.
    # Fix: build the ENTIRE response from plain Python data we already have
    # (input dicts + IDs captured right after flush, before anything
    # expires) and commit only ONCE at the very end -- zero refreshes, zero
    # lazy loads, response-building needs no extra DB round-trips at all.
    created_profiles_out = []
    extra_warnings = []
    # Automation fix (3 Sep 2026, "lab sheet -> report" pipeline diagnosis):
    # before this, a freshly-uploaded borehole's `project_name` was stored
    # as free text only -- `project_id` (the STRUCTURED link every report/
    # dashboard feature actually reads) was never set here, so every single
    # upload required a separate manual trip to Projects -> open project ->
    # "Link Borehole" before the full Project Report (app/routers/
    # reports.py's /project/{id}/export) could see the new data at all.
    # This was the single biggest manual step between "upload the filled
    # sheet" and "the report reflects it" -- Batch Analysis's own quick
    # per-borehole report (POST /api/reports/auto-generate) never needed a
    # project link and already worked standalone; this fix brings the full
    # Project Report's onboarding up to the same one-step experience.
    #
    # Resolution, per unique project_name in this one upload (usually just
    # one, but a multi-borehole sheet can name several projects):
    #   - blank/missing project_name -> leave project_id NULL, as before --
    #     nothing to safely link to, still needs a manual choice.
    #   - matches an EXISTING Project's name, case-insensitively and after
    #     trimming whitespace (exact match only, never fuzzy -- a fuzzy
    #     match risks silently filing real client data under the wrong
    #     project, which is worse than asking once) -> link to it.
    #   - no match -> create a new Project with this name (and
    #     project_number as its project_code, if given) and link to it.
    # Every outcome is reported back in `project_notes` (a separate field
    # from `warnings` -- this is never a silent decision, but it's also not
    # a PROBLEM the way a skipped row is, so it doesn't belong in the same
    # amber "some rows had issues" bucket the frontend already shows for
    # actual data-quality warnings; see LabReports.tsx for how the two are
    # now shown distinctly). If it guessed wrong (e.g. a typo'd name that
    # should have matched an existing project), it's visible immediately in
    # this same list and fixable via Projects' existing unlink/relink
    # tools, not hidden.
    project_notes = []
    resolved_project_ids: dict[str, str] = {}  # lowercased,trimmed project_name -> project_id, cached across this upload's boreholes
    for bh_id, data in parsed["boreholes"].items():
        raw_name = (data.get("project_name") or "").strip()
        if not raw_name:
            data["_resolved_project_id"] = None
            project_notes.append(
                f"{bh_id}: no project name found in the sheet -- this borehole was NOT linked to "
                f"a project. Link it manually from the Projects page (or add a Project Name to "
                f"the sheet and re-upload)."
            )
            continue
        key = raw_name.lower()
        if key in resolved_project_ids:
            data["_resolved_project_id"] = resolved_project_ids[key]
            continue
        existing = db.query(Project).filter(Project.name.ilike(raw_name)).first()
        if existing:
            resolved_project_ids[key] = existing.id
            data["_resolved_project_id"] = existing.id
            project_notes.append(f"{bh_id}: linked to existing project \"{existing.name}\".")
        else:
            new_project = Project(name=raw_name, project_code=data.get("project_number"))
            db.add(new_project)
            db.flush()  # populates new_project.id before commit() can expire it
            resolved_project_ids[key] = new_project.id
            data["_resolved_project_id"] = new_project.id
            project_notes.append(f"{bh_id}: created new project \"{raw_name}\" and linked this borehole to it.")

    for bh_id, data in parsed["boreholes"].items():
        profile = BoreholeProfile(
            borehole_id=bh_id,
            project_name=data.get("project_name"),
            project_id=data.get("_resolved_project_id"),
            water_table_depth_m=data.get("water_table_depth_m"),
            easting=data.get("easting"),
            northing=data.get("northing"),
            rl_m=data.get("rl_m"),
            date_of_boring=data.get("date_of_boring"),
            project_number=data.get("project_number"),
            source_filename=file.filename,
            source_file_hash=file_hash,
        )
        db.add(profile)
        db.flush()  # populates profile.id / profile.created_at (Python-side defaults) -- captured below before commit() can expire them
        profile_id, profile_created_at = profile.id, profile.created_at

        # Added 4 Sep 2026 -- see validate_borehole_ranges' own docstring:
        # water_table_depth_m previously had no range check anywhere on
        # this path at all.
        for issue in validate_borehole_ranges(data):
            extra_warnings.append(f"{bh_id}: {issue} (saved anyway -- please verify against the source sheet).")

        # from_m/to_m are required (NOT NULL) columns -- any of the three
        # parser tiers (template / office-format / universal fuzzy-match) can
        # in principle mis-detect a sheet and hand back a layer missing one
        # of these, which used to crash the ENTIRE upload with a raw DB
        # IntegrityError (500) instead of failing gracefully. Skip just the
        # bad row and tell the engineer exactly which one, rather than losing
        # the whole borehole over one bad line.
        good_layers_out = []
        for i, layer_data in enumerate(data["layers"]):
            from_m, to_m = layer_data.get("from_m"), layer_data.get("to_m")
            if not isinstance(from_m, (int, float)) or not isinstance(to_m, (int, float)):
                extra_warnings.append(
                    f"{bh_id}: row {i + 1} skipped -- couldn't read a valid From/To depth "
                    f"(got From={from_m!r}, To={to_m!r}). Check this row in the source file."
                )
                continue
            if from_m >= to_m:
                extra_warnings.append(
                    f"{bh_id}: row {i + 1} skipped -- From depth ({from_m}m) is not less than "
                    f"To depth ({to_m}m)."
                )
                continue
            layer = SoilLayer(borehole_id_fk=profile_id, **layer_data)
            db.add(layer)
            db.flush()  # populates layer.id before commit() can expire it
            good_layers_out.append({"id": layer.id, **layer_data})

            # Step 5 (22 Aug 2026): physically-plausible-range checks (SPT N,
            # RQD/core recovery %, moisture/fines %, specific gravity, friction
            # angle, density) -- warnings only, never blocks the save, same
            # skip/warn philosophy as the depth checks above. See
            # validate_layer_ranges' own docstring for why this is a warning
            # here but a hard error for a manual single-layer add/edit below.
            range_issues = validate_layer_ranges(layer_data)
            if range_issues:
                extra_warnings.append(f"{bh_id}: row {i + 1} -- " + "; ".join(range_issues) + " (saved anyway -- please verify against the source sheet).")

            # Added 4 Sep 2026 ("full trust in calculations" + "report weird
            # lab data" request) -- see check_clay_silt_missing_void_ratio's
            # own docstring in app/services/lab_data.py for the full
            # reasoning (this exact insight previously existed only as a
            # frontend hover tooltip, never surfaced in the upload response).
            e0_warning = check_clay_silt_missing_void_ratio(layer_data)
            if e0_warning:
                extra_warnings.append(f"{bh_id}: row {i + 1} -- {e0_warning}")

        # Step 5 (22 Aug 2026): flag undocumented gaps/overlaps between this
        # borehole's layers once all its rows are in -- e.g. one layer ends
        # at 3.0m but the next starts at 3.5m. Always a warning: some real
        # sites do have genuine unsampled intervals, so this is a "please
        # check" flag for the engineer, not an assumption that it's wrong.
        for msg in check_layer_continuity(good_layers_out):
            extra_warnings.append(f"{bh_id}: {msg}")

        if not good_layers_out:
            extra_warnings.append(
                f"{bh_id}: NO usable layers found in this file -- borehole profile created empty. "
                f"This usually means the auto-detect parser mis-read the sheet layout; try "
                f"RaahiGeo's downloadable template for this file instead."
            )

        created_profiles_out.append({
            "id": profile_id,
            "borehole_id": bh_id,
            "project_name": data.get("project_name"),
            "project_id": data.get("_resolved_project_id"),
            "water_table_depth_m": data.get("water_table_depth_m"),
            "easting": data.get("easting"),
            "northing": data.get("northing"),
            "rl_m": data.get("rl_m"),
            "date_of_boring": data.get("date_of_boring"),
            "project_number": data.get("project_number"),
            "source_filename": file.filename,
            "created_at": profile_created_at,
            "layers": good_layers_out,
        })

    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception(f"[lab_data] DB commit failed for upload: {file.filename}")
        raise HTTPException(500, "Could not save the parsed data to the database. Nothing was saved -- please try again.")

    logger.info(f"[lab_data] Created {len(created_profiles_out)} borehole profile(s).")
    # Built entirely from plain dicts captured above -- no ORM attribute
    # access here, so this can never trigger a surprise lazy-load query.
    return {
        "created": [BoreholeProfileOut.model_validate(p).model_dump() for p in created_profiles_out],
        "warnings": parsed["warnings"] + extra_warnings,
        "project_notes": project_notes,
    }


@router.get("", response_model=list[BoreholeProfileOut])
def list_boreholes(unassigned: bool = False, db: Session = Depends(get_db)):
    """
    unassigned=true (added for Step 4/Projects, 22 Aug 2026): only boreholes
    with no project_id yet -- used by the Projects module's "link an existing
    borehole" picker so it doesn't list ones already attached elsewhere.
    Existing behaviour (no query param) is completely unchanged.
    """
    query = db.query(BoreholeProfile)
    if unassigned:
        query = query.filter(BoreholeProfile.project_id.is_(None))
    return query.order_by(BoreholeProfile.created_at.desc()).all()


@router.get("/{profile_id}", response_model=BoreholeProfileOut)
def get_borehole(profile_id: str, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found")
    return profile


# ---------------------------------------------------------------------------
# Step 6 (23 Aug 2026) -- Soil & Rock Automatic Interpretation Engine.
# Read-only: derives USCS classification / consistency-density / rock
# quality from the SoilLayer rows already stored above. Deliberately a
# SEPARATE endpoint from GET /{profile_id} (not merged into that response)
# so nothing about the existing borehole-detail shape changes for any
# existing frontend consumer -- purely additive. See
# app/services/soil_rock_interpretation.py for the interpretation logic
# itself and its documented data-availability limitations.
# ---------------------------------------------------------------------------
@router.get("/{profile_id}/interpretation")
def get_borehole_interpretation(profile_id: str, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found")
    return interpret_borehole(profile.layers)


@router.delete("/{profile_id}")
def delete_borehole(profile_id: str, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found")
    db.delete(profile)
    db.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Step 5 (22 Aug 2026) -- "Strengthen the Borehole + Lab Data Engine":
# manual inspect/edit endpoints. Excel upload (above) remains the primary way
# data gets in; these exist for correcting a mis-read value, filling in a
# field the source sheet didn't have, or adding/removing a single layer,
# without needing to re-upload and re-parse the whole file. No new tables --
# reuses the exact same BoreholeProfile/SoilLayer rows the upload path
# writes to.
# ---------------------------------------------------------------------------

@router.patch("/{profile_id}", response_model=BoreholeProfileOut)
def update_borehole(profile_id: str, payload: BoreholeProfileUpdate, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found")
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("borehole_id") is not None and not str(updates["borehole_id"]).strip():
        raise HTTPException(400, "Borehole ID cannot be blank.")
    # Added 4 Sep 2026 -- same "manual edit gets a hard error, bulk upload
    # gets a warning" convention Step 5 already established for layers
    # (see validate_layer_ranges' own docstring): a manual edit is one
    # deliberate change with no "rest of the file" to still save, so it's
    # caught before it's saved rather than saved-with-a-warning.
    range_issues = validate_borehole_ranges(updates)
    if range_issues:
        raise HTTPException(400, "; ".join(range_issues))
    for field, value in updates.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    logger.info(f"[lab_data] Updated borehole profile {profile_id}")
    return profile


@router.post("/{profile_id}/layers", response_model=BoreholeProfileOut)
def add_layer(profile_id: str, payload: SoilLayerCreate, db: Session = Depends(get_db)):
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == profile_id).first()
    if not profile:
        raise HTTPException(404, "Borehole profile not found")
    data = payload.model_dump(exclude_unset=True)
    issues = validate_layer_ranges(data)
    if issues:
        # Hard error here (unlike the upload path's warnings) -- this is one
        # deliberate manual entry, not a big file where skipping a bad row
        # and keeping the rest makes sense. See validate_layer_ranges' docstring.
        raise HTTPException(400, "; ".join(issues))
    layer = SoilLayer(borehole_id_fk=profile_id, **data)
    db.add(layer)
    db.commit()
    db.refresh(profile)
    logger.info(f"[lab_data] Added a layer to borehole {profile_id}")
    return profile


@router.patch("/{profile_id}/layers/{layer_id}", response_model=BoreholeProfileOut)
def update_layer(profile_id: str, layer_id: str, payload: SoilLayerUpdate, db: Session = Depends(get_db)):
    layer = db.query(SoilLayer).filter(SoilLayer.id == layer_id, SoilLayer.borehole_id_fk == profile_id).first()
    if not layer:
        raise HTTPException(404, "Layer not found in this borehole")
    updates = payload.model_dump(exclude_unset=True)
    # Validate against the MERGED result (existing values + this edit's
    # changes) so e.g. editing only `n_value` still gets checked against the
    # layer's existing from_m/to_m, not just the one field being changed.
    current = {c.name: getattr(layer, c.name) for c in SoilLayer.__table__.columns}
    merged = {**current, **updates}
    issues = validate_layer_ranges(merged)
    if issues:
        raise HTTPException(400, "; ".join(issues))
    for field, value in updates.items():
        setattr(layer, field, value)
    db.commit()
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == profile_id).first()
    logger.info(f"[lab_data] Updated layer {layer_id} on borehole {profile_id}")
    return profile


@router.delete("/{profile_id}/layers/{layer_id}", response_model=BoreholeProfileOut)
def delete_layer(profile_id: str, layer_id: str, db: Session = Depends(get_db)):
    layer = db.query(SoilLayer).filter(SoilLayer.id == layer_id, SoilLayer.borehole_id_fk == profile_id).first()
    if not layer:
        raise HTTPException(404, "Layer not found in this borehole")
    db.delete(layer)
    db.commit()
    profile = db.query(BoreholeProfile).filter(BoreholeProfile.id == profile_id).first()
    logger.info(f"[lab_data] Deleted layer {layer_id} from borehole {profile_id}")
    return profile
