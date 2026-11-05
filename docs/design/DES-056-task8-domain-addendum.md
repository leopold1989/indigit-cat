# DES-056 Task 8 — nominal procedural assembly domain

2026-11-02. Technical implementation addendum authorized by the parent; original DES-056, PRD, ACCEPTANCE_CONDITIONS and scientific gates remain unchanged. All newly specified geometry is **assumed**, original model design, not measured/OEM geometry or material physics. Fresh independent Flash review is required.

Current preregistered check profile: `DES-056-task8-nominal-3`; its source correction is not a runtime pass. Profiles 1/2, their preregistrations, red witnesses and intermediate green runs remain immutable history. The profile-2 execution started 07:03:05.295 UTC and ended unmet at its parent-amended 13:03:05.295 UTC bound. The separately authorized correction starts 2026-11-02T16:08:32.701Z. Its original 20:08:32.701Z deadline is historical: the parent's 2026-11-02T19:36:50.640Z amendment sets a finite six-hour bound ending 22:08:32.701Z from that same first dispatch, without a reset. No domain, numerical/scientific gate, command timeout or retry limit changes.

## Profile 3 preregistration — fixed material and finite unions

Registered before implementing the new fixed-material check. The old audit checked fixed fittings against moving envelopes but omitted fixed/fixed and fixed/case/liner/bell material. The frozen candidate-03 probe reports 3,700 fixed/case and 21,177 fixed/fixed triangle witnesses; these are surface witnesses, not independent physical defects or a containment proof. Live source hashes must be bound to the preserved candidate before editing.

Each native closed drawing primitive receives its own material solid identity and an explicit authored part name. Batch boundaries do not define independent solids: cylinder sides/caps, housing sides/caps, tube sectors and torus strips belong to their respective primitives. All fixed primitives, including hidden bay primitives, case walls, liners and bell, enter the check. No role or pair class is exempt. Existing shaft/moving-envelope certificates remain separate and unchanged. ICE modes 0–3 retain their full continuous phase domain; mode 0 includes the complete bay. Missing, open, degenerate or ambiguous material is UNKNOWN/FAIL, never PASS.

The shared geometry check tests represented boundary triangles using the existing exact intersection predicate, and tests containment in both directions with exact-orientation ray parity. Bounding boxes only select candidates. Before testing a declared local union, subtract its finite axis-aligned contact region from the tested triangle; every surviving portion still undergoes intersection and containment checks. A boundary-clear connected surface patch needs an actual inside/outside classification, so a wholly contained unconnected solid cannot pass merely because no triangles cross. Ambiguous clipping/parity is UNKNOWN. Contacts cannot certify the rest of a named pair.

Connection regions are authored alongside the actual construction, before audit execution, from endpoints and fastening dimensions. Pipe elbows and their clamps use the existing endpoint and tube/clamp outer radius. Block side ribs and mount bosses attach only to their own cylinder-side wall footprint; head posts, ignition stems/coils, cover rails/caps/filler, intake/exhaust runner ends, collector/turbo ports, engine mount ends and radiator/fan/hose fittings use their individual finite fastening or socket regions. No observed collision coordinates, learned pair table, broad role exemption or box around the whole engine may create a contact. Unregistered remote intersections remain failures requiring a geometry correction. Invalid regions (missing parts, same part, nonfinite/negative extent, or detached region) are rejected by the geometric check itself.

Primitive periodic seams must reuse the identical first vertex, and any material tube drawn with open ends must receive explicit caps before it can be classified as occupied solid. These closure corrections preserve the original nominal dimensions and exterior envelope; they do not define OEM material, mass or dynamics. All new quantities remain `assumed`. Tests must invoke the shared geometric path directly for crossing fixed material, wholly contained material, remote intrusion beyond a valid contact, invalid contact, separated control and finite authored-union control; canonical packet tamper rejection remains a separate test.

The 1 mm named diagnostic minimum, 1e-9 m seam tolerance, 1e-12 m projection guard, 2,000,000-cell budget, minimum hood cell width, phase [0,720] degrees, hood [0,65] degrees, all four modes, all component inventory and independent teaching clocks are unchanged. Native Release/CTest/registered happy/failure and actual Qt Save PNG+metadata/Cancel/Close need a parent native lease and fresh source/binary binding. Source readiness alone cannot close Task 8 or independent review. `solverReady=false`, `mapEligible=false`, scientific validation blocked.

### 2026-11-05：三项 review 阻塞修复的实现契约

- 固定材料拓扑预检先规范化三角面的无序坐标（含 signed zero），同向或反向重复面明确 `FAIL`；无向边计数为二及 shared-boundary 规则不能将双面薄片认证为闭合材料。失败发生在 `topologyValid`、construction/contact 和 pair 检查之前。
- 无 contact 时直接保留原始已校验三角面；有 contact 的裁剪片只用三个投影的 exact `orient2` 判断退化，不以浮点法向量平方或 epsilon 删除非零面积。裁剪的精确端点不插值；内部交点比例舍入到零/一或产生非有限坐标时返回 `UNKNOWN`，保留来源见证并阻止完整 coverage 声明。既有 projection guard 不变。
- `task8_native_checks.py` 不再使用会隐式无限 `wait()` 的 `Popen` context。`birth`、assignment/resume、`communicate` 异常先执行有界清理：已归属进程使用 owned Job，未归属 root 使用该进程保留句柄终止；receipt 保存原始异常、非零退出码和清理结果，原异常继续抛出。Job kill-on-close 先于读管道关闭。
- `studio_assembly_tests.cpp` 保留原 controls，新增同/反向重复面、单位及 `1e-100` 缩放的相交/双向包含/分离、微小裁剪片和数值不确定性控制；`task8_native_checks_test.py` 使用真实 suspended root，在独立有界 owned driver 下覆盖 birth、attach、assignment 后异常、communicate、非零退出及 timeout，无新依赖。

本段记录实现及回归契约，不审批科学状态或 Task8 总验收。实际执行命令、源码/二进制绑定和历史失败均在本次新建 `.omo` 收据中；不覆盖既有结果，不代表 Qt、CMake/CTest 或跨家族独立复核完成。几何仍为 `assumed`，`solverReady=false`、`mapEligible=false`。

### Profile 3.1 correction preregistration

The first complete affected native CTest batch (current candidate 02) passed `studio.display`, `studio.geometry` and `scene.studio_model`; `studio.assembly` rejected the declared contact between belt segments 0 and 51 before nominal pair evaluation. The direct crossing, wholly contained, finite-union, separated and invalid-contact controls executed with their expected results. This is not a nominal assembly pass.

