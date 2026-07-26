# FinFlow prototype preservation manifest

## Repository and baseline identity

- Canonical repository: `/Users/mrithunjoybasumatary/Developer/finflow-ai`
- GitHub repository: `https://github.com/MrithunjoyB/finflow-ai`
- Expected default branch: `main`
- Audited baseline commit: `9843eaf258cbb271b5615a26fa59d51eb8d195f1`
- Immutable prototype tag: `prototype-v1-audited`
- Tag target: `9843eaf258cbb271b5615a26fa59d51eb8d195f1`
- Preservation branch: `archive/prototype-ui`
- Source preservation commit: `99cfc028ab8e9f0d3022e2e5dbe7475494bc6827`

The canonical repository was created as a fresh clone of the GitHub repository. It was not made by copying either pre-existing local checkout.

## Active working-tree export

- Patch filename: `finflow-active-ui-reviewed.patch`
- Temporary patch path: `/tmp/finflow-phase0b/finflow-active-ui-reviewed.patch`
- Patch SHA-256: `963b748ac67bf2e0bba5e27ea5ddf43c5eb086b931237710a9a36fc37dc450cf`
- Patch size: 85,975 bytes
- Patch diff stat: 7 files changed, 900 insertions, 125 deletions

Exact paths represented by the patch:

1. `frontend/src/components/AgentTrace.tsx`
2. `frontend/src/pages/BuilderProfilePage.tsx`
3. `frontend/src/pages/DemoLiveModePage.tsx`
4. `frontend/src/pages/ProjectOverviewPage.tsx`
5. `frontend/src/pages/SystemArchitecturePage.tsx`
6. `frontend/src/pages/WhyThisMattersPage.tsx`
7. `frontend/src/styles.css`

The patch was produced with Git's binary-safe diff format from the active audited checkout. The active checkout was not staged, stashed, reset, cleaned, committed, or switched to another branch.

## Approved untracked source

- Source path: `frontend/src/components/MissionPageNav.tsx`
- Temporary destination: `/tmp/finflow-phase0b/MissionPageNav.tsx`
- SHA-256: `d36d4a6175b7f4ea8213a86f7b7c7cfa73329f6feb25055918357f1f56829853`
- Size: 1,378 bytes

`MissionPageNav.tsx` is imported by:

1. `frontend/src/pages/BuilderProfilePage.tsx`
2. `frontend/src/pages/DemoLiveModePage.tsx`
3. `frontend/src/pages/ProjectOverviewPage.tsx`
4. `frontend/src/pages/SystemArchitecturePage.tsx`
5. `frontend/src/pages/WhyThisMattersPage.tsx`

The component and all five importing pages were preserved atomically in the source preservation commit.

## Accepted modified files

The preservation branch accepts only the following reviewed source work:

1. `frontend/src/components/AgentTrace.tsx`
2. `frontend/src/components/MissionPageNav.tsx`
3. `frontend/src/pages/BuilderProfilePage.tsx`
4. `frontend/src/pages/DemoLiveModePage.tsx`
5. `frontend/src/pages/ProjectOverviewPage.tsx`
6. `frontend/src/pages/SystemArchitecturePage.tsx`
7. `frontend/src/pages/WhyThisMattersPage.tsx`
8. `frontend/src/styles.css`

No application refactoring, research architecture, product redesign beyond the reviewed historical UI work, analytical behavior change, or research result was added during preservation.

## Deferred, rejected, and omitted files

Deferred:

- `frontend/public/images/runtime-control-bg.png` — omitted pending separate visual-identity and redistribution review.

Rejected:

- `frontend/public/images/why-this-matters-spotlight-bg.png` — unused, Bitcoin-specific, actual JPEG data under a `.png` name, and unresolved provenance.
- `frontend/public/videos/why-this-matters-bg.mp4` — byte-identical duplicate of `frontend/public/videos/why-this-matters-spotlight-bg.mp4`.

Also omitted during Phase 0B:

- `frontend/public/videos/why-this-matters-spotlight-bg.mp4` — referenced by preserved historical source, but not approved for addition and with unresolved provenance.
- All untracked operating-system metadata, including `.DS_Store`.

No replacement media was downloaded, generated, or invented. No neutral fallback source change was required because TypeScript validation and the production build completed successfully with the omitted references.

## PageShell decision

Repository search found no import or runtime consumer of `frontend/src/pages/PageShell.tsx` outside that file. Its active uncommitted modification was therefore excluded from the patch. The preservation branch retains only the file's committed baseline history.

## Asset decision table

