// Regression tests for Step 13 (23 Aug 2026) -- the "Exact B×D Pair Length
// bug" fix in ../batchCaseParser.ts. Deliberately framework-free (no
// jest/vitest configured in this project yet) -- plain assertions, run with:
//
//   npx tsc --ignoreConfig --module commonjs --target es2020 --esModuleInterop --outDir /tmp/geomind-test-build src/utils/batchCaseParser.ts src/utils/__tests__/batchCaseParser.test.ts
//   node /tmp/geomind-test-build/__tests__/batchCaseParser.test.js
//
// (or equivalent -- any TS-to-JS step works, since this file and the module
// it tests have zero external dependencies: no React, no react-router, no
// api client. That's deliberate, see batchCaseParser.ts's header comment.)
//
// Exits with a non-zero code and prints every failure if anything regresses
// -- same "assert and report, don't just silently pass" convention as the
// backend's own tests/test_*.py files.

import { parseCases, parseNumberList } from '../batchCaseParser'

// No @types/node in this standalone compile -- declare the one Node global
// this file needs rather than pull in a dependency just for a test runner.
declare const process: any

let failures = 0
let passed = 0

function assertEqual(actual: any, expected: any, label: string) {
  const a = JSON.stringify(actual)
  const e = JSON.stringify(expected)
  if (a === e) {
    passed++
  } else {
    failures++
    console.error(`FAIL: ${label}\n  expected: ${e}\n  actual:   ${a}`)
  }
}

function assertTrue(cond: boolean, label: string) {
  if (cond) { passed++ } else { failures++; console.error(`FAIL: ${label}`) }
}

// ---------------------------------------------------------------------------
// PART A -- the four valid Exact B×D Pair formats (Step 13 brief, verbatim)
// ---------------------------------------------------------------------------

// 1. "B,D" -- existing format, must keep working, no length_m key at all
// (so the caller falls back to the global Footing Length field).
{
  const { cases, invalidLines } = parseCases('1.5,1.5')
  assertEqual(invalidLines, [], '"B,D": no invalid lines')
  assertEqual(cases.length, 1, '"B,D": one case parsed')
  assertEqual(cases[0].width_m, 1.5, '"B,D": width_m')
  assertEqual(cases[0].depth_m, 1.5, '"B,D": depth_m')
  assertEqual(cases[0].case_id, 'C001', '"B,D": auto-generated case_id')
  assertTrue(cases[0].length_m === undefined, '"B,D": length_m NOT set (must use global L)')
}

// 2. "CaseID,B,D" -- existing format, must keep working, no length_m key.
{
  const { cases, invalidLines } = parseCases('Case-1,1.5,1.5')
  assertEqual(invalidLines, [], '"CaseID,B,D": no invalid lines')
  assertEqual(cases.length, 1, '"CaseID,B,D": one case parsed')
  assertEqual(cases[0].case_id, 'Case-1', '"CaseID,B,D": explicit case_id')
  assertEqual(cases[0].width_m, 1.5, '"CaseID,B,D": width_m')
  assertEqual(cases[0].depth_m, 1.5, '"CaseID,B,D": depth_m')
  assertTrue(cases[0].length_m === undefined, '"CaseID,B,D": length_m NOT set (must use global L)')
}

// 3. "B,D,L" -- NEW format this fix adds.
{
  const { cases, invalidLines } = parseCases('1.5,1.5,2.0')
  assertEqual(invalidLines, [], '"B,D,L": no invalid lines')
  assertEqual(cases.length, 1, '"B,D,L": one case parsed')
  assertEqual(cases[0].width_m, 1.5, '"B,D,L": width_m')
  assertEqual(cases[0].depth_m, 1.5, '"B,D,L": depth_m')
  assertEqual(cases[0].length_m, 2.0, '"B,D,L": length_m parsed and set')
  assertEqual(cases[0].case_id, 'C001', '"B,D,L": auto-generated case_id')
}

// 4. "CaseID,B,D,L" -- NEW format this fix adds. This is the EXACT example
// from the brief: "Case-1,1.5,1.5,2.0" -> B=1.5, D=1.5, L=2.0.
{
  const { cases, invalidLines } = parseCases('Case-1,1.5,1.5,2.0')
  assertEqual(invalidLines, [], '"CaseID,B,D,L": no invalid lines')
  assertEqual(cases.length, 1, '"CaseID,B,D,L": one case parsed')
  assertEqual(cases[0].case_id, 'Case-1', '"CaseID,B,D,L": explicit case_id')
  assertEqual(cases[0].width_m, 1.5, '"CaseID,B,D,L": width_m (brief\'s own example)')
  assertEqual(cases[0].depth_m, 1.5, '"CaseID,B,D,L": depth_m (brief\'s own example)')
  assertEqual(cases[0].length_m, 2.0, '"CaseID,B,D,L": length_m (brief\'s own example)')
}

// ---------------------------------------------------------------------------
// PART B -- mixed batch: old and new formats on different lines together
// ---------------------------------------------------------------------------
{
  const input = '1.5, 1.5\nCase-A, 2.0, 1.5\n2.0, 2.0, 1.8\nCase-B, 2.5, 2.0, 2.4'
  const { cases, invalidLines } = parseCases(input)
  assertEqual(invalidLines, [], 'mixed batch: no invalid lines')
  assertEqual(cases.length, 4, 'mixed batch: all 4 lines parsed')
  assertTrue(cases[0].length_m === undefined, 'mixed batch line 1 "B,D": no length_m')
  assertTrue(cases[1].length_m === undefined, 'mixed batch line 2 "CaseID,B,D": no length_m')
  assertEqual(cases[2].length_m, 1.8, 'mixed batch line 3 "B,D,L": length_m=1.8')
  assertEqual(cases[3].length_m, 2.4, 'mixed batch line 4 "CaseID,B,D,L": length_m=2.4')
  // case_id auto-numbering: the running counter advances for every
  // successfully parsed line (auto-ID'd or explicit alike) -- this is the
  // ORIGINAL, pre-existing increment behavior, unchanged by this fix, so an
  // explicit-ID line in between still "uses up" a slot in the sequence.
  assertEqual(cases[0].case_id, 'C001', 'mixed batch: first auto case_id is C001')
  assertEqual(cases[2].case_id, 'C003', 'mixed batch: second auto case_id is C003 (counter also advanced on the explicit-ID line in between, unchanged pre-existing behavior)')
}