The extra second/third-neighbour belt unions were mistakenly emitted across the long straight chord between different pulley arcs. Retain every belt segment and its coordinates, the first-neighbour endpoint connections, and the exact existing .012/.018 m local region half-extents. Emit extra short-chord neighbour regions only when both segments' endpoints belong to the same source-authored rounded arc. This is a construction-membership condition, not a collision-derived pair table or expanded contact region. Preserve the failed source/binaries/native output, then rerun the full affected batch after a new parent lease. No numeric gate, geometry envelope, phase/hood domain, mode or scientific state changes.

### Profile 3.2 correction preregistration

Candidate 03's complete affected native batch again passed the display, geometry and studio-model tests. Its assembly audit accepted the corrected belt declarations, then rejected an actual intersection between `case/block` and `coolant-upper/clamp-1`: 2,894 material pairs, 353,571 triangle checks and 25 containment checks were reached. The immutable candidate retains the exact triangle witness at the block's Y=.165 m wall, Z approximately .711 m. This remains a failed nominal assembly, with no Qt or scientific promotion.

The upper coolant hose is authored to terminate at the head socket, but its endpoint Z=.730 m and clamp outer radius .023+.0035=.0265 m allow the clamp to extend below the block's Z=.715 m top. Move only that endpoint and the centre of its existing finite head-socket definition to Z=.750 m. X=1.49 m, Y=.18 m, all intermediate hose points, radii, component inventory and the .035 m contact half-extents remain unchanged. The conservative clamp-to-block vertical bound becomes .750-.0265-.715=.0085 m, above the unchanged 1 mm diagnostic minimum. This is a 20 mm assumed endpoint geometry repair; the block is still a required non-contact pair and receives no new exemption. The current source must be rebuilt and the full affected/native and hood/Qt checks rerun under a new parent lease.

### Profile 3.3 source-only correction and failed-attempt stop

The third complete affected native batch passed display, geometry and studio-model checks, but rejected an actual `case/sump` versus `engine-mount/0.830000/-1.000000/segment-0` intersection: 5,288 pairs, 354,022 triangle checks and 46 containment checks. The unchanged `max3failedattempts` bound is now reached for complete native batches. No further native retry or conditional Qt stage is claimed or started in this execution; full Task 8 remains unmet. The failed candidate and all earlier attempts remain immutable.

The mount's first outward bend at |Y|=.25 m, Z=.44 m sends its .026 m-radius pipe down through the sump side before reaching the external rubber support. Change only that first bend to Z=.49 m, retaining the original attachment at |Y|=.15/Z=.49, external support at |Y|=.30/Z=.43, radii and finite connection regions. Apply the same authored symmetric bend to the four mounts. The first straight segment then has conservative vertical gap .49-.026-.459=.005 m to the sump; its clamp outer radius .0295 gives .0015 m. The descending second segment stays outside the sump in Y. These source bounds explain the local geometry repair, not a passing full assembly or hood certificate. No sump contact exemption is added. This source-only correction remains uncompiled/unvalidated after the failed-attempt stop, including against all other fixed fittings, all four modes, the complete hood domain and Qt.

## Domain and identity

Body coordinates are SI metres, X forward, Y left, Z up. Nominal engineering assembly uses the identity engine-to-body transform, closed hood, mode 0, fixed original wheel centres and zero steering/suspension displacement. Teaching uses the complete current Qt domain: continuous crank phase [0,720] degrees, hood [0,65] degrees, discrete assembled/inspection/cutaway/exploded modes 0/1/2/3, head/cover/sump offsets (0,0,0) or (.28,.52,-.20) m from `engineLayout`. There is no intermediate explosion slider. Teaching speeds 5/15/30 RPM, default 15, 90-degree single step, pause and seek remain independent of physical engine RPM. Camera/material controls do not change physical assembly. Exploded/cutaway/open-hood states cannot be admitted as engineering or CFD geometry.

ICE/EV native display assembly identities must differ, even with the same exterior. The EV bay has its own `original-electric-bay-display-v1` display identity and no instantiated I4 joints/firing-order metadata. The shared I4 asset may remain available for the separate teaching view; `instantiated=false` distinguishes availability from an actual vehicle instance. Missing mechanism geometry exports zero batches, no placeholder binary, an explicit `.display.unavailable.json` sidecar and the actual empty viewport image; an empty packet is never relabeled as a successful geometry payload.

The verified whole-model `assemblyHash` uses domain `studio-nominal-vehicle-assembly-2` + NUL, the original binary-encoded mechanism hash, the full native material-source fingerprint, and one byte for ICE/EV. `mechanismHash` retains the separate mechanism identity. Thus changing fixed fittings/skin/source or powertrain cannot retain a whole-model identity merely because crank dimensions stayed the same; appearance-only runtime controls do not enter it. The std-only component manifest remains mechanism-scoped and cannot claim a full material audit by itself.

The original r=.045 m, rod length=.16 m, crank Z=.45 m, cylinder X={1.50,1.27,1.04,.81}, 1-3-4-2 timing, valve travel=.009 m, hood hinge and exterior body coordinates are preserved. Continuous certificates cover the entire domain, not just sampled keyframes; the existing 0.25-degree trajectory and real Qt keyframes are independent correspondence evidence.

## Material and contact definitions

An outer packaging envelope is not filled material. The block, sump, head tray and cover are hollow procedural cases within their existing centre/half-size envelopes. Add 4 mm assumed walls, open mating ends, and actual rectangular shaft ports: crank port halfwidth/halfheight 30 mm about (Y=0,Z=.45), cam ports 21 mm about (Y=±.065,Z=.80), translated with the head. Case walls and port edges are emitted by the same native source used for clearance certificates. This adds explicit occupied walls/cavities rather than ignoring containment or treating the whole housing as solid. The block has four annular liners, inner radius .077 m, 4 mm wall, Z=.54–.70 m. Rendering and checks use the same dimensions.

The piston material is an open skirt with .025 m assumed inner cavity, retained .061 m outer radius and existing rings/crown. The wrist pin and small end are registered only in the local wrist joint region; the crank pin and rod big end only in the local crank joint region. Bearings and journals are coaxial joints at their explicit shaft ports, not a blanket exemption for every crankshaft/case pair. The crankshaft webs, pins and journals are one rigid component, and piston/rings/crown are one rigid component. Internal overlaps within one authored rigid component are constructive unions, not non-contact pairs.

