// Extracted from BatchAnalysis.tsx (Step 13, 23 Aug 2026) -- pure parsing
// logic, zero external imports (no React, no react-router, no api client),
// specifically so it can be unit-tested with nothing but `tsc` + `node`,
// same convention as the backend's own DB-free/dependency-free test
// modules. See src/utils/__tests__/batchCaseParser.test.ts.

export function parseNumberList(input: string): number[] {
  return input
    .split(',')
    .map((s) => parseFloat(s.trim()))
    .filter((n) => !isNaN(n) && n > 0)
}

export interface ParsedCase {
  case_id: string
  width_m: number
  depth_m: number
  length_m?: number
  replacement?: any
}

export interface InvalidLine {
  line: string
  reason: string
}

// Exact B x D pair mode (Step 2, Aug 2026) -- bulk paste, one case per line.
// Accepts "B, D" (case ID auto-generated C001, C002, ...) or
// "CaseID, B, D" (explicit ID) -- lines can mix both styles. This is the
// "practical bulk-entry method" the brief asked for instead of a
// click-Add-Case-100-times UI, kept as a plain textarea consistent with how
// widths/depths are already entered as comma lists elsewhere on this page.
//
// Per-case Footing Length L (Step 13, 23 Aug 2026 -- fixes the known "Exact
// B×D Pair Length bug": the Footing Length field above was GLOBAL only --
// there was no way to give one case in a bulk-paste batch its own L, and
// worse, a "B, D, L"-shaped line was silently misparsed as case_id/B/D
// (dropping L on the floor with no warning) rather than rejected or
// understood.) Now accepts, per line:
//   "B, D"             -- case ID auto-generated, uses the global L
//   "CaseID, B, D"     -- explicit ID, uses the global L
//   "B, D, L"          -- case ID auto-generated, THIS case's own L
//   "CaseID, B, D, L"  -- explicit ID, THIS case's own L
// Disambiguation is by (a) part count and (b) whether the first part parses
// as a number, same heuristic the original 2/3-part cases already used,
// extended one column further rather than replaced:
//   2 parts            -> B, D
//   3 parts, 1st numeric    -> B, D, L   (NEW)
//   3 parts, 1st non-numeric -> CaseID, B, D
//   4 parts, 1st non-numeric -> CaseID, B, D, L   (NEW)
//   4 parts, 1st numeric     -> invalid (ambiguous -- not a defined format)
// A case's own `length_m` is left OUT of the returned object entirely when
// not given (rather than set to null/undefined explicitly) so the batch
// request only carries a length override for cases that actually specified
// one -- the backend (`run_batch_cases`, `c.get("length_m")`) and the
// request-builder already fall back to the global Footing Length field for
// any case missing the key, unchanged from before this fix.
//
// Every line that fails to parse (too few parts, non-numeric B/D/L, zero or
// negative B/D) is collected into `invalidLines` and returned alongside
// `cases` (previously such lines were silently dropped with zero feedback --
// see the brief's "Validate missing/invalid B, D and L values clearly").
//
// Soil Replacement (Step 3, Aug 2026) -- an OPTIONAL trailing block after a
// "|" lets a single line carry its own independent replacement config, so
// different cases can use different replacement depths in one paste, e.g.:
//   C001, 1.5, 1.5
//   C002, 1.5, 1.5 | 1.0, 2.0, 0.5, 35
//   C003, 2.0, 2.0, 1.8 | 1.5, 2.0, 0.5, 35
// "| ReplDepth, ReplGamma, ReplCohesion, ReplPhi" -- ReplDepth and
// ReplGamma are required if the "|" is present at all (matches the
// backend's required-field validation); ReplCohesion/ReplPhi may be left
// blank but at least one of the two must be given. A line with no "|" gets
// no replacement (replacement stays undefined, same as before Step 3).
export function parseCases(input: string): { cases: ParsedCase[]; invalidLines: InvalidLine[] } {
  const lines = input.split('\n').map((l) => l.trim()).filter(Boolean)
  const cases: ParsedCase[] = []
  const invalidLines: InvalidLine[] = []
  let autoIdx = 1
  for (const rawLine of lines) {
    const [linePart, replPart] = rawLine.split('|').map((s) => s.trim())
    const parts = linePart.split(/[,\t]/).map((p) => p.trim()).filter((p) => p !== '')

    if (parts.length < 2) {
      invalidLines.push({ line: rawLine, reason: 'Needs at least B and D (e.g. "1.5, 1.5").' })
      continue
    }

    let case_id: string, width_m: number, depth_m: number, length_m: number | undefined
    const firstIsNumeric = !isNaN(parseFloat(parts[0]))

    if (parts.length === 2) {
      width_m = parseFloat(parts[0]); depth_m = parseFloat(parts[1])
      case_id = `C${String(autoIdx).padStart(3, '0')}`
    } else if (parts.length === 3 && firstIsNumeric) {
      // "B, D, L" -- the format this fix adds.
      width_m = parseFloat(parts[0]); depth_m = parseFloat(parts[1]); length_m = parseFloat(parts[2])
      case_id = `C${String(autoIdx).padStart(3, '0')}`
    } else if (parts.length === 3 && !firstIsNumeric) {
      case_id = parts[0]; width_m = parseFloat(parts[1]); depth_m = parseFloat(parts[2])
    } else if (parts.length === 4 && !firstIsNumeric) {
      // "CaseID, B, D, L" -- the format this fix adds.
      case_id = parts[0]; width_m = parseFloat(parts[1]); depth_m = parseFloat(parts[2]); length_m = parseFloat(parts[3])
    } else {
      // 4+ parts with a numeric first value, or 5+ parts of any kind --
      // not a defined format. Previously this fell through to the "B, D"
      // else-branch and silently dropped every column past the second;
      // now it's reported instead of guessed at.
      invalidLines.push({
        line: rawLine,
        reason: parts.length >= 4 && firstIsNumeric
          ? 'Looks like "B, D, L" with an extra value, or a CaseID that starts with a number -- use "CaseID, B, D, L" (letters/text ID) or "B, D, L" (3 numbers only).'
          : `Unrecognized format (${parts.length} values) -- expected "B, D", "CaseID, B, D", "B, D, L", or "CaseID, B, D, L".`,
      })
      continue
    }
    autoIdx++

    if (isNaN(width_m) || isNaN(depth_m) || width_m <= 0 || depth_m <= 0) {
      invalidLines.push({ line: rawLine, reason: `Invalid or non-positive B/D (parsed B=${width_m}, D=${depth_m}).` })
      continue
    }
    if (length_m !== undefined && (isNaN(length_m) || length_m <= 0)) {
      invalidLines.push({ line: rawLine, reason: `Invalid or non-positive L ("${parts[parts.length - 1]}") -- leave it out entirely to use the global Footing Length instead.` })
      continue
    }

    const entry: ParsedCase = { case_id, width_m, depth_m }
    if (length_m !== undefined) entry.length_m = length_m
    if (replPart) {
      const rp = replPart.split(',').map((p) => p.trim())
      const depth = parseFloat(rp[0])
      const gamma = parseFloat(rp[1])
      const cohesion = rp[2] !== undefined && rp[2] !== '' ? parseFloat(rp[2]) : undefined
      const phi = rp[3] !== undefined && rp[3] !== '' ? parseFloat(rp[3]) : undefined
      if (!isNaN(depth) && !isNaN(gamma)) {
        entry.replacement = {
          enabled: true,
          replacement_depth_m: depth,
          bulk_density_t_m3: gamma,
          ...(cohesion !== undefined && !isNaN(cohesion) ? { cohesion_t_m2: cohesion } : {}),
          ...(phi !== undefined && !isNaN(phi) ? { friction_angle_deg: phi } : {}),
        }
      }
    }
    cases.push(entry)
  }
  return { cases, invalidLines }
}