| Asset path | Hash (SHA-256) | State | Referenced | Provenance status | Decision | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| `frontend/public/images/runtime-control-bg.png` | `73fb65fdd2f0b136924f9821b914f7482ddef68e7f33ad92de1964076082f515` | Untracked in active checkout | Yes, by `frontend/src/styles.css` | Unresolved; separate review required | Defer and omit | Hacker/cybersecurity visual identity is not approved for the evidence-grounded finance research direction. |
| `frontend/public/images/why-this-matters-spotlight-bg.png` | `581902e95c21acd763959643ba44d3a51ef592646fc4bab4546cdea619be57b8` | Untracked in active checkout; JPEG bytes with `.png` suffix | No | Unresolved; no licence conclusion made | Reject | Unused, Bitcoin-specific, misnamed file type, and unsuitable for the research identity. |
| `frontend/public/videos/why-this-matters-bg.mp4` | `05bf054ac8949a027418eb2531bea5c206a1527cd853a2f731f96760b688e957` | Untracked in active checkout | No | Unresolved; no licence conclusion made | Reject duplicate | Byte-identical to `why-this-matters-spotlight-bg.mp4`. |
| `frontend/public/videos/why-this-matters-spotlight-bg.mp4` | `05bf054ac8949a027418eb2531bea5c206a1527cd853a2f731f96760b688e957` | Untracked in active checkout | Yes, by `frontend/src/pages/WhyThisMattersPage.tsx` | Unresolved; no licence conclusion made | Omit in Phase 0B | Not approved for Git addition; provenance requires separate review. |

Already committed home-page videos were not removed or rewritten.

## Runtime-data and secret handling

- No `data/`, `outputs/`, uploaded document, runtime upload, generated report, log, coverage output, dependency directory, build output, cache, or virtual environment was imported or staged.
- A fresh ignored `.venv` was created in the canonical clone from `requirements.txt`.
- Frontend dependencies were installed into ignored `frontend/node_modules/`; the ignored `frontend/dist/` build was not staged.
- No real `.env` was created or copied. The canonical checkout contains only the tracked `.env.example`.
- No API key, credential, token, private key, environment value, or uploaded-document content was added to the patch, manifest, or commits.
- Staged high-confidence credential-pattern review reported no matches.
- The existing `.gitignore` excludes real environment files, private runtime data, virtual environments, dependencies, build output, caches, logs, and operating-system metadata.

## Historical Desktop checkout

The historical Desktop checkout was not used as a source, inspected in detail, copied, merged, modified, renamed, or deleted. It remains only as a temporary recovery copy pending separately authorized retirement.

## Validation commands

Clean audited baseline and preservation-branch validation used:

```text
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider
cd frontend && npm ci
cd frontend && npx --no-install tsc --noEmit --incremental false
cd frontend && npm run build
git diff --check
git diff --cached --check
git status --short
git diff --cached --name-status
git grep --cached -Il -E <high-confidence-secret-patterns> -- frontend/src
```

Additional integrity checks verified repository root, current branch, exact baseline and tag targets, patch and source checksums, lockfile hash, ignored generated artifacts, forbidden staged paths, MissionPageNav importers, and local/remote branch and tag state.

## Validation results

- Clean baseline backend: 35 tests passed.
- Preservation branch backend: 35 tests passed.
- TypeScript validation: passed on both the clean baseline and preservation source.
- Frontend production build: passed on both the clean baseline and preservation source.
- `frontend/package-lock.json`: unchanged; SHA-256 `942f4ba8fa3e2943bc70a747694c68d7e20c50d95cca33f505f49d30c9c82732`.
- Generated `.venv/`, `frontend/node_modules/`, `frontend/dist/`, and `frontend/tsconfig.tsbuildinfo` remained ignored.
- Source diff and staged diff whitespace checks: passed.
- Staged path review: passed; only the eight accepted source paths were in the source commit.
- Forbidden-path and tracked-secret reviews: passed.
- No fallback adjustment was made.

Warnings recorded separately:

- Backend tests emitted one `urllib3` `NotOpenSSLWarning` because the local Python 3.9 interpreter is linked against LibreSSL 2.8.3.
- `npm ci` reported three high-severity dependency audit findings. Dependencies and the lockfile were deliberately not changed in Phase 0B.
- Vite reported that the intentionally omitted `/images/runtime-control-bg.png` reference remains unresolved for runtime.
- Vite reported production chunks larger than 500 kB after minification.

These warnings did not fail the authorized validation commands. They are not treated as research findings.

## Known prototype limitations and interpretation boundary

This branch preserves historical prototype material. It does **not** represent the evidence-grounded research rebuild and does **not** contain validated research findings, experimental results, calibrated routing evidence, or independent verification.

Historical prototype statements or interface labels about automatic fallback, privacy, evidence verification, evaluator quality, research capability, provider behavior, and autonomous behavior may describe design intent rather than validated current behavior. In particular:

- UI labels such as fallback being enabled are not independent proof that every live-provider failure path falls back correctly.
- Server-side credential language does not by itself validate the complete privacy or security posture.
- Trace, evaluator, and report wording does not establish evidence grounding, factual correctness, calibration, or research quality.
- Portfolio and proof-of-work language is historical product positioning, not a scientific evaluation.
- References to future providers, local models, memory, exports, metrics, dashboards, or deeper evaluation are roadmap statements, not implemented Phase 0B capabilities.
- Omitted referenced media can produce missing visual backgrounds at runtime, although the build succeeds.
- Dependency audit findings and large-bundle warnings remain unresolved because changing dependency or application behavior was outside this phase.

Phase 0B establishes repository preservation and reproducibility boundaries only. The evidence-grounded system architecture and its evaluation must be implemented and validated in a separately authorized phase.