Existing source places a .025 m-radius web at axial ±.037 m, giving zero axial separation from the .012 m-radius rod. Correct web geometry to radius .018 m and offset ±.032 m, giving .002 m separation. Existing cam/valve/spring drawings are prescribed teaching motion, not a solved contact cam profile: shorten valve stem to .035 m and lower the spring stack start to .021 m. This removes the old cam/stem/spring overlap and leaves a full-cycle .0015 m lower bound between the spring envelope and the lowest cam envelope. No fictitious follower contact or cam-contact solver is claimed.

After reducing the webs, 14 mm-radius axial hubs join their roots to the original journal endpoints at ±.062 m. These are constructive members of the same crankshaft, not new non-contact exemptions; the whole-journal continuous envelope already encloses them. The rod/hub axial lower bound is .032−.012=.020 m. This retains the original journal gap and its .050 m rod/journal bound while avoiding a disconnected crankshaft.

The complete current fitting/hood checks exposed additional actual source defects. Cam teaching-wheel radius becomes .047 m (original .058 m), with unchanged axes/half-speed and .012 m marker; the full circular sweep radius is .059 m. Inspection head posts move Y=±.10→±.13 m to clear the cams. The oil filler top moves Z=.890→.883 m, retaining base/radius, after a captured exact inner-hood intersection. The accessory belt follows a rounded outward offset of the original three pulley centres, 51 mm centreline radius, 6 mm tube, arc steps ≤7.5°, in hub plane X=1.6625; the original three chords at X=1.68 crossed pulley/spoke material. The new belt path avoids the moving display wheels rather than exempting those intersections. These are assumed geometric repairs; no belt tension/forces are modeled.

The flywheel is centred at crank Z=.45 and extends to radius .147 m including the marker. Replace the intersecting filled transmission display envelope with an open bell tube in the same axial range [.48,.70], inner radius .151 m and outer radius .160 m, coaxial with the crank. This is an explicit assumed geometric repair, not a change to physical mass/inertia/transmission dynamics. Cabin-floor and firewall opening checks remain required.

The hood occupied skin is the canonical exterior Hood triangles and an inner panel retaining the original inset X=[1.05,2.23], |t|≤.71, at 12 mm inward Z. Its exact vertex map is X'=1.64+(X−1.64)*1.18/1.24, Y'=Y*.71/.76, Z'=Z−.012. Consistently oriented folded sides join the exact outer boundary to that panel. A full-width vertical return was rejected by a captured fender-intersection witness; the original inset is necessary. Rotation is the existing rigid hinge transform throughout [0,65]. The body/hood parting seam and mathematical hinge are intentional contacts only on the shared boundary at the closed limit; no finite penetration away from that boundary is exempt. Support lower anchors are (1.25,±.50,.78), after captured tower interference and approach-angle diagnosis; upper anchors are the actual canonical inner vertex nearest the original authored mount top(1.65,±.68). Rendering and checks use that same vertex, not an off-surface analytic approximation. Support ball attachments are local to those endpoints, radius at most .03 m, with zero penetration permitted outside the ball and 1 mm retained against all unconnected material. All authored ICE and EV bay components remain present for packaging checks even when hidden in a closed-hood display.

Static fitted pipe/clamp/manifold/mount interfaces are constructive component unions only at their authored endpoints/fastening regions. Their unconnected portions, every moving mechanism versus occupied case/liner material, and the complete hood versus bay/engine/pipes/accessories/body are non-contact checks. Nothing is excluded merely because it is called teaching, hidden, cut away or exploded.

## Certificates, failures and limits

Preserve the existing 1 mm assumed diagnostic minimum for named separated pairs. Parting seams and registered joints have zero-gap contact semantics with DES-056's unchanged 1e-9 m numerical seam tolerance; this is not permission for material overlap. Enumerate continuous phase envelope bounds for rods/webs/journals, adjacent cylinders, piston/liner, crank/piston, piston/valve, cams/valves/springs, case walls/ports, bell/flywheel, floor/firewall and head/cover/sump in all four discrete layouts. Nonidentity engineering transforms and dimensions violating any required bound are rejected. Missing geometry produces no placeholder solids and cannot be admitted.

Hood certification operates on complete canonical emitted triangles, including the inner skin/folds and hidden bay primitives. The packet's complete batch inventory, topology, transforms and coordinates must first match the current canonical producer; omitting or altering a required part is failure. The occupied skin is checked for exact represented-triangle self-intersection with only exact shared-simplex contact allowed. Outward-rounded sine/cosine intervals bound rigid rotation over each angle cell: on [0,65*pi/180]<1.2, degree-19/18 Taylor recurrences use explicit alternating-series remainders (<3e-16/<2e-17) and a 512*long-double-epsilon*absolute-term-sum roundoff bound, followed by outward binary64 conversion. Sin/cos monotonicity on this complete domain gives inclusive cell ranges; this does not depend on unchecked libm critical-root accuracy. The unchanged 1e-12 projection guard covers coordinate arithmetic at DES-056 scale. Separating-axis bounds certify complete cells, subdivision resolves candidates, and actual intersections/insufficient clearances produce witnesses. Circular accessory sweeps use exact convex disk support bounds; a conservative envelope overlap is UNKNOWN, not a claimed material-intersection witness. Exhausted/ambiguous cells remain UNKNOWN, never PASS. No ordinary finite phase/hood sampling is a continuous certificate. Raw proof, minima/witnesses, geometry/source identities and real Qt correspondence must be retained in the current attempt.

Full-vehicle steering/suspension hardware and unrelated cabin/body material assumptions remain unvalidated. Passing these complete nominal Task 8 checks does not set solverReady/mapEligible, establish CFD closure, calibrate a vehicle, certify safety or change any scientific gate. Repairs change the native source/assembly identities and invalidate old derived assets; Task 16/17 require the new interface/source hash handoff.

## Geometric change accounting

Exterior hood/body vertices, wheel centres, crank/rod nominal dimensions and timing do not move. The four cases retain their original centre/half-size envelopes; formerly filled/bevelled presentation housings become explicit rectangular wall/port material inside those envelopes. Original material volume was undefined (outer display surfaces were not a casting), so no invented before/after material mass or volume is reported. New occupied hood material volume and edge counts are measured from the actual emitted closed mesh in `happy/hood-skin-topology.json`. Boundary/nonmanifold and same-direction edge counts must both be zero, signed volume positive. The old open inner patch had no closed material volume; no fictitious volume difference is inferred. Explicit changed dimensions/displacements above are retained in source and the red/green evidence, including the support lower-anchor displacement sqrt(.07²+.08²+.02²)=.1081665383 m from the original source. Unchanged exterior envelopes do not imply scientific geometry or vehicle accuracy.

