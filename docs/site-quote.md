# Local site quotation

Run the installer form from the repository root with Python 3.10 or newer.

```sh
python3 scripts/site_quote.py
```

Open `http://127.0.0.1:8765` on the same computer. Choose 2, 4, 8 or 16 cameras, edit the assumptions, and select **Calculate estimate**. **Print / Save PDF** prints the result and its input assumptions. Editing a field hides the previous result and disables printing until the estimate is recalculated.

The tool works without internet access. It uses Python's standard library, contains its styles and script, and loads no external resources. It binds only to loopback. Stop it with Ctrl+C. `--port 0` chooses an available local port and prints its URL. A browser must stay connected to this local Python process to recalculate.

## What enters a quotation

The form calls `plan_site.plan(Site(...))` for validation, capacity, compute tiers, warnings and all monetary calculations. [The sizing guide](varanasi.md) explains the accounting. There is no separate browser calculation.

- Enter average recording Mbps per camera and the base retention horizon. Select continuous, motion or event retention.
- Enter event retention and the fraction of time covered by retained events, including pre/post capture. Motion and event fractions require measurements on representative footage.
- Select NVR reuse when the existing recorder keeps continuous footage. The edge then budgets event clips independently. The base mode does not alter that NVR assumption.
- Enter existing edge and NVR disk allocations independently. The result displays both required and additional capacity. Blank allocations are unknown and are budgeted as additional capacity.
- Enter the quoted compute price in INR or leave it blank for the planner's provisional tier allowance. Replace the storage price per decimal TB with a supplier allowance. Add cameras, PoE, UPS, cabling, installation, support and taxes to the combined other-cost field as applicable.

Disk cost is a linear allowance for the calculated shortfall. Purchase whole compatible drives and account for audio, exports, snapshots, filesystem overhead, endurance and redundancy separately. The default free-space allowance is 20%. The estimate is indicative and does not guarantee camera capacity or retention.

The optional site reference is processed in memory. The server saves no quotations and suppresses request logging. Printing creates a document under the browser's normal print workflow. Keep exported quotations according to the installation's normal records process.

## Measured example

For eight cameras at 2 Mbps, seven days of NVR continuous retention, thirty days of edge events at a 5% retained fraction, 0.1 TB existing edge allocation and 2 TB existing NVR allocation, the result is 0.324 TB edge required and 1.512 TB NVR required. Additional edge capacity is 0.224 TB. Additional NVR capacity is zero. Supplied compute of ₹18,000, storage allowance ₹5,000/TB and other costs ₹5,000 produce an indicative total of ₹24,120.

Hardware tiers are candidates for acceptance testing on the actual machine. Confirm simultaneous motion, stream limits, decoder and detector performance, retention, power recovery and real-device playback before a customer commitment. The current isolated pilot has synthetic video-path evidence. Real camera and physical phone acceptance remain separate checks.

## Verification

```sh
python3 -m unittest discover -s scripts -p 'test_site_quote.py' -v
```

Eight tests verify planner parity for the four presets, NVR reuse and storage shortfall, custom prices, blank allowances, validation, escaped text, local HTTP calculation and rejected foreign origins/hosts. The HTTP server does not access camera streams or modify services.

On 20 December 2026, WebKit and Chromium checks passed at 390×844 and 1440×1000. They exercised initial and edited quotations, NVR reuse, the ₹24,120 reference, preservation of inputs, stale-result hiding, print state, no horizontal overflow and zero external requests or JavaScript errors. Chromium also generated A4 PDFs. These were desktop browser checks with a phone-sized viewport.
