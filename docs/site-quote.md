# Local site quotation

Run the installer form from the repository root with Python 3.10 or newer.

```sh
python3 scripts/site_quote.py
```

Open `http://127.0.0.1:8765` on the same computer. Enter any positive whole number of cameras, edit the assumptions, and select **Calculate estimate**. **Print / Save PDF** prints the result and its input assumptions. Editing a field hides the previous result and disables printing until the estimate is recalculated.

The tool works without internet access. It uses Python's standard library, contains its styles and script, and loads no external resources. It binds only to loopback. Stop it with Ctrl+C. `--port 0` chooses an available local port and prints its URL. A browser must stay connected to this local Python process to recalculate.

## When the site needs new recording hardware

Choose **Load India example** with an empty CSV field to try [four priced packages](india-prices.md). This button never replaces a populated quote. The example date stays visible in the package names when printed. Choose **Calculate estimate** to compare them using your current site settings.

If combining rows lowers the total, **Mixed recorder alternative** shows each group, the per-recorder load, disk margin and savings against the least expensive uniform option. [Worked examples for 9, 12, 13 and 16 cameras](compare-recorders.md#combining-recorder-sizes) explain the assumptions. Confirm that the proposed devices can be managed together before quoting.

Download the [supplier CSV template](vendor-template.csv) and keep only relevant alternatives. The eight examples use [published ratings](recorder-options.md). Replace them with usable limits after reserves. Blank recording limits need separate confirmation from the supplier. Fill in compatible disk capacity and current unit prices in INR before [comparing complete recorder and disk packages](compare-recorders.md). The template deliberately prices nothing by default. Count each expense only once when combining the selected package with installation and analytics costs.

## What enters a quotation

The camera field is editable for counts such as 1, 129, 257 or 425. Its example suggestions are 1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96 and 128. Suggestions do not limit the camera count or select a recorder tier.

The form calls `plan_site.plan(Site(...))` for validation, capacity, compute tiers, warnings and all monetary calculations. [The sizing guide](varanasi.md) explains the accounting. There is no separate browser calculation.

- Enter average recording Mbps per camera, an optional measured peak Mbps per camera, and the base retention horizon. Select continuous, motion or event retention.
- Enter event retention and the fraction of time covered by retained events, including pre/post capture. Motion and event fractions require measurements on representative footage.
- Select NVR reuse when the existing recorder keeps continuous footage. The edge then budgets event clips independently. The base mode does not alter that NVR assumption.
- Enter existing edge and NVR disk allocations independently. The result displays both required and additional capacity. Blank allocations are unknown and are budgeted as additional capacity.
- Set the maximum cameras per edge node as a planning assumption, default 16. The result shows the number of nodes, maximum node load and exact host split as host count × cameras per host. More than 16 cameras actually allocated to a host requires a supplied total site compute quotation. This limit requires measurement on the proposed hardware.
- Optionally enter a recorder's channel count and ingress Mbps specification together. An ingress limit requires an explicit channel rating. The result shows usable channels per recorder after the planner considers bitrate, recorder units, spare usable channels and a readable layout. Blank channel ratings use the planner's tier selection. Without a peak bitrate entry, peak ingress uses the average recording bitrate and the form calls out that assumption. Mixed recorder layouts show units × rated channels, with the largest unit's rating reported alongside the exact layout. An unverified bandwidth limit cannot certify recorder throughput.
- Enter the **total site** compute price in INR or leave it blank for the planner's provisional allowance across the planned nodes. A supplied compute price covers all nodes and is never multiplied again. Replace the storage price per decimal TB with a supplier allowance. Add cameras, PoE, UPS, cabling, installation, support and taxes to the combined other-cost field as applicable.

For NVR reuse, recorder units describe the total required across the site, including existing equipment. For edge-only recording, the recorder layout is a comparison. No recorder hardware purchase cost is added implicitly. Include any required new recorder prices in the supplied other costs.

Disk cost is a linear allowance for the calculated shortfall. Purchase whole compatible drives and account for audio, exports, snapshots, filesystem overhead, endurance and redundancy separately. The default free-space allowance is 20%. The estimate is indicative and does not guarantee camera capacity or retention.

The optional site reference is processed in memory. The server saves no quotations and suppresses request logging. Printing creates a document under the browser's normal print workflow. Keep exported quotations according to the installation's normal records process.

## Measured example

For eight cameras at 2 Mbps, seven days of NVR continuous retention, thirty days of edge events at a 5% retained fraction, 0.1 TB existing edge allocation and 2 TB existing NVR allocation, the result is 0.324 TB edge required and 1.512 TB NVR required. Additional edge capacity is 0.224 TB. Additional NVR capacity is zero. Supplied compute of ₹18,000, storage allowance ₹5,000/TB and other costs ₹5,000 produce an indicative total of ₹24,120.

Hardware tiers are candidates for acceptance testing on the actual machine. Confirm simultaneous motion, stream limits, decoder and detector performance, retention, power recovery and real-device playback before a customer commitment. The current isolated pilot has synthetic video-path evidence. Real camera and physical phone acceptance remain separate checks.

## Verification

```sh
python3 -m unittest discover -s scripts -p 'test_site_quote.py' -v
```

The stdlib tests verify planner parity for every count from 1 through 128 and counts 129, 257 and 425, typed optional recorder limits, node limits, total site compute prices, NVR reuse and storage shortfall, blank allowances, validation, escaped text, local HTTP calculation and rejected foreign origins/hosts. The HTTP server does not access camera streams or modify services.

On 20 December 2026 the extended form was exercised through the private SSH forward in WebKit and Chromium at 390×844 and 1440×1000. The run checked the reference quote, invalidation after editing, NVR reuse, calculations for 1, 6, 15, 129, 425 and bandwidth-limited 128 cameras, print state, no horizontal overflow, no external requests and no JavaScript errors. Chromium also produced an A4 PDF. Both engines ran on desktop, including a phone-sized viewport.

See [the matrix](site-matrix.csv) for initial comparisons and [the local evidence](india-market.md) for examples of partially populated recorders.

## Use a measured detector time in a quote

Leave **Measured detector p95 per region** empty for the original manual allocation. Otherwise the form and CLI model one serial detector worker per host. Enter a high-percentile wall time from the actual hardware, model and runtime, including transfers and preprocessing for one region. Set detection FPS, busy regions per frame and a reserve for bursts. If the timing already includes the full set of crops for one image, enter one region to avoid counting the work twice.

```sh
python3 scripts/plan_site.py --cameras 17 --detector-p95-ms 35 --detect-fps 5 \
  --regions-per-frame 2 --detector-reserve 0.30
```

This example assumes every camera is active. One camera consumes 35 × 5 × 2 = 350 ms of detector time per second. With 700 ms/s available, one host takes two cameras. Allocation is eight pairs plus one single. The recorder comparison is still one 32-channel recorder and the default 2 Mb/s, 7-day continuous estimate is still 3.213 decimal TB with a 20% disk reserve. These are illustrative inputs. Use a real incoming bandwidth limit and installed compute quote before selling.

The lower of the detector screen and the manually selected camera cap controls the split. A single camera exceeding the budget is rejected. An entered total compute quote stays a site total, so verify the quote covers every new host. This is an all-motion planning calculation. P95 is a sample percentile, not a deadline guarantee. Decoder, tracker, network, heat, shared memory, multi-stream scheduling, outages and local event quality still require a soak test. Do not assume the laptop's times apply to a mini PC.

### Compare the local model lab with a site

Open **Compare detector trials for this site** under the calculated estimate. The table reads the [offline detector summary](benchmarks/detector-lab.json) and applies this site's camera count, manual host cap, detection FPS, busy regions and reserve to each measured p95 latency. It shows how many serial workers would be needed under these assumptions beside person matches, small-person matches and false positives. Keep one region for a full five-pass tiled measurement unless that complete call repeats multiple times per frame. The table does not set prices, select the configured detector or appear in the printed customer quote. If the file is absent, the planner still works.

The source is Edge Model Lab's detector scorecard export from the 24-image COCO comparison on an i7-14700HX laptop. The CPU and Intel paths ran under a 1.2-core CPU quota, except RF-DETR Nano and TinyFormer-S CPU runs under 0.65 cores. CUDA ran with 1.7 cores and an 8 GB RTX 4070 Laptop. The 0.5 confidence and IoU screen covers 57 people, 26 under 64 pixels tall. The P95s are rounded up to the nearest microsecond before planning. A precision hint is an inference runtime request. Results do not establish N150 throughput, field event accuracy or that Frigate can directly load a given export. [Review model terms and adapters](detector-options.md). Do not use the laptop timings as measured inputs for a different machine.

## Compare local appliance measurements

When an appliance has completed the 24-image detector screen, use its aggregate from the lab. Supply an explicit description of the tested hardware.

```sh
python3 scripts/site_quote.py --detector-report /path/to/detector-lab.json --machine 'Pilot A · N150 · 16 GB'
```

The server reads a local snapshot at startup, checks the fixture digest and trial values, and labels the comparison with the supplied hardware. It does not upload a file or change any price, accepted configuration or detector input. The digest identifies the fixture and cannot authenticate the host. Check the runner's machine inventory and logs. The [full paired replay](field-qualification.md) must separately exercise the camera and recording paths.