## Inventory-first diagnostic delta (2026-11-03; source phase, unverified)

The new `assembly-inventory-repair-20261102T211308Z` checkpoint preserves the closed three-failure checkpoint. Its starting display source fingerprint was independently recomputed as `ca005780a78470b8bd53b71c241b1699645d9bde1f49c1ea6d41c299ad6c9791` using the ordered CMake display-input manifest. No construction dimensions, endpoints, contacts, clearances, material predicates or scientific gates change in this diagnostic delta; the existing mount first bend remains Z=.49 m and remains unvalidated.

`auditStudioFixedMaterial` retains production fail-fast behavior. The diagnostic collector shares its topology/contact preflight and one pair evaluator. After valid prerequisites it records one first decisive witness per unordered closed primitive-solid pair, then advances to the next pair. A pair with no decisive witness still evaluates all surviving clipped faces in both directions. This is not an inventory of every intersection within a failing pair. Witness arrays follow the labelled first/second primitives; direction and original source/target triangle indices preserve reverse-direction attribution. Containment has no target triangle witness and records that absence explicitly.

The canonical engine adapter compares the full current packet manifest and binary against the internally produced packet before nominal collection. Per-mode reports retain source and asset digests, primitive IDs/parts/roles, contact IDs/regions, preflight validity, pair-class ownership, counters, omitted/unvisited counts and completion separately from severity. A malformed precondition prevents nominal pair certification. Failure and UNKNOWN records remain sticky when subsequent pairs are visited or budgets expire.

Scope correction: the fixed checker still skips non-fitting/non-fitting pairs. Earlier blanket wording about no pair-class exemption must not be read as a certificate for this class. No existing all-pair certificate or source-authored same-component construction identity has been established here; the diagnostic reports this class as UNOWNED, counts all its omitted pairs, and cannot return nominal PASS for an otherwise empty failure inventory. It does not blindly remove the skip or invent role/pair exemptions. The parent must decide any unresolved coverage gap before candidate geometry work.

The only diagnostic entry point is the existing assembly test binary with `NEW_EVIDENCE_DIRECTORY --material-inventory`. One invocation shares an absolute deadline across modes 0-3, retains at most 256 failing/unresolved pair records per mode, and preserves the existing 2,000,000 material-counter ceiling per mode. This counter counts self-intersection candidates and surviving clipped source triangles, not all predicates. The parent runner must also enforce the smaller of 300 seconds and its existing applicable timeout. Invalid prerequisites or incomplete enumeration stop further modes; an unowned coverage result blocks candidate advancement. There is no automatic budget expansion or inventory retry.

The additional records and the two test-binary switches are needed to distinguish independent collisions and bind their source identities without adding a second checker or a generic diagnostic framework. Controls cover default-one/collection-two collisions, input reversal, reverse containment ownership, remote intrusion beyond a finite contact, valid local union, invalid topology/contact/canonical inventory, coincident boundary rejection, deliberately ambiguous parity rays, sticky UNKNOWN/FAIL, and record/counter/deadline exhaustion. The pre-existing trajectory, continuous engine/hood certificates, admission negatives, Qt Save/Cancel/Close evidence and independent Flash/high review remain required. Source checks and these unexecuted controls do not complete any native or Qt gate.

## Parent-authorized construction candidate 02 (source only)

The first bounded inventory is retained as FAIL: canonical mode 0, invalid clamp-1/pin declaration 433, zero visited pairs, modes 1-3 unvisited and 2,628 UNOWNED scope pairs. The completed Astra follow-up identified the four symmetric over-authored declarations and a disconnected vertical sump-flange outline. Parent decision `parent-construction-decision-01.md` now authorizes one coherent source correction and preparation of one additional distinct-candidate inventory after independent Flash review and a new exact lease. Absolute inventory count is amended to two total; the original 2026-11-03T01:13:08.547Z deadline and old three-failure stop remain unchanged. This supersedes the earlier diagnostic-only geometry freeze only for the expressly authorized flange and bell mounting construction.

The pin socket expansion is replaced by its exact segment-1/pin declaration, preserving pin/rubber and pipe connections. No mount endpoint, .49 bend, clamp, pin or unrelated fitting geometry moves. The sump flange becomes a horizontal annulus inside outer X[.700,1.610], Y[-.177,.177], Z[.452,.468], inner X[.719,1.591], Y[-.156,.156]. Six closed cells retain the crank-port end opening |Y|<.030. The resulting .021 m side and .019 m end lands have positive-volume engagement with the sump and block; this is explicitly assumed geometry, not physical strength or manufacturer intent.

Two separate closed bell mounting lands occupy X[.691,.719], |Y|[.149,.177], Z[.452,.468] in the assembled layout. Their X dimensions derive from one bell-wall thickness (.160-.151) and the flange end land; their inner Y derives from bell inner radius minus half the .004 m case wall. They have common interior material with the bell and flange/casing unit, without moving the bell or treating observed polygons as a permission table. Finite bell/land and bell/flange mating envelopes add one source case-wall thickness around each land for local edge skins. All material outside those source-derived envelopes remains subject to unchanged boundary and bidirectional containment predicates. New lands enter the same topology, case/envelope, hood and all-pair paths as other occupied material. Exploded lands follow the sump; lifted/absent assemblies emit no dangling bell mating declarations.

`assemblyCaseConstruction` emits mode-specific cell identity and finite adjacency directly from source construction. The checker validates complete unique cell membership and exact closed cuboid geometry, then accepts only the exact source-cell intersection of each declared join. Other nonfitting pairs, including liner/liner, liner/case, bell/case and disconnected same-instance cells, use ordinary materialPair. Both production and diagnostics validate canonical packet cell identities. Coverage partitions every pair into checked, certified, unresolved or unvisited; no role, part-name or blanket casing waiver remains. Production nominal PASS requires complete coverage as well as material PASS.

Diagnostic contact preflight now collects all invalid declarations once, independently recording contactEnumerationComplete, checked/unvisited contacts, both named sides and reach. Invalid topology/construction blocks dependent contact checks; invalid contacts block all pair certification. Contact problems and pair witnesses share the same 256-record cap. Default production still stops at the first invalid declaration. The 2M counter, 1 mm named gate, applicable seam/projection guards and continuous domains are unchanged.