// ---------------------------------------------------------------------------
// PART C -- invalid input cases (must be reported, never silently dropped
// or silently misinterpreted -- this is the "worse half" of the original
// bug: a "B,D,L" line used to be silently misread as valid "B,D" with L
// thrown away with NO warning at all)
// ---------------------------------------------------------------------------

// Too few parts.
{
  const { cases, invalidLines } = parseCases('1.5')
  assertEqual(cases.length, 0, 'single value: no case produced')
  assertEqual(invalidLines.length, 1, 'single value: reported as invalid')
}

// Non-numeric B.
{
  const { cases, invalidLines } = parseCases('abc,1.5')
  assertEqual(cases.length, 0, 'non-numeric B: no case produced')
  assertEqual(invalidLines.length, 1, 'non-numeric B: reported as invalid')
}

// Non-numeric D.
{
  const { cases, invalidLines } = parseCases('1.5,xyz')
  assertEqual(cases.length, 0, 'non-numeric D: no case produced')
  assertEqual(invalidLines.length, 1, 'non-numeric D: reported as invalid')
}

// Zero/negative B or D.
{
  const { cases, invalidLines } = parseCases('0,1.5')
  assertEqual(cases.length, 0, 'zero B: no case produced')
  assertEqual(invalidLines.length, 1, 'zero B: reported as invalid')
}
{
  const { cases, invalidLines } = parseCases('1.5,-2.0')
  assertEqual(cases.length, 0, 'negative D: no case produced')
  assertEqual(invalidLines.length, 1, 'negative D: reported as invalid')
}

// Non-numeric or non-positive L in a "B,D,L" line -- must be reported, must
// NOT silently fall back to using B/D with no length (that would be a
// second, quieter version of the exact same bug being fixed here).
{
  const { cases, invalidLines } = parseCases('1.5,1.5,abc')
  assertEqual(cases.length, 0, 'non-numeric L: no case produced (not silently dropped to B,D)')
  assertEqual(invalidLines.length, 1, 'non-numeric L: reported as invalid')
}
{
  const { cases, invalidLines } = parseCases('1.5,1.5,0')
  assertEqual(cases.length, 0, 'zero L: no case produced')
  assertEqual(invalidLines.length, 1, 'zero L: reported as invalid')
}
{
  const { cases, invalidLines } = parseCases('1.5,1.5,-2.0')
  assertEqual(cases.length, 0, 'negative L: no case produced')
  assertEqual(invalidLines.length, 1, 'negative L: reported as invalid')
}

// Ambiguous 4-part line with a numeric first value (not a defined format --
// must be reported, not guessed at).
{
  const { cases, invalidLines } = parseCases('1.5,1.5,2.0,3.0')
  assertEqual(cases.length, 0, '4 numeric parts: no case produced (ambiguous, not guessed)')
  assertEqual(invalidLines.length, 1, '4 numeric parts: reported as invalid')
}

// One bad line among good ones must not take down the whole batch -- only
// the bad line is skipped and reported (matches the backend's own
// per-case-error-tolerant design, e.g. run_batch_cases' per-combo error
// isolation).
{
  const { cases, invalidLines } = parseCases('1.5,1.5\nbad,line\nCase-1,2.0,2.0,2.5')
  assertEqual(cases.length, 2, 'partial-bad batch: 2 good cases still parsed')
  assertEqual(invalidLines.length, 1, 'partial-bad batch: 1 bad line reported')
  assertEqual(cases[1].length_m, 2.5, 'partial-bad batch: good per-case L after a bad line still parses correctly')
}

// ---------------------------------------------------------------------------
// PART D -- interaction with the existing Soil Replacement "|" suffix
// (Step 3) -- must keep working with the new L column inserted before it.
// ---------------------------------------------------------------------------
{
  const { cases, invalidLines } = parseCases('Case-1, 2.0, 2.0, 1.8 | 1.5, 2.0, 0.5, 35')
  assertEqual(invalidLines, [], 'B,D,L + replacement: no invalid lines')
  assertEqual(cases.length, 1, 'B,D,L + replacement: one case parsed')
  assertEqual(cases[0].length_m, 1.8, 'B,D,L + replacement: length_m still parsed correctly')
  assertTrue(cases[0].replacement !== undefined, 'B,D,L + replacement: replacement block still parsed')
  assertEqual(cases[0].replacement.replacement_depth_m, 1.5, 'B,D,L + replacement: replacement_depth_m correct')
  assertEqual(cases[0].replacement.friction_angle_deg, 35, 'B,D,L + replacement: friction_angle_deg correct')
}

// ---------------------------------------------------------------------------
// PART E -- parseNumberList (grid mode's width/depth lists) untouched by
// this fix -- included as a quick confirmation nothing here regressed it.
// ---------------------------------------------------------------------------
{
  assertEqual(parseNumberList('1.5, 2, 2.5, 3'), [1.5, 2, 2.5, 3], 'parseNumberList: unchanged basic case')
}

console.log(`\n${passed} passed, ${failures} failed`)
if (failures > 0) {
  process.exit(1)
}
