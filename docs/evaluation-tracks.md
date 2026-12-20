# Evaluate CCTV Edge independently

CCTV Edge has its own core checks for cameras, recording, storage arithmetic, event matching and the viewing application. The general model benchmarks belong to Edge Model Lab. Camera storage questions in a Qwen benchmark measure the language model's response and give no evidence about recording quality, detection recall or how many streams an appliance can sustain.

Run the core checks from the repository root with Python 3.12 or newer, a compatible Node.js installation and the web app's existing development dependencies. The command uses the checked-out code and installed tools. It writes local evidence into a new directory and exits with a failure if any check fails, times out or lacks a required tool.

```sh
python3 scripts/evaluate.py --output data/evaluation/core-001
```

The command runs three existing Python suites, web core tests, TypeScript checks and ESLint. The Python suites cover deterministic storage and recorder sizing, camera configuration, recording continuity, event regression checks, fixture capture validation and the portable Frigate harness. The web tests cover camera source handling, stream URLs, backfill ranges, processing coverage, incident filters, visibility polling and site Wi-Fi state. It sets `EDGE_LOCAL_SUMMARY=false` for every subprocess. It starts no model server, camera connection, Frigate container or live deployment.

Use `--python-only` on a machine without the web development tools. The JSON report explicitly records that reduced scope. It does not certify the web application. Each output directory contains `report.json` and a log for each check. An existing directory is rejected to preserve prior evidence. Keep local reports and logs in the ignored `data/` tree because unrelated changes to tests might print site-specific information.

The optional event-summary integration has a separate contract check.

```sh
python3 scripts/evaluate.py --track integration --output data/evaluation/integration-001
```

This runs four local tests of bounded category counts, the generated model request, bilingual deterministic fallback text and rejected model responses. All inputs are synthetic. It makes no request to a model endpoint and provides no model-quality score. The [summary API documentation](summary.md) describes optional runtime inference and its deployment requirements. The [incident fixture](../scripts/fixtures/incident-events.json) is a synthetic CCTV application example. It is separate from general language-model evaluation.

The [recorded core run](results/core-evaluation/core.json) passed 238 Python tests and 23 web tests on the local development Mac, plus TypeScript and ESLint. The [integration run](results/core-evaluation/integration.json) passed four contract tests. The core Python count includes the four new runner regression tests. Their injected failures are intentional fixtures. The aggregate command still reports success only when all actual checks pass. Committed reports contain commands, status and elapsed time, with no device addresses or credentials. Logs remain in the local output folders.

These software checks prove their listed assertions. Appliance throughput and resource use need a [synthetic stream trial](../scripts/frigate-smoke/README.md), [paired field trials](field-qualification.md) and [pixel and timestamp checks](verify-recording.md). Event precision, recall and alert delay need independently labelled replay of representative day and night footage. Follow the [installation acceptance process](acceptance.md) for retention, failure recovery and on-site verification. Store those measurements separately from software test results and optional summary inference.