Native regressions are preregistered for four-invalid collection versus first-invalid default, malformed/missing contact input, topology block, shared cap, finite source seams versus moved/missing/duplicate/rogue cells, changed ports, all-nonfitting crossing/containment/separation, undeclared bell/flange touch, actual emitted pin/segment and bell/land engagement, and all four source-case construction fixtures. These new assertions are not yet compiled or executed. Source-only dimension arithmetic and formatting checks are not material, native, Qt or scientific acceptance. The full rationale, before/after hashes, raw-red preservation and exact future commands are handed off under `source-correction-02/` in the authorized checkpoint evidence directory. Full Task8 remains false; nominal source=assumed, scientific validation blocked, solverReady/mapEligible=false.

## Coherent engine-bay checkpoint 20261103T011010Z (source only)

Candidate 02 remains CLOSED_UNMET with both inventory grants spent and all 94 material pair failures immutable. The separate parent-written engine-bay checkpoint authorizes one coherent source reconstruction based on the complete 24-group triage, not a third inventory. Its source deadline is 02:40:10.075Z and overall deadline 05:10:10.075Z on 2026-11-03. This source revision has not been compiled, run or independently approved.

`engineBayConstruction` now describes the assumed body frames, face/axis/section sockets and complete conduit approaches together. Real annular necks and source-machined openings connect distinct plenum inlet/four outlets, four independent exhaust runner entries to an actual hollow collector, radial volute entries, axial throats/outlets, and separate front case coolant/return ports. Raw intake, hot/cold charge, coolant and reservoir paths are independent. Four mount anchors and tower/exterior/hood/kinematic references stay fixed; filter/boss choice, cooling-stack frames, airbox/reservoir supports and low-profile harness supports are reconstructed as actual checked material. Finite unions come from endpoint frames, sections and real neck/boot/cast geometry; failed IDs or witness bounds are not production inputs. Source-case identity and all ordinary material/envelope/topology gates remain active for every new part.

Every original 676 connection input and 144 finite join input is retained or assigned a source reconstruction owner in the new evidence ledger; all 24 groups and four mode memberships have a construction/control matrix. Counts are input reconciliation, not newly emitted/native measurements. The complete source rationale and source-only numeric/format/hash evidence are in `.omo/evidence/three-qt-full/engine-bay-construction-20261103T011010Z/` under ROOT. No scientific or hydraulic/electrical/manufacturing performance is inferred.

Containment diagnostics now state `source patch inside target material`, preserving FAIL and the exact parity/intersection predicates. The full acceptance material phase retains independently valid complete FAIL modes with sticky overall failure. Invalid, ambiguous, exhausted or incomplete prerequisites still block dependent work. Production fail-fast and all numeric gates remain unchanged. The full acceptance driver performs one shared-deadline four-mode collection and then uses its internally obtained evidence for continuous packaging; it rejects the old standalone --material-inventory path. A separately reviewed, hash-bound parent lease is required before the single later full affected native batch; no old grant transfers. All original registered cases, trajectory/continuous/hood gates, actual Qt standard Save/metadata/Cancel/Close/viewport, downstream identity rebinding and independent full review remain unmet for this source.

## Saved-candidate completion checkpoint 20261103T030435Z

The previous checkpoint remains CLOSED_UNMET, including the late test edit and stale 02:33 checks. This new, separately dispatched checkpoint reuses its exact saved 19-file baseline. The fixed dispatch/deadline are 2026-11-03T03:04:35.002Z and 07:04:35.002Z. At most three failed implementation verifications are allowed; a repeated consecutive failure signature stops work. Local source/helper work is authorized; targeted compilation and material controls require a new parent shared-resource lease. The later full acceptance still requires independent Flash/high source review and a separate grant. No standalone inventory is available.

The radial volute neck now starts at the mean X of outer section vertices 62 and 63, and ends at the retained +.130 m port face. This finite shoulder can engage only terminal sectors 62/63: all earlier represented triangle vertices lie below its start plane. The axial throat retains its .044/.025 m outer/inner radii and connects the complete 64-sector inner casting. The maximum scroll inner radius is .074-.031=.043 m. Neither membership uses vertices found inside a contact region. Finite permissions enclose the authored shoulder or throat intersection plus the existing wall skin; all remote material remains checked. Four-mode tests retain all 66 scroll/neck solids per housing, check interior microvolumes in both members of each axial/radial engagement, and remove/restore direct radial joints. These are actual emitted-geometry controls, not name-membership assertions.

The collector connection descends outboard of the rear casing at X=.6615,Y=-.55 before traversing Z=.48+headLift and approaching the radial exhaust port at X=1.40,Y=-.33. This avoids re-entering the collector/runner ports or the independent charge corridor. The downpipe crosses at Y=-.22, leaving 1.5 mm between its full clamp envelope and the retained -.184 m rib envelope, then descends at Y=-.46. The raw inlet uses a direct upper X passage to X=1.20 and a separate outer Y=-.66 axial approach. Endpoint axes, sections, mode offsets and the retained downstream attachment are unchanged in meaning. Source-only capsule arithmetic includes every active route and end clamp: the current minimum route/route lower bound is approximately 8.64 mm in mode 0 and 21 mm in modes 1–3. This is a route separation bound, not a full material or hood acceptance certificate.

The oil filter remains at X=1.27 between mount corridors; moving its centre to Y=.23 gives 3 mm separation from the .184 m rib/boss envelope. Its real annular mounting neck bridges to the rib/boss and enters the filter. The canister no longer has an asserted direct rib/boss union. The harness terminal boot spans Z[.856,.883], entering the existing coil by 4 mm while retaining the wire terminal at .865 and the prior top envelope. Only the boot contacts the coil; only the vertical wire terminal contacts the cover, and the horizontal terminal wire contacts the cap. No transitive pipe/host or wire/boot permission is introduced.

Tests enumerate current four-mode connection/cell membership, actual host/neck, terminal/neck and terminal-clamp/neck units, every changed support joint, and the named complete circuit units covering the 24 diagnosis groups. Local removal controls must expose real intersections, with the correct finite joint restoring PASS. Unexpected independent material-control results are retained together and force nonzero exit before any nominal acceptance phase. Wrong/oversized/detached source joints, malformed/open/missing/duplicate cells, remote crossings, common-host nontransitivity, contained-patch diagnostics and all original controls remain. The existing predicate implementation, tolerances, mechanism, exterior and continuous gates are unchanged. Local control results must be bound to current source and test hashes; no result is inherited from the previous checkpoint. Until those controls execute under the requested lease, this remains an implemented candidate awaiting local proof, not SOURCE_READY or completed Task 8.

