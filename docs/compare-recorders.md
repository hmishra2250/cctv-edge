# Compare recorder packages

Use this CLI to rank quoted recorder and disk combinations for a site's continuous video retention. Supply actual usable specifications and unit prices from a vendor quote. Python 3.10+ and the standard library are sufficient.

```sh
python3 scripts/compare_recorders.py vendor.csv --cameras 15 \
  --bitrate-mbps 2 --peak-mbps 4 --retention-days 14
python3 scripts/compare_recorders.py vendor.csv --cameras 425 \
  --bitrate-mbps 2 --peak-mbps 4 --retention-days 14 --json > comparison.json
```

Camera count accepts any positive whole number. Retention must be positive. The default free-space allowance is 20%, adjustable with `--free-fraction`. Peak Mbps defaults to average if omitted, with an explicit note in the result. Use measured busy-scene peak ingress including transport overhead before ordering hardware.

## Vendor CSV

The CSV must contain exactly these column names, in any order. Multiple rows can compare different disk options for the same recorder SKU.

| Column | Supplied value |
| --- | --- |
| `sku` | Recorder and disk option reference, up to 120 printable characters |
| `channels` | Usable recording channels per recorder, positive integer |
| `incoming_mbps` | Usable incoming Mbps per recorder after reserves |
| `recording_mbps` | Usable simultaneous recording Mbps per recorder after reserves |
| `bays` | Usable compatible disk bays per recorder, positive integer |
| `disk_tb` | Decimal capacity of one compatible disk, before the free-space allowance |
| `recorder_inr` | Price per recorder excluding separately priced disks |
| `disk_inr` | Price per compatible disk |

All specifications must be positive and finite. Prices must be supplied, finite and nonnegative. An explicitly entered zero is accepted as a quoted zero-cost item. Blank prices are excluded from ranking. Missing or invalid row specifications are also excluded, with the CSV row and reason recorded. Incorrect CSV headers stop the command.

The following rows and prices are **fictional test inputs**. They are neither product specifications nor supplier quotations.

```csv
sku,channels,incoming_mbps,recording_mbps,bays,disk_tb,recorder_inr,disk_inr
FICTIONAL-16CH-4TB,16,100,100,2,4,10000,5000
FICTIONAL-16CH-6TB,16,100,100,1,6,9000,7000
FICTIONAL-128CH-10TB,128,400,400,16,10,90000,22000
```

## How allocation works

The tool calls `plan_site.plan` for continuous NVR storage and records that capacity in its report. Average bitrate determines retention capacity. Peak bitrate checks both incoming and recording Mbps. Channel count, those two bandwidth limits and storage across usable bays determine how many equal-bitrate cameras fit on one recorder.

For each row, the allocator considers whole recorders with every feasible camera occupancy and the whole disks needed for that occupancy. It minimizes total supplied recorder-plus-disk price. Ties prefer fewer recorders, then fewer disks. This can assign different camera counts and disk counts to individual units of the same model. Each unit has to satisfy all its limits independently. The algorithm uses memory proportional to camera count and work proportional to camera count times the smaller of camera count and usable inputs per recorder.

Each ranked result includes unit and disk quantities, total and component prices, supplied specifications, limiting factors, and grouped assignments. A group states the number of identical units, cameras and disks on each unit, peak Mbps, required TB and installed TB per unit. The structured report also lists infeasible and excluded rows. Exit status 0 means at least one priced package is feasible under the inputs. Exit status 1 means none is ranked.

Examples checked by tests follow.

- Sixteen cameras at 2 Mbps for fourteen continuous days require 6.048 decimal TB with the default free-space allowance. One 6 TB disk does not fit. A one-bay 6 TB recorder needs multiple units for this site.
- Fifteen cameras under the same retention assumptions require 5.670 TB. One 16-channel recorder with two usable bays can hold two 4 TB disks. The first fictional row therefore totals ₹20,000 for one recorder and two disks.
- A 128-channel recorder with 400 Mbps usable incoming and recording bandwidth accepts at most 100 cameras at a measured 4 Mbps peak. A 128-camera site requires at least two such recorders even if storage is sufficient.

## Scope of the estimate

Each numbered alternative uses one recorder model and one disk size throughout the package. The separate mixed calculation allows different complete packages across recorders. Existing-hardware credits, RAID, mirroring and shared storage require a different comparison. The result prices the entire package rather than subtracting installed equipment.

The storage calculation includes the selected free-space allowance. Audio, exports, snapshots, database and filesystem overhead, redundancy, disk write speed and simultaneous playback need additional verification or allowance. Ensure quoted bays and disk sizes are supported together. Confirm codec, resolution, client limits, power, firmware and stream compatibility with the exact vendor model.

