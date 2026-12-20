# Hackathon submission guide (Section 18)

This file drafts the material the team still has to finish **outside the code**: the idea
document, the pitch deck and the packaging. Replace every `<...>` placeholder. Present any
feature that is not implemented as planned or future work.

## One-sentence definition (use it everywhere)

> SafeCross AI is a software-first, camera-based pedestrian-crossing safety prototype that detects
> pedestrians and two-wheelers, estimates approach and stopping risk when calibrated data is
> available, and issues context-aware warnings through a dashboard and an on-screen virtual rider sign.

## Idea document: the eight required points

1. **Theme**: Protecting Two-Wheeler Riders and Pedestrians.
2. **Problem**: At some crossings, two-wheeler riders approach at speeds or distances that make it
   hard to stop safely when a pedestrian is waiting or already crossing. Static signs do not
   communicate the situation at that moment.
3. **Road users and place**: pedestrians and two-wheeler riders at a defined urban pedestrian
   crossing with mixed traffic. Pilot site: `<crossing / campus gate>`.
4. **Solution**: a fixed camera plus AI (YOLO detection, tracking, calibrated speed and
   distance), a stopping-distance risk model, and context-specific rider warnings (S1 advance
   caution, S2 crossing occupied, S3 reduce speed) with persistence. Output goes to a dashboard
   and an optional display.
5. **Novelty**: the warnings adapt to the live situation (pedestrian state × rider approach ×
   estimated stopping margin) instead of one fixed message. Every warning comes with its reason.
   The system degrades honestly when calibration is missing or the view is blocked, and it never
   gives a "safe to cross" message.
6. **Impact (expected, not measured)**: earlier and more specific rider awareness at the
   crossing. A pilot would measure approach speeds before and after. No crash-reduction claim.
7. **Evidence**: the working PoC and the measured results in `docs/test_results.md`
   (all S1-S3 scenario tests pass, speed MAE about 1.5 km/h on calibrated synthetic clips,
   0.1 s confirmation latency, about 14 FPS with YOLOv8n on a laptop CPU). State clearly which
   results are simulation and which are real footage.
8. **Feasibility**: commodity camera and laptop or edge device, open-source software, and about
   no extra hardware: the prototype is software-only, and the warning is shown on an on-screen
   virtual rider sign. A tabletop sign would cost about ₹1,000 (`docs/parts_and_costs.md`). Deployment needs road-authority
   approval, an outdoor display and a site validation.

## Pitch deck outline (10 slides or fewer, PDF/PPT under 50 MB)

1. Novelty: adaptive, explainable crossing warnings for two-wheelers
2. The problem (photo of the target crossing, with permission)
3. Solution overview and architecture diagram (`docs/architecture.md`)
4. Live demo stills: S1 / S2 / S3 dashboard screenshots
5. How the risk is computed (stopping-distance model, persistence, uncertainty handling)
6. Current stage and results (`docs/test_results.md`: what is measured, what is simulation)
7. Impact and safety boundaries (advisory only, no "safe to cross", privacy)
8. Feasibility and adoption (costs, pilot steps, approvals)
9. Scalability and roadmap (real-footage validation, physical roadside sign, edge device, multi-lane)
10. Team: `<names, roles, who built what>`

## Packaging checklist

- [ ] Idea document covers all eight points above.
- [ ] PoC ZIP contains the repository without `.venv/`, `outputs/` or `models/*.pt`. Include
      `firmware/` as clearly labelled future work (the hardware was not built).
      Command: `git archive -o SafeCross-AI.zip HEAD` (or zip the folder after removing those).
- [ ] Demo video is 2 minutes or less and shows the running product (`docs/demo_script.md`).
- [ ] Pitch deck is PDF/PPT and under 50 MB.
- [ ] Google Drive links are viewable without requesting access.
- [ ] Every link has been tested in a private/incognito window.
- [ ] README contains the demo-video and pitch-deck links and the team table.