The first separately granted local feedback built successfully, then reached the 60-second control bound while checking mode3 sockets. Its two already recorded unexpected results are symmetric fan-support/radiator intersections outside the finite .030 m terminal. The 639 partial files, source, binary and process receipts are retained; this is failed implementation verification 1, with normalized signature `timeout60/mode3socket+fan-support-intersections`. Owned Job active0 and held root exits were recorded before yielding the lease. No full inventory, full acceptance or Qt ran.

The accepted second source hypothesis replaces each oblique fan support with three real pipe segments and clamps. The original fan and radiator endpoints and .008 m radius stay fixed. Two intermediate points at X=1.815 make the final approach normal to the radiator X face; the finite .030 m joint rule is unchanged. Tests now check each complete host with all its necks once, including neck/neck ordinary pairs. Each socket still supplies an actual emitted intersecting host member, FAIL with its unique direct joint removed, and PASS when restored. Bounds only select candidate members; the unchanged material predicate proves engagement. This retains the full host/cell check and individual removal result while eliminating repeated full-host checks. Current partial results do not prove this new candidate; its build/control execution needs a fresh hash-bound parent grant, under the same 60-second limit.

## 2026-11-05 隔离 Task8 根因修复与新阻塞（非整体验收）

本节只记录本次新执行，不覆盖上述历史失败。指定隔离 worktree 为
`.omo/task8-isolated`，基线严格为 `5cf21cf457bb932cf16b3685b0d3663c38b43b4d`；
12 个 parent `candidate.json` 声明文件先按 RAW 字节长度/SHA256 验证，再按
`sourceLocator` 恢复相对路径。parent overlay、manifest、归档证据与其他 checkout
保持只读。没有提交、安装、V: 映射、Qt/CFD/admin 或嵌套派发。

### 精确谓词热点

闭合 cylinder/torus/housing 的端盖及共享端点大量触发精确 dyadic 零判定；
接触 reach 预检还对不相交的三角面调用接触盒 12 个面的精确谓词。
`orient2`/`orient3` 现在仅对重复的**完全相等**坐标和轴对齐共同平面返回数学上的
精确零，不新增 epsilon、不更改浮点过滤器/dyadic 后备。`materialReachesContact`
先对 solid/triangle 与接触盒做 inclusive AABB 候选筛选；盒相交仍必须经过原来的
精确边界/双向包含路径，不能证明接触。包含盒中心的 solid 仍走 containment 后备。
自交候选和 surviving source triangle 的计数、2M 上限、UNKNOWN/FAIL 传播、
1 mm 门槛、1e-9 seam、1e-12 projection guard 和四模式连续域均不改变。

新增 `studio.material_hotspot` 以完全相同的三实体/三个有限接触做 20 次完整审计：
修改前 2663.9 ms，修改后 357.046 ms，单次 `triangleTests=6203`、
`containmentTests=0` 均相同。这是局部 wall-clock 证据，不是 P95/整机性能验收。
回归同时保留共面 overlap、允许/不允许共享边界，以及正 subnormal 非零分离，
防止将极小距离错误当作精确零。

### 实际支撑安装座，非传递式 permission

保留 fan/radiator 原终点、三段路径、.008 m 管半径及 .030 m terminal joint
规则。在两侧添加 `assumed` 闭合 annular radiator-seat：
X[1.852,1.880] m、Y=±.54 m、Z=.58 m，外/内半径 .012/.006 m。
只为 segment/seat、clamp/seat、seat/radiator 发出直接有限连接。
segment/radiator 没有直接或传递豁免，其独立无-contact 检查 PASS。

原来的 source-hypothesis-03 提案遗漏了较粗夹箍自身的 host engagement：
实际夹箍 .0115 m 最大外半径与圆角 radiator 有真实交叉，安装座不能传递豁免它。
本次完整四实体控制发现这个真实交叉，保留原有 clamp/radiator 直接有限连接，
单独 remove=FAIL、restore=PASS 证明。两侧每个座/段/夹箍/host 接口均做实际
emitted geometry 的 remove/restore 和 detached/moved-material 反例，不仅检查名字。
没有修改材料动力学、质量、求解器、物理 RPM 或科研状态。

### 已执行结果与明确的新阻塞

注册 MinGW GCC 13.1.0、三个运行 DLL、Python 3.12.6、CMake/Ninja 的 RAW 哈希
与 parent `runtime-prerequisites-20261104/toolchain.windows.json` 一致。
直接 CMake 配置先失败 exit1：MinGW ld 不能打开 Unicode 绝对 CRT/库路径，
系统也未提供 ASCII short path。没有绕过 compiler gate 声称 CMake 成功。
随后只复制已验证现有 MinGW 到拥有的 `.omo/task8-toolchain`，逐文件比较 RAW
SHA256，用相对 `GCC_EXEC_PREFIX`/`-B` 直接编译；没有安装或换工具/驱动器映射。

复现入口（必须在隔离根目录执行；每次使用新的 build/output 目录）：

```powershell
& 'C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe' tests/task8_native_checks.py `
  --registration '../../codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104/toolchain.windows.json' `
  --build .omo/build/green-controls --test controls --output .omo/results/green-controls
```

同一入口另以 `--test hotspot|geometry|display|model` 和对应新目录运行。
实际命令数组、cwd、PID、退出码、wall time、原始日志 SHA256、源码/二进制 SHA256
分别位于 `.omo/build/<name>/{compile.json,compile.log,source-hashes.json,binary-hash.json}`
与 `.omo/results/<name>/{run.json,run.log,raw/}`。这些是当前隔离候选的执行证据，
不是 CTest 注册/Qt 运行/最终科学复核的替代。

| 当前执行 | 编译 exit | 测试 exit / wall time | 含义 |
|---|---:|---|---|
| red-hotspot | 0 | 1 / 2.812 s | 先写回归证明原 overlay 缺少实体座 |
| green-hotspot | 0 | 0 / .907 s | 双侧完整座接口、detached 与精确零反例通过 |
| green-controls | 0 | **1 / 22.640 s，非 timeout** | 60 s 内完整局部 controls，892 个原始文件，1 个 unexpected result |
| green-geometry | 0 | 0 / 4.907 s | 现有 geometry 正负例通过，solverReady=false |
| green-display | 0 | 0 / 26.375 s | 现有 display 回归通过，scientificStatus=UNKNOWN |
| green-model | 0 | 0 / .125 s | 现有机构/教学时钟回归通过 |