The total includes only the supplied recorder and disk unit prices. Cameras, analytics machines, PoE, switches, cabling, UPS, installation, tax and support need separate budgeting unless included in the vendor unit prices. The result is conditional on the entered quote and measurements.

## Combining recorder sizes

For every possible camera count on a single unit, the allocator keeps the least expensive qualifying row and the smallest disk count on a price tie. It then covers the exact active camera count at minimum total cost, breaking ties by fewer recorders and then fewer disks. The same algorithm also runs once per vendor row for the original rankings. Each unit must satisfy its own channel, incoming, recording and storage limits. The mixed calculation never combines the recorder price from one offer with the disk price from another.

The JSON field `mixed` holds the best assignment across all eligible rows, or null if none is feasible. The form and text CLI highlight it only for strictly lower cost. Supply compatible choices with enough stock. The calculation assumes equal loads, unlimited quantities at the supplied prices and no additional integration cost. Confirm common playback, management and maintenance arrangements. The current archive connector controls a single recorder per installation.

Using the [four India examples](india-retail-sample.csv) at 2 Mbps average, 4 Mbps peak, 14 days, continuous recording and a 20% disk reserve gives the following recorder and disk costs. These prices exclude cameras, installation, compute and network equipment. Request a larger single-recorder quote too. The examples cover only 4- and 8-channel devices.

| Cameras | Cheapest uniform package | Lowest across all rows | Cameras per unit and disk | Savings |
| ---: | ---: | ---: | --- | ---: |
| 9 | ₹35,656 | ₹34,626 | 5 on 2 TB and 4 on 2 TB | ₹1,030 |
| 12 | ₹46,638 | ₹40,117 | 8 on 4 TB and 4 on 2 TB | ₹6,521 |
| 13 | ₹46,638 | ₹41,147 | 8 on 4 TB and 5 on 2 TB | ₹5,491 |
| 16 | ₹46,638 | ₹46,638 | 8 on 4 TB twice | ₹0 |

Five streams on 2 TB have only 5.8% bitrate headroom above the required reserve. Check measured nighttime bitrate before relying on that saving.

```sh
python3 scripts/compare_recorders.py docs/india-retail-sample.csv --cameras 12 --bitrate-mbps 2 --peak-mbps 4 --retention-days 14 --json
```

## Verification

```sh
python3 -m unittest discover -s scripts -p 'test_*recorders.py' -v
```

Nine mixed-package tests include an independent exhaustive search on small cases. Ten uniform-package tests cover central retention accounting, the 6 TB shortfall, whole disks, per-recorder storage, incoming and recording bandwidth bottlenecks, integer assignments for 1, 129, 257 and 425 cameras, price ranking, unusable options, omitted prices and structured CLI output. No camera, network or GPU access is needed.

## Paste a quote into the local form

Start `python3 scripts/site_quote.py` and open its printed loopback URL. Paste a CSV including the header into **Optional vendor CSV comparison**, then calculate. No uploaded quote file is created. The text is processed in memory and returned in the form so it can be corrected. Request logging stays disabled. Browser print/PDF is the explicit document export.

The result ranks complete recorder-and-disk packages in price order, with quantities, bottlenecks, per-unit camera/disk assignments and supplied specifications. Invalid or unpriced rows appear with reasons. Package prices remain separate from the main site estimate. The comparison always assumes continuous video for the base retention days, independent of the main planner's motion/event policy. Existing equipment is not credited.

The optional web comparison has bounded work.

- At most 8 option rows and 8 KiB of CSV text are accepted.
- At most 512 cameras are allocated per comparison. The main site planner continues to accept larger positive counts. Use the CLI when the optional comparison exceeds this bound.
- Comparison numeric inputs use at most 32 characters, six decimal places, an exponent from −6 to 6 and a magnitude up to one billion. Specifications must remain positive. Prices can be explicitly zero. These checks also cover the site's average/peak bitrate, base retention and free-space fraction when used for the comparison.
- Only one allocator runs at a time within the local quotation process. A concurrent comparison gets a retry message.

An optional comparison error leaves the successful main site estimate visible. Numeric or pricing errors in individual rows exclude those rows. A malformed header or an exceeded work limit stops the optional comparison. All CSV and result text is HTML-escaped. The CSV entry box is hidden when printing, while ranked results and their specification breakdowns remain available over multiple pages. Editing inputs hides the prior estimate and comparison until recalculation.

Fifteen quotation tests now include pasted comparison parity, missing prices, exponent/length/magnitude limits, oversized rows/counts, escaping and HTTP requests that preserve the main plan when optional allocation is unavailable. Run `python3 -m unittest discover -s scripts -p 'test_site_quote.py' -v` to repeat them.
