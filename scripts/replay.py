"""Check the published evidence offline. No device access or fabrication operations."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Only replay evidence. Do not invoke --write, --record, --snapshot, --fetch,
# board commands, programming, or any executable selected by a submission.
AUDITS = (
    ("pilot", "scripts/report.py"),
    ("pilot-hosts", "scripts/hosts.py"),
    ("transfer", "scripts/transfer_audit.py"),
    ("transfer-hosts", "scripts/transfer_hosts.py"),
    ("recoding-view", "benchmark/recoding/export.py --check"),
    ("recoding-score", "benchmark/recoding/study.py verify"),
    ("recoding-decimal", "benchmark/recoding/audit.py"),
    ("sv4-receipts", "benchmark/portability/binding.py"),
    ("sv4-ratios", "benchmark/portability/diagnostics.py"),
    ("sv4-display", "benchmark/portability/export.py --check"),
    ("sv4-score", "benchmark/portability/outcome.py"),
    ("sv4-independent", "benchmark/portability/audit.py"),
    ("sv4-electrical", "benchmark/portability/limits.py"),
    ("mirror-forecast", "benchmark/mirror/analysis_lock.py"),
    ("mirror-locked", "benchmark/mirror/score.py"),
    ("mirror-independent", "benchmark/mirror/checker.py"),
    ("mirror-calls", "benchmark/mirror/adaptive_check.py"),
    ("mirror-networks", "benchmark/mirror/net_check.py"),
    ("mirror-trace", "benchmark/mirror/witness.py"),
    ("mirror-followup", "benchmark/mirror/remedy_check.py"),
    ("mirror-intervals", "benchmark/mirror/subset.py"),
    ("mirror-stability", "benchmark/mirror/margins.py"),
    ("mirror-view", "benchmark/mirror/export_view.py"),
    ("mapped-logic", "characterization/packed.py --selected"),
    ("mapped", "characterization/compare.py"),
    ("routed", "-m manufacturing.records"),
    ("repeated", "-m manufacturing.rebuild"),
    ("probe-builds", "-m manufacturing.probe"),
    ("eight-layouts", "-m manufacturing.comparison"),
    ("frozen", "-m manufacturing.freeze verify"),
    ("footprint", "-m characterization.footprint.audit"),
    ("footprint-transfer", "-m characterization.footprint.decision"),
    ("wire-variation", "-m characterization.wires.audit"),
    ("matched", "-m characterization.paired.audit"),
    ("toggle", "-m characterization.toggle.audit"),
    ("common-choices", "-m characterization.crossmap.audit"),
    ("reference-timing", "-m characterization.controlcase.audit"),
    ("one-tile-clock", "-m asic.accumulator.exclusion"),
    ("one-tile-decision", "-m asic.accumulator.panel --deep"),
    ("one-tile-kit", "-m manufacturing.accumulator"),
    ("one-tile-commands", "-m bench.accumulator_demo"),
    ("control-grids", "-m bench.scout.design"),
    ("control-proofs", "-m bench.scout.certificate"),
    ("control-bus", "-m bench.scout.gates"),
    ("one-tile-hosts", "fpga/feedback_audit.py"),
    ("one-tile-layouts", "-m asic.accumulator.placement"),
    ("sv5-decisions", "-m asic.recurrence.audit"),
    ("sv5-words", "-m asic.recurrence.mass"),
    ("sv5-clock", "-m bench.feedback.windows"),
    ("sv5-limit-paths", "-m asic.deployment.history"),
    ("sv5-snapshots", "fpga/snapshot_audit.py"),
    ("sv5-pins", "fpga/scope/decode.py"),
    ("sv5-serial-view", "fpga/scope/export.py"),
    ("sv5-serial-proof", "fpga/scope/formal.py"),
    ("sv5-serial-hosts", "fpga/scope/compare.py"),
    ("sv5-kit", "-m manufacturing.recurrence"),
    ("sv5-diagnostic", "-m manufacturing.dsp_fill"),
    ("sv5-extraction", "-m manufacturing.dsp_pex"),
    ("sv5-explorer", "-m characterization.transient.export --check"),
    ("sv5-joint", "-m characterization.carrier.composite"),
    ("sv5-delivery", "-m characterization.carrier.audit"),
    ("sv5-pads", "-m characterization.carrier.pad_audit"),
    ("sv5-capture", "-m characterization.transient.comparison"),
    ("sv5-wide", "-m characterization.transient.wide"),
    ("sv5-correspondence", "-m manufacturing.flat"),
    ("device-lvs", "-m manufacturing.devices.audit"),
    ("block-rules", "-m manufacturing.density.audit"),
    ("original-metal", "-m manufacturing.density.strips"),
    ("scratch-fill", "-m manufacturing.density.diagnostic_audit"),
    ("extractor-response", "-m manufacturing.extraction.audit"),
    ("charging-display", "-m characterization.charge.export"),
    ("charge-archive", "-m characterization.charge.audit"),
    ("charge-score", "-m characterization.charge.run"),
    ("absolute-grid", "-m bench.reach"),
    ("relative-grid", "-m bench.relative"),
    ("toggle-display", "-m characterization.toggle.export --check"),
    ("paths", "-m characterization.exercise.receipts"),
    ("path-display", "characterization/exercise/atlas.py --check"),
    ("sky130-grid", "-m external.skygrid.assess"),
    ("sky130-independent", "-m external.skygrid.check"),
    ("temperature-second-reader", "-m external.thermal.independent"),
    ("temperature-explorer", "-m external.thermal.export"),
    ("published-temperature", "-m external.thermal.receipt"),
    ("anchor-predictions", "-m external.anchors.experiment evaluate"),
    ("anchor-history", "-m external.anchors.timeline"),
    ("anchor-second-calculation", "-m external.anchors.independent"),
    ("anchor-omissions", "-m external.anchors.sensitivity"),
    ("anchor-recalibration", "-m external.anchors.gain"),
    ("anchor-replay", "-m external.anchors.verify_gain"),
    ("anchor-display", "-m external.anchors.export"),
    ("anchor-stages", "-m external.anchors.frontier"),
    ("anchor-polynomials", "-m external.anchors.verify_frontier"),
    ("anchor-local", "-m external.anchors.local_errors"),
    ("anchor-independent-costs", "-m external.anchors.verify_local"),
    ("anchor-weighting", "-m external.anchors.weighting"),
    ("calibration-paper", "paper/anchors/build.py --check"),
    ("external-oscillators", "external/darus/report.py"),
    ("oscillator-display", "external/darus/export.py --check"),
    ("oscillator-decimal", "external/darus/independent.py"),
    ("external", "external/calibration.py"),
    ("practice-chip", "-m manufacturing.contest"),
    ("practice-generator", "-m manufacturing.calibration --sources"),
    ("transfer-rehearsal", "-m bench.lineage.audit"),
    ("paired-controls", "-m bench.lineage.physical"),
    ("monitor-control", "-m manufacturing.monitor"),
    ("monitor-observations", "-m bench.lineage.observe"),
    ("common-clock", "-m bench.lineage.period.check"),
    ("executed-control", "-m bench.lineage.pulses.check"),
    ("stored-bit", "-m bench.lineage.stored.check"),
    ("lineage-transfer", "-m bench.lineage.outline.check"),
    ("four-tile-rebuild", "-m bench.lineage.outline.rebuild"),
    ("terminal-response", "-m bench.lineage.outline.ports.check"),
    ("four-tile-extraction", "-m bench.lineage.outline.audit"),
    ("openrcx-controls", "-m bench.lineage.outline.response.followup"),
    ("resistance-models", "-m bench.lineage.outline.response.study"),
    ("held-history", "-m bench.lineage.outline.response.history.audit"),
    ("critical-reports", "-m bench.lineage.outline.response.history.witnesses"),
    ("sampling-requirements", "-m bench.lineage.sampling.screen"),
    ("sampling-bands", "-m bench.lineage.sampling.check"),
    ("variable-sample-rate", "-m bench.lineage.sampling.band"),
    ("threshold-samples", "-m bench.lineage.sampling.traces"),
    ("timestamp-shifts", "-m bench.lineage.sampling.translation"),
    ("sampling-table", "-m bench.lineage.sampling.export"),
    ("stored-forecast", "-m bench.lineage.capture.feedback"),
    ("stored-outcomes", "-m bench.lineage.capture.assess"),
    ("spacing-outcomes", "-m bench.lineage.spacing.assess"),
    ("initial-clock-traces", "-m bench.lineage.aperture.records"),
    ("repaired-clock-traces", "-m bench.lineage.aperture.records --prime"),
    ("compiler-sensitivity", "-m benchmark.sensitivity.study --vertices"),
    ("missing-assignment", "-m benchmark.sensitivity.timeout --vertices"),
    ("recovered-assignment", "-m benchmark.sensitivity.recovery --vertices"),
    ("tile-templates", "-m bench.lineage.outline.templates"),
    ("matched-footprints", "-m bench.lineage.outline.stage --check"),
    ("register-traces", "-m bench.lineage.aperture.window"),
    ("four-tile-view", "-m bench.lineage.spacing.export"),
    ("fixed-pulse-margins", "-m bench.lineage.headroom.export"),
    ("numerical-grid", "-m bench.lineage.headroom.refine.assess"),
    ("threshold-interval", "-m bench.lineage.headroom.refine.allowance"),
    ("assignment-choice", "-m benchmark.assignment.study"),
    ("assignment-checker", "-m benchmark.assignment.check"),
    ("assignment-display", "-m benchmark.assignment.export"),
    ("technical-package", "paper/technical/edition.py --check"),
    ("technical-panels", "paper/technical/evidence_plots.py"),
    ("technical-temperature", "paper/technical/extra.py"),
    ("common-clock-view", "-m bench.lineage.aperture.export --check"),
    ("monitor-view", "-m bench.lineage.export --check"),
    ("calibration-devices", "-m manufacturing.calibration_devices --check"),
    ("calibration-diagnostic", "-m manufacturing.calibration_fill"),
    ("competition", "benchmark/entry.py benchmark/example/entry.json"),
    ("board-image", "fpga/build.py --verify"),
    ("probe-image", "fpga/probe.py --verify"),
    ("probe-hosts", "fpga/probe_audit.py"),
    ("virtex-7", "fpga/vc709/port.py"),
    ("uart", "fpga/workload.py"),
    ("extended", "fpga/workload.py --extended"),
    ("diagnostic", "fpga/workload.py --diagnostic"),
    ("explorer", "scripts/export.py --check"),
    # Keep the experiment-specific provenance checks alongside the numerical recount.
    ("isolated-programs", "benchmark/unmapped/assess.py"),
    ("isolated-conditions", "benchmark/unmapped/conditions.py"),
    ("digit-decisions", "benchmark/unmapped/responses.py"),
    ("paired-maps", "benchmark/budget/study.py"),
    ("paired-recovery", "benchmark/budget/completed.py"),
    ("gain-forecast", "benchmark/gain/evaluate.py"),
    ("split-decision", "benchmark/split/independent.py --preflight"),
    ("split-cost", "benchmark/split/independent.py"),
    ("split-accounting", "benchmark/split/decomposition.py"),
    ("presentation-recovery", "benchmark/representation/recovery.py"),
    ("presentation-comparison", "benchmark/representation/repeats.py"),
    ("presentation-check", "benchmark/representation/independent.py"),
    ("presentation-margins", "benchmark/representation/decompose.py"),
    ("presentation-display", "benchmark/representation/export_web.py"),
    ("layout-schedule", "benchmark/cutoff/decision_score.py"),
    ("layout-certificate", "benchmark/cutoff/certificate.py"),
    ("layout-display", "benchmark/cutoff/export_queries.py"),
    ("layout-paper", "paper/queries/build.py --check"),
    ("variable-product", "-m benchmark.product.replica"),
    ("variable-routes", "-m benchmark.product.evidence"),
    ("variable-hosts", "-m benchmark.product.hosts"),
    ("feedback-recount", "-m asic.deployment.recount"),
    ("feedback-conditional", "-m asic.deployment.conditional"),
    ("census-grids", "-m asic.census.pressure"),
    ("census-ties", "-m asic.census.ties"),
    ("census-admission", "-m asic.census.judge"),
    ("product-forecast", "-m asic.product.forecast"),
    ("product-routed", "-m asic.product.routed"),
    ("product-labels", "-m asic.product.projection mask"),
    ("product-positions", "-m asic.product.positions --routed"),
    ("product-trials", "-m asic.product.trials mask"),
    ("product-cost", "-m asic.product.cost mask"),
    ("product-replicas", "-m asic.product.replicas mask"),
    ("product-conditional", "-m asic.product.conditioned mask"),
    ("product-assessment", "-m asic.product.activation_audit"),
    ("workload-cover", "-m asic.compaction.verify"),
    ("workload-minimum", "-m asic.compaction.reachability"),
    ("workload-witness", "-m asic.compaction.optimize"),
    ("workload-sat", "-m asic.compaction.cardinality --full"),
    ("workload-replay", "-m asic.compaction.exercise"),
    ("workload-packets", "-m bench.panels.compressed"),
    ("mixed-recount", "-m asic.mixed.recount"),
    ("mixed-limits", "-m asic.mixed.windows"),
    ("mixed-formal", "-m asic.mixed.checks"),
    ("mixed-placement", "-m asic.mixed.floorplan"),
    ("mixed-geometry", "-m manufacturing.panels.check --matched"),
    ("mixed-capacitance", "manufacturing/loading/rational.py"),
    ("order-recount", "asic/orders/recount.py"),
    ("order-samples", "-m asic.orders.population"),
    ("order-score", "-m asic.orders.score"),
    ("sv5-incomplete", "-m characterization.carrier.stalled"),
    ("sv5-solver", "-m characterization.carrier.matrix_audit"),
    ("sv5-whole", "-m characterization.words.prior"),
    ("sv5-two-tile-grid", "-m characterization.words.verify"),
    ("sv5-pulse-width", "-m characterization.width.audit"),
    ("sv5-raw-states", "-m characterization.words.registers"),
    ("fourway-board", "fpga/four_audit.py"),
    ("fourway-hosts", "fpga/four_platforms.py"),
    ("fourway-link", "fpga/four_link.py four"),
    ("exchange-link", "fpga/four_link.py exchange4"),
    ("stopped-clock", "-m fpga.stopped.audit"),
    ("pin-assignments", "-m fpga.stopped.challenge.evidence"),
    ("register-histories", "-m fpga.stopped.sites.check"),
    ("register-transcripts", "-m fpga.stopped.sites.archive"),
    ("registered-arithmetic", "-m fpga.stopped.sites.audit"),
    ("register-proofs", "-m fpga.stopped.sites.solver"),
    ("register-boundaries", "-m fpga.stopped.sites.comparison"),
    ("shared-logic", "-m fpga.stopped.sites.storage"),
    ("shared-wire", "-m fpga.stopped.sites.responses"),
    ("shared-viewer", "-m fpga.stopped.sites.export"),
    ("shared-independent", "fpga/stopped/sites/crosscheck.py"),
    ("paired-logic", "-m fpga.stopped.sites.pairs.public"),
    ("paired-minima", "-I fpga/stopped/sites/pairs/minimum.py"),
    ("paired-correction", "-m fpga.stopped.sites.pairs.decode"),
    ("paired-viewer", "-m fpga.stopped.sites.pairs.explorer"),
    ("paired-pin-log", "-m fpga.stopped.sites.pairs.wire_record"),
    ("adaptive-replay", "-m fpga.stopped.sites.pairs.adaptive.replay"),
    ("adaptive-separation", "-I fpga/stopped/sites/pairs/adaptive/lower.py"),
    ("adaptive-stopping", "-m fpga.stopped.sites.pairs.adaptive.context"),
    ("adaptive-serial", "-m fpga.stopped.sites.pairs.adaptive.live.drivers"),
    ("remapped-graph", "-m fpga.stopped.sites.pairs.adaptive.remap.ports.match"),
    ("remapped-check", "-I fpga/stopped/sites/pairs/adaptive/remap/ports/check.py"),
    ("remapped-records", "-m fpga.stopped.sites.pairs.adaptive.remap.ports.raw"),
    ("remapped-results", "-m fpga.stopped.sites.pairs.adaptive.remap.ports.outcomes"),
    ("remapped-list", "-m fpga.stopped.sites.pairs.adaptive.remap.sequence"),
    ("remapped-distances", "-I fpga/stopped/sites/pairs/adaptive/remap/fixed.py"),
    ("remapped-predicates", "-m fpga.stopped.sites.pairs.adaptive.remap.parity"),
    ("remapped-serial", "-m fpga.stopped.sites.pairs.adaptive.remap.pin_record"),
    ("remapped-first", "-m fpga.stopped.sites.pairs.adaptive.remap.ports.serial four"),
    ("remapped-second", "-m fpga.stopped.sites.pairs.adaptive.remap.ports.serial exchange4"),
    ("multi-edge-pins", "-m fpga.stopped.sites.pairs.adaptive.remap.edges.repeat"),
    ("multi-edge-order", "-m fpga.stopped.sites.pairs.adaptive.remap.edges.orders"),
    ("multi-edge-lower", "-I fpga/stopped/sites/pairs/adaptive/remap/edges/verify.py"),
    ("multi-edge-stops", "-m fpga.stopped.sites.pairs.adaptive.remap.edges.precheck.audit"),
    ("control-aware-minimum", "-m fpga.stopped.sites.pairs.adaptive.remap.edges.boundary.certificate"),
    ("receiver-isolation", "-m fpga.stopped.sites.pairs.adaptive.remap.edges.boundary.evidence"),
    ("fifth-view", "-m fpga.stopped.sites.pairs.adaptive.fifth.export"),
    ("fourway-original", "-m asic.fourway.score"),
    ("fourway-decomposition", "-m asic.fourway.accounting"),
    ("fourway-support", "-m asic.fourway.support"),
    ("fourway-corners", "-m asic.fourway.findings"),
    ("fourway-decisions", "asic/fourway/independent.py"),
    ("joint-assignments", "-m bench.fourpair.estimates"),
    ("joint-source", "-m bench.fourpair.raw"),
    ("combined-probes", "-m bench.fourpair.suites"),
    ("probe-implications", "-m bench.fourpair.certificate"),
    ("control-clearance", "-m bench.fourpair.clearance"),
    ("monitor-switches", "-m asic.controlpreload.search"),
    ("monitor-order", "-m asic.controlpreload.verify"),
    ("monitor-addresses", "-m asic.controlpreload.carrier"),
    ("model-draw-controls", "-m characterization.variation.audit"),
    ("path-draw-forecast", "-m characterization.variation.slices --data-only"),
    ("path-draw-voltages", "-m characterization.variation.verify"),
    ("path-draw-outcomes", "-m characterization.variation.comparison"),
    ("path-draw-enumeration", "characterization/variation/corners.py"),
    ("monitor-original", "-m asic.controlpreload.bus four"),
    ("monitor-exchanged", "-m asic.controlpreload.bus exchange4"),
    ("probe-pins-original", "-m asic.controlpreload.fpga four"),
    ("probe-pins-exchanged", "-m asic.controlpreload.fpga exchange4"),
    ("preload-forecast", "-m characterization.monitor.decks --forecast-only"),
    ("preload-voltages", "-m characterization.monitor.verify"),
    ("preload-outcomes", "-m characterization.monitor.analysis"),
    ("preload-recount", "characterization/monitor/recount.py"),
    ("probe-reader", "scripts/probebook.py"),
    ("fourway-probes", "-m bench.fourway.catalog"),
    ("fourway-density", "-m manufacturing.panels.check --single"),
    ("27a-metal-coverage", "-m manufacturing.panels.carrier.check"),
    ("27a-square-bounds", "-m manufacturing.panels.carrier.cap"),
    ("wrapper-census", "-m manufacturing.panels.wrapper.recount"),
    ("wrapper-windows", "-m manufacturing.panels.wrapper.sweep"),
    ("wrapper-check", "manufacturing/panels/wrapper/reader.py"),
    ("wrapper-local", "-m manufacturing.panels.wrapper.local"),
    ("carry-roster", "-m benchmark.trace.issue"),
    ("carry-predictions", "-m benchmark.trace.seal"),
    ("carry-results", "-m benchmark.trace.assess"),
    ("offset-registration", "-m asic.offset.stage"),
    ("offset-verification", "-m asic.offset.verify_logic"),
    ("offset-timing", "-m asic.offset.assess"),
    ("offset-pairs", "asic/offset/independent.py"),
    ("offset-support", "-m asic.offset.support"),
    ("offset-image", "-m fpga.offset.check"),
    ("two-lane-images", "-m fpga.carrytile.check"),
    ("two-lane-stopped", "-m bench.carrytile.proof"),
    ("two-lane-injections", "-m bench.carrytile.injections"),
    ("preload-distance", "-I bench/carrytile/preload/verify.py"),
    ("preload-ports", "-m bench.carrytile.preload.archive"),
    ("retention-census", "-m bench.carrytile.targets.search"),
    ("retention-readout", "-m bench.carrytile.targets.archive"),
    ("branch-comparisons", "-m characterization.transient.preload_exchange.panel"),
    ("boundary-loads", "-m characterization.transient.preload_exchange.resolution.score"),
    ("sparse-search", "-m benchmark.sparse.issue"),
    ("sparse-population", "-m benchmark.sparse.population"),
    ("polarity-score", "-m benchmark.sparse.polarity.score"),
    ("polarity-recount", "-m benchmark.sparse.polarity.verify_results"),
    ("selective-score", "-m benchmark.sparse.polarity.remaining.score"),
    ("selective-recount", "-m benchmark.sparse.polarity.remaining.check"),
    ("selective-queries", "-m benchmark.sparse.polarity.remaining.queries"),
    ("consensus-score", "-m benchmark.sparse.polarity.consensus.score"),
    ("consensus-check", "-m benchmark.sparse.polarity.consensus.check"),
    ("polarity-viewer", "-m benchmark.sparse.polarity.consensus.viewer"),
    ("reversal-bounds", "-m benchmark.sparse.polarity.consensus.ordering.study"),
    ("reversal-witnesses", "-m benchmark.sparse.polarity.consensus.ordering.verify"),
    ("timing-boxes", "-m benchmark.sparse.polarity.bounds.sensitivity"),
    ("timing-boxes-independent", "-m benchmark.sparse.polarity.bounds.reference"),
    ("permanent-bias", "-m benchmark.sparse.polarity.bounds.family"),
    ("permanent-bias-check", "-m benchmark.sparse.polarity.bounds.check_family"),
    ("masked-input", "-m characterization.transient.preload_exchange.side_input.score"),
    ("isolated-receiver", "-m characterization.transient.preload_exchange.side_input.receiver.verify"),
    ("receiver-samples", "-m characterization.transient.preload_exchange.side_input.receiver.window"),
    ("receiver-checks", "-m unittest -v characterization.transient.preload_exchange.side_input.receiver.test_record characterization.transient.preload_exchange.side_input.receiver.test_effects"),
    ("masked-input-checks", "-m unittest -v characterization.transient.preload_exchange.side_input.test_scoring characterization.transient.preload_exchange.side_input.test_forecast characterization.transient.preload_exchange.side_input.test_taps characterization.transient.preload_exchange.resolution.test_restart"),
    ("two-lane-viewer", "-m asic.carrytile.viewer.data"),
    ("two-lane-carrier", "-m manufacturing.panels.tile_edge.audit"),
    ("power-enclosures", "-m manufacturing.panels.powerpads.verify"),
    ("two-lane-fill", "-m manufacturing.loading.tile_compare"),
    ("two-lane-signs", "-I asic/carrytile/read_loads.py"),
    ("carry-recount", "benchmark/trace/crosscheck.py"),
    ("carry-proof", "benchmark/trace/bitproof.py"),
    ("carry-faults", "benchmark/trace/faults.py"),
    ("carry-package", "scripts/carry_package.py --check"),
    ("two-lane-package", "-m scripts.one_tile.pack --check --exercise"),
    ("carry-antenna", "-m benchmark.trace.repair_read"),
    ("carry-margin", "-m benchmark.trace.margin"),
    ("carry-followup", "-m benchmark.trace.followup"),
    ("perimeter-fill", "-m manufacturing.panels.perimeter.check"),
    ("perimeter-loads", "-m manufacturing.panels.perimeter.choice"),
    ("perimeter-cap", "manufacturing/panels/perimeter/certificate.py"),
    ("corner-placement", "-m manufacturing.panels.corners.audit"),
    ("corner-controls", "-m manufacturing.panels.corners.verify_physical"),
    ("fourway-loads", "manufacturing/loading/contrast.py"),
    ("signed-decisions", "manufacturing/toggles/audit.py"),
    ("signed-witnesses", "-m manufacturing.toggles.direct"),
    ("terminal-streams", "-m unittest -v manufacturing.toggles.test_rebuild_rows"),
    ("signed-radii", "-m manufacturing.toggles.paired.limits"),
    ("signed-shifts", "-m manufacturing.toggles.shift.recount"),
    ("signed-mixed", "-m manufacturing.toggles.shift.witness mixed"),
    ("signed-swapped", "-m manufacturing.toggles.shift.witness swapped"),
    ("signed-atlas", "-m manufacturing.toggles.export"),
    ("signed-stress", "-m manufacturing.toggles.shared.decision"),
    ("signed-boxes", "manufacturing/toggles/shared/check.py"),
    ("shared-mixed", "-m manufacturing.toggles.shared.resolve mixed"),
    ("shared-swapped", "-m manufacturing.toggles.shared.resolve swapped"),
    ("shared-overlap", "manufacturing/toggles/shared/verify.py"),
    ("mixture-budgets", "manufacturing/toggles/mixture/reader.py"),
    ("mixture-table", "-m manufacturing.toggles.mixture.table"),
    ("mixture-matrix", "-m manufacturing.toggles.mixture.matrix"),
    ("mixture-mixed", "-m manufacturing.toggles.mixture.inspect_faces mixed"),
    ("mixture-swapped", "-m manufacturing.toggles.mixture.inspect_faces swapped"),
    ("cut-issue", "-m benchmark.cutmap.issue"),
    ("cut-rounding", "-m benchmark.cutmap.contract"),
    ("cut-transfer", "-m benchmark.cutmap.verdict"),
    ("cut-independent", "benchmark/cutmap/independent.py"),
    ("cut-paper", "paper/paired_build.py cutmap --check"),
    ("fill-paper", "paper/paired_build.py toggles --check"),
    ("workload-paper", "paper/paired_build.py mixture --check"),
    ("stopped-paper", "paper/paired_build.py preload --check"),
    ("diagnosis-paper", "paper/paired_build.py sites --check"),
    ("stopping-costs-paper", "paper/paired_build.py screen --check"),
    ("timing-transfer-paper", "paper/paired_build.py selection --check"),
    ("paired-visibility-paper", "paper/paired_build.py visibility --check"),
    ("broadcast-optimum", "bench/preload/verify.py"),
    ("broadcast-baselines", "-m bench.preload.baselines"),
    ("broadcast-stream", "-m bench.preload.program"),
    ("broadcast-simulations", "-m bench.preload.evidence"),
    ("repeated-optimum", "-m bench.preload.spread.streams"),
    ("repeated-gates", "-m bench.preload.spread.evidence"),
    ("broadcast-readers", "-m bench.preload.readback"),
    ("stopped-simulations", "-m bench.preload.observations"),
    ("broadcast-view", "-m bench.preload.export"),
    ("fourway-checks", "-m manufacturing.fourway"),
    ("fourway-voltages", "-m characterization.aliases.verify"),
    ("fourway-integrals", "-m characterization.aliases.analysis"),
    ("shuttle27-vias", "-m characterization.shuttle27.routes"),
    ("shuttle27-digital", "-m characterization.shuttle27.responses"),
    ("carrier-pdk", "-m characterization.shuttle27.technology"),
    ("carrier-process", "-m characterization.shuttle27.check_process"),
    ("carrier-repeat", "-m characterization.shuttle27.check_contrast"),
    ("carrier-geometry", "-m characterization.shuttle27.space.model"),
    ("carrier-addresses", "-m characterization.shuttle27.space.slots"),
    ("expanded-grid", "-m characterization.shuttle27.expanded.layout"),
    ("expanded-selector", "-m characterization.shuttle27.expanded.checker"),
    ("relocated-sites", "-I characterization/shuttle27/expanded/relocation/verify.py"),
    ("fixed-branch-examples", "-m characterization.shuttle27.expanded.branches.place"),
    ("fixed-branch-menu", "-m characterization.shuttle27.expanded.branches.menu"),
    ("fixed-branch-independent", "-m characterization.shuttle27.expanded.branches.menu_check"),
    ("fixed-branch-records", "-m characterization.shuttle27.expanded.branches.records"),
    ("branch-menu-search", "-m characterization.shuttle27.expanded.branches.routes.policies"),
    ("branch-menu-proof", "-m characterization.shuttle27.expanded.branches.routes.independent"),
    ("branch-menu-records", "-m characterization.shuttle27.expanded.branches.routes.archive"),
    ("branch-menu-view", "-m characterization.shuttle27.expanded.branches.routes.explorer"),
    ("relocated-streams", "-m characterization.shuttle27.expanded.relocation.records"),
    ("shuttle-viewer", "-m characterization.shuttle27.expanded.export"),
    ("address-search", "-m characterization.shuttle27.expanded.ordering.search"),
    ("address-replay", "-m characterization.shuttle27.expanded.ordering.archive"),
    ("address-rebuild", "-m characterization.shuttle27.expanded.ordering.rebuilds"),
    ("expanded-reader", "characterization/shuttle27/expanded/independent.py"),
    ("private-writes", "-m characterization.shuttle27.expanded.writes.archive"),
    ("minimum-reads", "characterization/shuttle27/expanded/writes/certify.py characterization/shuttle27/expanded/writes/records/routed/captures.bin"),
    ("selector-masks", "-m bench.fourway.identity.signatures"),
    ("selector-protocol", "-m bench.fourway.identity.reader"),
    ("selector-readouts", "-m bench.fourway.identity.evidence"),
    ("selector-decisions", "-m bench.fourway.identity.decision"),
    ("selector-proof", "-m bench.fourway.identity.verify_choices"),
    ("selector-view", "-m bench.fourway.identity.export"),
    ("clock-attribution", "-m characterization.transport.history"),
    ("clock-transfer", "-m characterization.transport.verify"),
    ("transfer-bytes", "characterization/transport/independent.py"),
    ("clock-sampling", "-m characterization.sampling.audit"),
    ("pitch-formulas", "-m characterization.sampling.logic"),
    ("shape-crossings", "-m characterization.edgecal.collect"),
    ("shape-visual", "-m characterization.edgecal.book"),
    ("shape-enclosures", "-m characterization.edgecal.study"),
    ("shape-integrity", "characterization/edgecal/certificate.py"),
    ("shape-margins", "-m characterization.edgecal.sensitivity"),
    ("shape-example", "-m characterization.edgecal.reader characterization/edgecal/records/example.json"),
    ("interval-separation", "characterization/sampling/separation.py"),
    ("clock-viewer", "-m characterization.sampling.book"),
    ("burst-viewer", "-m fpga.stopped.book"),
    ("product-serial", "fpga/product_read.py"),
    ("matched-serial", "fpga/matched_audit.py"),
    ("catalog-pins", "fpga/catalog/audit.py"),
    ("mixed-serial", "fpga/paired_inputs.py"),
    ("mixed-pins", "fpga/catalog/dual_audit.py"),
    ("selection-explorer", "scripts/trialbook.py"),
    ("manuscript-tables", "paper/tables.py --checkout"),
)
# These tests read the actual cell libraries and original public netlist.
DECK_TESTS = (
    ("library-projections", "-m unittest asic.product.test_projection.Actual -v"),
    ("solver-decks", "-m unittest characterization.carrier.test_matrix.Selection.test_real_decks characterization.carrier.test_startup.Startup.test_wrapped_identity -v"),
)
SUITES = (
    ("boundary-load-checks", "-m unittest -v characterization.transient.preload_exchange.resolution.test_score"),
    ("sparse-tests", "-m unittest -v benchmark.sparse.test_program benchmark.sparse.test_issue"),
    ("polarity-tests", "-m unittest -v benchmark.sparse.polarity.test_results"),
    ("selective-tests", "-m unittest -v benchmark.sparse.polarity.remaining.test_score"),
    ("consensus-tests", "-m unittest discover -s benchmark/sparse/polarity/consensus -t . -v"),
    ("timing-boxes-tests", "-m unittest -v benchmark.sparse.polarity.bounds.test_cli benchmark.sparse.polarity.bounds.test_model"),
    ("permanent-bias-tests", "-m unittest -v benchmark.sparse.polarity.bounds.test_family"),
    ("paired-product", "-m unittest asic.product.test_pairs asic.product.test_projection.Booleans asic.product.test_preflight asic.product.test_derates asic.product.test_cost asic.product.test_trials asic.product.test_forecast asic.product.test_sampler -v"),
    ("mixed-logic", "-m unittest asic.mixed.test_design asic.mixed.test_local asic.mixed.test_recount asic.orders.test_orders -v"),
    ("mixed-protocol", "-m unittest firmware.test_mixed -v"),
    ("sv5-matrix", "-m unittest characterization.carrier.test_matrix.Selection.test_clock characterization.carrier.test_matrix_audit characterization.carrier.test_startup.Startup.test_record characterization.carrier.test_startup.Startup.test_unknown_warning characterization.words.test_words -v"),
    ("census-controls", "-m unittest asic.census.test_forecast asic.census.test_judge asic.census.test_ties -v"),
    ("compaction-controls", "-m unittest asic.compaction.test_optimize -v"),
    ("deployment-controls", "-m unittest asic.deployment.test_recount asic.deployment.test_shared -v"),
    ("catalog-controls", "fpga/catalog/test_packets.py -v"),
    ("matched-frames", "fpga/test_matched.py -v"),
    ("product-frames", "fpga/test_product.py -v"),
    ("dual-frames", "fpga/test_paired_serial.py -v"),
    ("sv5-word-grid-tests", "-m unittest characterization.words.test_registers characterization.width.test_width -v"),
    ("fourway-conditional", "-m unittest asic.fourway.test_fourway asic.fourway.test_score asic.fourway.test_findings -v"),
    ("fourway-sampling", "-m unittest characterization.aliases.test_readout characterization.aliases.test_analysis -v"),
    ("fourway-experiment", "-m unittest bench.fourway.test_rig firmware.test_fourway -v"),
    ("joint-orders", "-m unittest bench.fourpair.test_bounds -v"),
    ("four-pair-reader", "-m unittest bench.fourpair.test_cohort -v"),
    ("preload-controls", "-m unittest -v asic.controlpreload.test_monitor"),
    ("draw-replay", "-m unittest -v characterization.variation.test_controls"),
    ("path-draw-checks", "-m unittest -v characterization.variation.test_slices"),
    ("path-draw-decisions", "-m unittest -v characterization.variation.test_comparison"),
    ("private-probe-cohort", "-m unittest -v bench.witness.test_witness"),
    ("preload-readout", "-m unittest -v characterization.monitor.test_readout"),
    ("monitor-decisions", "-m unittest -v characterization.monitor.test_independent characterization.monitor.test_decisions characterization.monitor.test_recount"),
    ("27a-geometry", "-m unittest -v manufacturing.panels.carrier.test_cap manufacturing.panels.carrier.test_coupon manufacturing.panels.carrier.test_checks"),
    ("wrapper-controls", "-m unittest -v manufacturing.panels.wrapper.test_window"),
    ("carry-controls", "-m unittest -v benchmark.trace.test_model benchmark.trace.test_batch benchmark.trace.test_selector benchmark.trace.test_recount benchmark.trace.test_outcome benchmark.trace.test_chronology benchmark.trace.test_engineering"),
    ("probe-control-tests", "-m unittest bench.fourpair.test_suites bench.fourpair.test_clearance -v"),
    ("fourway-frames", "fpga/test_four_serial.py -v"),
    ("fourway-platforms", "fpga/test_four_platforms.py -v"),
    ("fourway-wire", "fpga/test_four_link.py -v"),
    ("stopped-controls", "-m unittest -v fpga.stopped.test_protocol fpga.stopped.test_driver"),
    ("pin-controls", "-m unittest -v fpga.stopped.challenge.test_reader fpga.stopped.challenge.test_linux"),
    ("register-controls", "-m unittest -v fpga.stopped.sites.test_sites fpga.stopped.sites.test_control fpga.stopped.sites.test_archive fpga.stopped.sites.test_review fpga.stopped.sites.test_shared fpga.stopped.sites.test_responses"),
    ("address-controls", "-m unittest -v characterization.shuttle27.expanded.ordering.test_ordering"),
    ("relocated-controls", "-m unittest -v characterization.shuttle27.expanded.relocation.test_capacity characterization.shuttle27.expanded.relocation.test_records"),
    ("private-write-controls", "-m unittest -v characterization.shuttle27.expanded.writes.test_writes"),
    ("capacity-controls", "-m unittest -v characterization.shuttle27.space.test_space characterization.shuttle27.expanded.test_expanded"),
    ("selector-controls", "-m unittest -v bench.fourway.identity.test_identity"),
    ("selector-cost-tests", "-m unittest -v bench.fourway.identity.test_choices"),
    ("selector-record-tests", "-m unittest -v bench.fourway.identity.test_evidence"),
    ("shuttle27-controls", "-m unittest characterization.shuttle27.test_carrier characterization.shuttle27.test_process characterization.shuttle27.test_contrast -v"),
    ("clock-boundaries", "-m unittest characterization.transport.test_transport characterization.transport.test_attribution -v"),
    ("sampling-endpoints", "-m unittest characterization.sampling.test_phase characterization.sampling.test_pitch characterization.sampling.test_separation -v"),
    ("shape-reader", "-m unittest -v characterization.edgecal.test_uncertainty"),
    ("signed-controls", "-m unittest manufacturing.toggles.test_gates manufacturing.toggles.test_forms manufacturing.toggles.test_evaluate -v"),
    ("signed-bounds", "-m unittest manufacturing.toggles.paired.test_bounds manufacturing.toggles.paired.test_limits manufacturing.toggles.shift.test_recount -v"),
    ("cut-tests", "-m unittest benchmark.cutmap.test_cutmap benchmark.cutmap.test_verdict benchmark.cutmap.test_independent -v"),
    ("corner-manufacturing", "-m unittest manufacturing.panels.corners.test_geometry manufacturing.panels.corners.test_physical -v"),
    ("fourway-manufacturing", "-m unittest manufacturing.panels.test_edges manufacturing.panels.perimeter.test_perimeter manufacturing.panels.perimeter.test_choice manufacturing.test_fourway -v"),
    ("submissions", "-m unittest discover -s benchmark -v"),
    ("technical-archive", "paper/technical/test_edition.py -v"),
    ("sv4-ratio-controls", "benchmark/portability/test_diagnostics.py -v"),
    ("sv4-controls", "benchmark/portability/selftest.py -v"),
    ("mirror-test-adaptive", "benchmark/mirror/test_adaptive.py -v"),
    ("mirror-test-archive", "benchmark/mirror/test_archive.py -v"),
    ("mirror-test-budget", "benchmark/mirror/test_budget.py -v"),
    ("mirror-test-checker", "benchmark/mirror/test_checker.py -v"),
    ("mirror-test-interconnect", "benchmark/mirror/test_interconnect.py -v"),
    ("mirror-test-launch", "benchmark/mirror/test_launch.py -v"),
    ("mirror-test-stability", "benchmark/mirror/test_margins.py -v"),
    ("mirror-test-partial", "benchmark/mirror/test_partial.py -v"),
    ("mirror-test-predict", "benchmark/mirror/test_predict.py -v"),
    ("mirror-test-programs", "benchmark/mirror/test_programs.py -v"),
    ("mirror-test-resume", "benchmark/mirror/test_resume.py -v"),
    ("mirror-test-score", "benchmark/mirror/test_score.py -v"),
    ("mirror-test-witness", "benchmark/mirror/test_witness.py -v"),
    ("recoding-functions", "benchmark/recoding/test_recoding.py -v"),
    ("recoding-controls", "benchmark/recoding/test_audit.py -v"),
    ("acquisition", "-m unittest discover -s bench -t . -v"),
    ("manufacturing", "-m unittest discover -s manufacturing -t . -v"),
    ("oscillator-controls", "external/darus/test_experiment.py -v"),
    ("other-chips", "-m unittest discover -s external -v"),
    ("feedback-serial", "fpga/test_feedback.py -v"),
    ("snapshot-serial", "fpga/test_snapshot.py -v"),
    ("snapshot-decoder", "fpga/scope/test_decode.py -v"),
    ("sv5-wires", "-m unittest characterization.carrier.test_surface characterization.carrier.test_pulses characterization.carrier.test_delivery characterization.carrier.test_composite -v"),
    ("sv5-cases", "-m unittest asic.recurrence.test_frame asic.recurrence.test_replay -v"),
    ("sv5-predicates", "-m unittest asic.deployment.test_panel asic.deployment.test_contrast asic.deployment.test_delivery asic.deployment.test_witness -v"),
    ("perturbation-tests", "-m unittest benchmark.sensitivity.test_sensitivity benchmark.sensitivity.test_timeout benchmark.sensitivity.test_recovery -v"),
    ("compiler-tests", "-m unittest discover -s benchmark/unmapped -v"),
    ("sv5-transient", "-m unittest characterization.transient.test_capture characterization.transient.test_preparation characterization.transient.test_sampling -v"),
    ("mixture-controls", "-m unittest -v manufacturing.toggles.mixture.test_mixture"),
    ("mixture-face-controls", "-m unittest -v manufacturing.toggles.mixture.test_faces"),
    ("runner-errors", "-m unittest -v scripts.test_replay_exit"),
    ("broadcast-controls", "-m unittest -v bench.preload.test_preload"),
    ("repeated-controls", "-m unittest -v bench.preload.spread.test_spread"),
    ("paired-logic-controls", "-m unittest -v fpga.stopped.sites.pairs.test_minimum fpga.stopped.sites.pairs.test_transfer fpga.stopped.sites.pairs.test_wire fpga.stopped.sites.pairs.test_record fpga.stopped.sites.pairs.test_resume"),
    ("probe-policy-controls", "-m unittest -v fpga.stopped.sites.pairs.adaptive.test_bound fpga.stopped.sites.pairs.adaptive.test_controller fpga.stopped.sites.pairs.adaptive.live.test_live fpga.stopped.sites.pairs.adaptive.live.test_returns"),
    ("translated-pin-controls", "-m unittest -v fpga.stopped.sites.pairs.adaptive.remap.test_hosts fpga.stopped.sites.pairs.adaptive.remap.test_remap fpga.stopped.sites.pairs.adaptive.remap.test_sequence fpga.stopped.sites.pairs.adaptive.remap.ports.test_ports fpga.stopped.sites.pairs.adaptive.remap.edges.test_panel fpga.stopped.sites.pairs.adaptive.remap.edges.precheck.test_guard fpga.stopped.sites.pairs.adaptive.remap.edges.precheck.test_audit"),
    ("fixed-branch-controls", "-m unittest -v characterization.shuttle27.test_download characterization.shuttle27.expanded.branches.test_place characterization.shuttle27.expanded.branches.test_menu"),
    ("isolation-controls", "-m unittest -v fpga.stopped.sites.pairs.adaptive.remap.edges.boundary.test_passive fpga.stopped.sites.pairs.adaptive.remap.edges.boundary.test_proof"),
    ("fixed-branch-files", "-m unittest -v characterization.shuttle27.expanded.branches.test_records"),
    ("branch-menu-controls", "-m unittest -v characterization.shuttle27.expanded.branches.routes.test_routes characterization.shuttle27.expanded.branches.routes.test_simulate characterization.shuttle27.expanded.branches.routes.test_archive characterization.shuttle27.expanded.branches.routes.test_explorer"),
    ("stopped-byte-tests", "-m unittest -v bench.preload.test_readback"),
    ("stopped-simulation-tests", "-m unittest -v bench.preload.test_observations"),
    ("one-tile-tests", "-m unittest asic.accumulator.test_accumulator -v"),
    ("offset-controls", "-m unittest asic.offset.test_offset -v"),
    ("offset-switching", "-m unittest asic.offset.test_excite asic.offset.test_support -v"),
    ("offset-hardware-controls", "-m unittest fpga.offset.test_offset -v"),
    ("two-lane-serial", "-m unittest -v fpga.carrytile.test_link fpga.carrytile.test_acquire fpga.carrytile.test_published"),
    ("two-lane-stopped-controls", "-m unittest -v firmware.test_carrytile bench.carrytile.test_stopped bench.carrytile.test_capture"),
    ("two-lane-boundary", "-m unittest -v manufacturing.panels.tile_edge.test_edge"),
    ("power-enclosure-controls", "-m unittest -v manufacturing.panels.powerpads.test_enclosure manufacturing.panels.powerpads.test_carrier manufacturing.panels.powerpads.test_evidence"),
    ("two-lane-load-controls", "-m unittest -v asic.carrytile.test_loads manufacturing.loading.test_tile_compare manufacturing.loading.test_compare_fills"),
    ("carry-proof-controls", "benchmark/trace/test_bitproof.py -v"),
    ("carry-archive-controls", "scripts/test_carry_package.py -v"),
    ("two-lane-package-controls", "-m unittest -v scripts.one_tile.test_kit"),
    ("preload-swap-controls", "-m unittest -v bench.carrytile.preload.test_design bench.carrytile.preload.test_recordings"),
    ("retention-controls", "-m unittest -v bench.carrytile.targets.test_search bench.carrytile.targets.test_observe bench.carrytile.test_paired"),
    ("branch-controls", "-m unittest -v characterization.transient.preload_exchange.test_panel characterization.transient.preload_exchange.test_evidence characterization.transient.preload_exchange.test_monitor characterization.transient.preload_exchange.resolution.test_resolution"),
    ("operand-numerics", "-m unittest -v characterization.transient.preload_exchange.test_independent characterization.transient.preload_exchange.test_metric"),
    ("release-controls", "scripts/test_distribution.py -v"),
    ("release-assets", "scripts/test_research_release.py -v"),
    ("portable-controls", "scripts/test_portable.py -v"),
    ("presentation-controls", "benchmark/representation/test_frame.py -v"),
    ("presentation-scores", "benchmark/representation/test_scoreboard.py -v"),
    ("presentation-reader", "benchmark/representation/test_recovery.py -v"),
    ("presentation-repeats", "benchmark/representation/test_repeats.py -v"),
    ("layout-order-controls", "benchmark/cutoff/test_policy.py -v"),
    ("layout-score-controls", "benchmark/cutoff/test_decisions.py -v"),
    ("layout-certificate-controls", "benchmark/cutoff/test_certificate.py -v"),
    ("transport-controls", "scripts/test_parts.py -v"),
    ("charge-controls", "-m unittest characterization.charge.test_charge -v"),
    ("cover-controls", "-m unittest characterization.exercise.test_scope -v"),
    ("footprint-controls", "-m unittest characterization.footprint.test_decision -v"),
    ("wire-controls", "-m unittest discover -s characterization/wires -t . -v"),
    ("common-controls", "-m unittest characterization.crossmap.test_crossmap -v"),
    ("reference-controls", "-m unittest characterization.controlcase.test_controlcase -v"),
    ("uart-tests", "fpga/test_workload.py -v"),
    ("pilot-serial", "fpga/test_demo.py -v"),
    ("probe-serial", "fpga/test_probe_audit.py -v"),
    ("virtex-7-controls", "fpga/vc709/test_board.py -v"),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paper():
    """Check that the bundled sources match the checkout and BBL covers its citations."""
    base = ROOT / "paper"
    archive = base / "silicon-verdict-source.tar.gz"
    pdf = ROOT / "output/pdf/silicon-verdict.pdf"
    with tarfile.open(archive, "r:gz") as bundle:
        entries = bundle.getmembers()
        names = [m.name for m in entries]
        require(
            len(names) == len(set(names))
            and all(
                m.isfile()
                and re.fullmatch(r"[a-zA-Z0-9_-]+\.(tex|bib|bbl|png)", m.name)
                for m in entries
            ),
            "unexpected archive entry",
        )
        require(
            {"main.tex", "references.bib", "main.bbl"} <= set(names), "incomplete paper"
        )
        content = {m.name: bundle.extractfile(m).read() for m in entries}
        for name, data in content.items():
            if name != "main.bbl":
                require(
                    (base / name).read_bytes() == data, "paper source mismatch " + name
                )
        sources = "\n".join(
            v.decode() for k, v in content.items() if k.endswith(".tex")
        )
        refs = {
            k.strip()
            for group in re.findall(r"\\cite\{([^}]+)\}", sources)
            for k in group.split(",")
        }
        cited = set(re.findall(r"\\bibitem\{([^}]+)\}", content["main.bbl"].decode()))
        entries = set(re.findall(r"@\w+\{([^,]+),", content["references.bib"].decode()))
        require(refs and refs == cited and refs <= entries, "bibliographic coverage")
        needed = set(re.findall(r"\\input\{([^}]+)\}", sources))
        needed.update(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", sources))
        require(needed <= set(names), "absent TeX file")
    require(pdf.read_bytes().startswith(b"%PDF-"), "missing manuscript")
    return {
        "citations": len(refs),
        "source_sha256": sha(archive),
        "pdf_sha256": sha(pdf),
    }


def execute(name, task, out):
    path = out / (name + ".log")
    command = [sys.executable, "-B", *task.split()]
    with path.open("wb") as log:
        result = subprocess.run(
            command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=False
        )
    if result.returncode:
        failure = path.read_text(errors="replace")
        code = result.returncode
        why = f"signal {-code}" if code < 0 else f"exit {code}"
        detail = why if failure.strip() else f"{why}, no process output"
        with path.open("a", encoding="utf-8") as log:
            log.write(f"\n{name} stopped ({detail})\n")
        print(f"::error title=Offline reproduction::Failed check {name} ({detail})", flush=True)
        # Keep the names of failing controls visible even when a CI log expires.
        for test in re.findall(r"^(?:FAIL|ERROR): ([\w.]+) \(([\w.]+)\)$", failure, re.MULTILINE)[:8]:
            print(f"::error title=Failed unit test::{test[1]}", flush=True)
        print(failure[-1500:], file=sys.stderr)
        raise RuntimeError(f"{name} failed, see {path.relative_to(ROOT)}")
    record = {
        "check": name,
        "command": "python3 " + task,
        "exit_code": result.returncode,
    }
    text = path.read_text(errors="replace")
    if name == "paths":
        record["coverage"] = json.loads(text.strip().splitlines()[-1])
    if name in {"uart", "extended", "diagnostic"}:
        proof = json.loads(text.strip().splitlines()[-1])
        require(
            proof["evidence"] == "fpga_simulation"
            and proof["board_authenticated"] is False,
            "confused hardware and simulation",
        )
        record["simulated_frames"] = proof["verified_replies"]
    if name in dict(SUITES+DECK_TESTS):
        n = re.search(r"Ran (\d+) tests? in ", text)
        require(n and int(n[1]) > 0, "no tests ran")
        record["tests"] = int(n[1])
        skipped = re.search(r"skipped=(\d+)", text)
        record["skipped"] = int(skipped[1]) if skipped else 0
    print(f"PASS {name}", flush=True)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tests",
        action="store_true",
        help="also run the POSIX negative and fixture tests",
    )
    parser.add_argument("--solver-decks", action="store_true",
                        help="also verify the mapped product and SPICE inputs against local PDK files and evidence")
    args = parser.parse_args()
    require(sys.version_info >= (3, 12), "use Python 3.12 or newer")
    if not __debug__:
        raise RuntimeError("rerun without -O or PYTHONOPTIMIZE")
    root = ROOT / "build" / "replays"
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(dir=root, prefix="run-"))
    print("Logs in", out.relative_to(ROOT), flush=True)
    jobs = AUDITS + SUITES if args.tests else AUDITS
    if args.solver_decks:
        jobs += DECK_TESTS
    require(len(dict(jobs)) == len(jobs), "two checks share a log file")
    results = [execute(name, cmd, out) for name, cmd in jobs]
    archive = paper()
    skipped = sum(x.get("skipped", 0) for x in results)
    tests = sum(x.get("tests", 0) for x in results)
    summary = {
        "schema": "sv-evidence-replay-1",
        "device_tested": False,
        "approves_fabrication": False,
        "results": results,
        "manuscript": archive,
        "suites_requested": args.tests,
        "solver_decks_requested": args.solver_decks,
        "tests_run": tests - skipped,
        "tests_skipped": skipped,
    }
    print("PASS paper sources and", archive["citations"], "citation keys")
    report = out / "replay.json"
    report.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    print(
        f"{len(jobs)} checks. {tests - skipped} tests ran. {skipped} skipped. No hardware accessed."
    )
    print("Record", report.relative_to(ROOT))


if __name__ == "__main__":
    main()