`green-controls` 保留 overlay 中已有的 AssemblyRequest aggregate 两条
missing-field-initializers warning；编译退出 0，不隐藏警告。
全部 generic crossing/containment/remote/invalid/cap/deadline/ambiguous 控制与
四模式 source socket/route/support 控制均执行，未删减测试或改预期。
唯一不符合预期结果为
`G18-complete-cooling-and-supports` 中
`intercooler-cold/neck` 与
`intercooler-frame/1.000000/0.000000/clamp-2` 的
`unapproved fixed material boundary intersection`：
pairs=886、triangleTests=150566、containmentTests=115。
精确双方三角 witness 在
`.omo/results/green-controls/raw/happy/G18-complete-cooling-and-supports.json`；
目录名 happy 是按预期生成的路径，文件内实际 `status=FAIL`，不表示通过。
这是先前 60 s 截断尚未抵达的 G18 实体冲突，不是 fan-seat 接口失败；
本次保留并作为新的构造阻塞交回，没有增加 neck/clamp contact 或移动另一个支架。

**Task8 整体仍未完成，不能推进依赖验收。** 局部 timeout 根因和 fan 接口已取得
软件证据，但完整 controls 仍红；完整 native affected CTest、连续四模式 packaging/
hood certificate、完整 happy/failure receipt、Qt Save PNG+metadata/Cancel/Close/
viewport 对应、format-check/跨家族独立复核、后续 Task16/17 source rebinding 均未关闭。
用户手工启动最终跨家族复核，本次无嵌套派发；
最终标签始终为 **科学 UNVALIDATED / 未经独立复核**，
`solverReady=false`、`mapEligible=false`，无 OEM/calibration/safety/CFD 宣称。

## 追加 Task8 授权后的隔离 native 修复闭环

用户追加授权原文为「我给你权限，处理task8」。本节记录同一独占
`.omo/task8-isolated`、同一 `5cf21cf457bb932cf16b3685b0d3663c38b43b4d`
基线上的后续候选；上一节及所有失败目录保留原义，不把旧失败改写为通过。
本节取代上一节“controls 仍红”的当前候选判断，但不改变任何冻结验收状态。
没有编辑 parent、manifest RAW 原件、归档证据或其他 checkout，没有提交。

### 按实际 witness 修复构造

- G18：intercooler 两侧支撑末端 Z 从 .290 m 改为 .285 m。实际
  cold/hot neck 与 clamp 的间隙分别为 .00350497/.00550497 m；
  原支撑/host 的 remove FAIL、restore PASS 仍成立，没有 neck/clamp 豁免。
- mode 0 的 collector/airbox 冲突：airbox X 前移 .015 m 到 1.695 m，
  socket face 及支撑 terminal 从同一个 body 定义派生，保留 .010 m embed。
  未删除 airbox、collector 或支撑。
- 四模式 collector 外部 approach X 从 1.400 m 改为 1.410 m，socket
  端点不动；非末端段与 neck 的实际 X 间隙为 .009 m。
- 四模式 downpipe 保留 outlet 与最终 attachment。先沿 outlet 的 +Y
  法向退出到 `(1.20,-.202,.62+h)`，垂直上升到 Z `.692+h`，再经
  `(1.10,-.22,.692+h)` 横穿。横段处于 outlet neck 上方、head neck
  下方及 retained mounts 上方，实际 outlet-neck 间隙 .002 m。
  `.52+h` 降通道撞 mount、直接斜首段的 cap 重入 turbo-outlet、只有
  .018 m Y 弦的 clamp-2 撞上一竖段，均有独立失败目录。最后一项通过
  增加该弦的 .100 m X 行程修复，不增加 second-neighbour contact。
  G06/G21 控制现在包含曾遗漏的实际 neck、host 和非末端路线组合。
- 连续 hood 新 witness 先定位到下支撑穿入 inlet hose，红测实际
  closed-strut/inlet envelope gap 为 -.0283273 m。只提高下支点到
  Z=.815 m 的候选虽清除 inlet，却仍在 30 mm 接头球外碰 hood-inner。
  最终下支点为 `(1.48,±.50,.815)` m，相对恢复 overlay 前移 .230 m、
  抬高 .035 m，缩短浅角接近段；保持 hinge、actual upper inner-skin
  vertex、.009 m 杆半径及 .030 m joint ball 不变。最终闭合位置
  strut/inlet envelope gap 为 .00676383 m。未扩大 hood contact 或
  绕开连续证书；完整 ICE/EV hood [0,65] 证书实际执行通过。

以上坐标均为 **assumed** 原创构造，单位 m、body X forward/Y left/Z up；
不代表真实 gas strut 结构、车辆材料、质量、应力、安全或物理连接验证。
原 1 mm 非接触诊断、1e-9 seam、1e-12 projection guard、2M cell、
phase [0,720]、hood [0,65]、四模式及全库存不变。

### 最终绑定与实际命令

全部命令从隔离根执行，使用已注册 Python 3.12.6、MinGW g++ 13.1.0。
工具副本逐文件 RAW 比较；无安装、V: 映射或其他 checkout 的二进制。
每个编译/测试 root suspended 后加入 `OwnedJob` 再 resume；收据中的
`unexpectedActiveDescendants` 和 `ownedJobActiveAfterCleanup` 均为 0。
编译上限 120 s、局部测试 60 s、原完整 native 120 s，没有延长旧限制。

可复现入口（`<new>` 必须换成尚不存在的独占相对目录）：

```powershell
Set-Location '<parent>\.omo\task8-isolated'
& 'C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe' `
  tests/task8_native_checks.py `
  --registration '../../codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104/toolchain.windows.json' `
  --build .omo/build/<new> --test assembly --output .omo/results/<new>
```

同一入口的 `--test hotspot|geometry|display|model` 是真实已实现选项。
实际 build/output 名称及测试收据：

| 名称 | 编译 exit | 测试 exit / 时间 | 已执行范围 |
|---|---:|---:|---|
| short-strut-full-native | 0 | **0 / 53.016 s** | controls、四模式完整材料、连续 engine、完整 ICE/EV hood、46,096 poses、admission negatives |
| short-strut-hotspot | 0 | 0 / 1.281 s | 精确零/非零、fan seats/direct clamp、detached/moved、四模式 route、G18、strut/inlet |
| final-geometry | 0 | 0 / 5.875 s | 原 geometry 正负例 |
| final-display | 0 | 0 / 29.531 s | 原 display 回归 |
| final-model | 0 | 0 / .172 s | 原机构/教学时钟回归 |

每项 `.omo/build/<name>/` 保存 compile.json/log、source-hashes.json 和
binary-hash.json，`.omo/results/<name>/` 保存 run.json/log 及原始产物。
最终 assembly/display input fingerprint 分别为
`becf36772f23ebabed564b9e7c7a98efd265de3b049313a363c6a5fe555a7cb6` /
`668f464c3cc3466082235b35fa4d3b1b302cbc4481726d81bb42a13ab2c10501`。
完整 native executable RAW SHA256 为
`a38a85d3380896c089f9d8dfb8da53187308bcf8be08d5131b7910d4e0d6e029`，
对应 run.log SHA256 为
`fc3214912562d9c00af53767c67d39f6c245806b0279898f05209e307121ab2e`。

四模式 `material-phase/mode-*.json` 均 complete/coverageComplete，
visited/total pairs 为 315615、162735、131841、151525；
各自 omitted/unvisited pairs、unvisited contacts、combinedProblemRecords
均为 0。`material-phase/receipt.json` reportedModes=4/unvisitedModes=0。
`happy/receipt.json` maxRodErrorM=8.326672684688674e-17、
maxHoodRigidErrorM=8.881784197001252e-16；hood skin boundary/nonmanifold
及 same-direction edges 均 0，signedMaterialVolumeM3=.020466748472713986。
这些是当前程序/构造的软件证据，不是实车精度或科学验收。

另外执行当前 `studio_assembly_qa_test.py` 中仅 native full-cycle case，
重算真实 trajectory/hood；核验 22 条 admission rejection 及现有
missing/open/detached/crossing/containment 负例。首次附加核验误用不存在的
`material-phase-receipt.json` 路径，exit 1 保留；按实际源码改为
`material-phase/receipt.json` 后，新目录
`.omo/results/final-native-artifact-check-path-fixed/` 核验 exit 0。
未补造收据、未重跑 native 求证，未把 native-only case 算作完整 Python/Qt gate。

### 收口与未关闭门

按“verified coherent Task8 repair 后交接”的分配边界，本次 native root-cause
repair 已有闭环；**Task8 整体仍未完成**。隔离 Qt executable 未构建/部署，
Qt 69 captures、Save PNG+metadata/Cancel/Close、完整注册 happy/failure、
CLI 教学 RPM 写 physical-config 的真实拒绝尚未执行；需要适用的新
source/binary/context binding 和 OwnedJob 监管，不能继承 Task15 grant。
最初隔离 CMake configure 的 Unicode CRT/link 路径失败仍保留；上述直接
编译通过不等于 CMake/CTest 或 `format-check` 通过，这些门未关闭。
parent 集成到 current native-v2 后必须重绑定并重跑受影响/Qt 门，
不能直接把本 worktree 的原始 overlay 或派生资产覆盖进当前 main。

用户手工负责最终跨家族复核，本次无嵌套派发或独立审批。状态始终为
**科学 UNVALIDATED / 未经独立复核**，`solverReady=false`、
`mapEligible=false`；Task16/17 依赖验收尚不能关闭。

## 2026-11-05 父分支集成 R3：替代上述 NOT-RUN 的当前工程证据

本节只更新当前候选，不改写前述隔离历史。12 文件 overlay 经修复后以
三方合并集成，保留父分支后续 native-v2/CMake 变化。
重复面、无 contact 极小三角面下溢、非流形 vertex link、重复面 JSON
见证及 suspended root 异常清理修复均有直接反例；exact predicates 与
direct finite contact 不引入新公差，不允许传递豁免。

固定工具链真实 Qt/CLI 构建、部署及最终 R3 增量构建已通过。
中文路径问题通过本工作区独占临时 W: 构建别名、CTest 与 adapter
所有权范围内 ASCII 相对数据参数解决；没有修改共享 R:/V:、安装工具或
把 `u8path` 当作窄 argv 的修复。
R3 定向 CTest 5/5、注册 happy 112.532 s / failure 59.141 s 均 PASS，
cleanup confirmed；原 native 120 s、Qt 90 s 上限未放宽。
全部 1390 / 981 个产物 binding 已逐项核验；context 的 1792 个候选文件
与 native 208 文件在文档发布编辑前核验。

当前 Qt 69 captures 已自动核验；协调者实际看 8 张、非全部人工复核。
真实 QFileDialog 保存完整车身 PNG+JSON、Cancel 不生成文件、
返回主窗口与正常关闭补充完成；不把这项交互补充写成 OwnedJob case
或发动机对象保存。[完整范围、失败保留和复核处置](../reviews/task8-r3-engineering-review.md)
及[原件绑定摘要](../../codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104/task8-r3.summary.json)。

同 GPT 家族 R3 `APPROVE_SOURCE` 不是最终独立审批。全仓 format-check
仍 FAIL，完整 adapter suite 非 PASS；最终跨家族源码/证据/视觉门由用户
手动启动。**Task8 整体验收仍 OPEN**；Task16/17 验收前置尚未关闭，
科学 UNVALIDATED、solverReady=false、mapEligible=false 不变。

### 后续机器门收口（保留 R3 历史失败）

固定 LLVM 23.1.3 格式化八个违规文件后，全仓 format-check 实际 exit 0；
纯空白与 formatter 的 namespace 关闭注释之外，代码非空白字节保持相同。
共享 QA 补齐遗漏注册和当前 Task15 准入 fixture，缺失 producer proof
明确抛 QaError，不放宽 production admission。
完整 adapter 71/71、准入/清理回归 58/58、新独占目录 10 目标构建、
11/11 定向 CTest、native recording-format、重新 source-bound 的
Task8 happy/failure 全部 PASS；旧 R3 二进制和证据未覆盖。

[当前精确绑定与声明范围](../../codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104/task8-machine-gates.summary.json)
及[复核记录后续节](../reviews/task8-r3-engineering-review.md)。
本轮新差异仅协调者自检；最终跨家族门按用户决定留待手动启动。
工程机器门已收口不等于 Task8 独立整体验收、Task16/17 前置验收或科学批准。
