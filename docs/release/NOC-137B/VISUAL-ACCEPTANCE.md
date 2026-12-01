# Visual acceptance checklist

Status: awaiting actual CI capture and owner visual review. A passing layout check is not owner approval.

For every captured module review dark/light, 1920×1080, 2560×1440, 1024×768 and 390×844; viewport and full-page images; typography, labels, charts, filters, paging, focus, loading/empty/error states and drill-downs. Require zero document overflow. Wide tables may scroll inside an accessible named region.

| Module group | Required review |
|---|---|
| Approved dashboard/login/shell | Preserve NOC-137A; expanded/collapsed/mobile/fullscreen and themes |
| Network operations | Topology, maps, tower health, device/MikroTik/Ubiquiti evidence, RF diagnostics, microwave, Down Detector |
| IPAM and inventory | Mobile document width, local table scrolling, filters, detail dialogs, pagination |
| Technician and maintenance | Role navigation, one main landmark, documents and work-order workflows |
| Infrastructure/GIS | Fiber, planning/LiDAR, cellular, map controls, layers, source provenance and unknown data |
| Customers/business | Signup, installation, cancellation, competitor records, customer impact, ROI and Powercode boundaries |
| FCC BDC | Eleven views: preparation, Fabric, maps, subscriptions, validation, comparison, challenges, export; safeguards unchanged |
| Communications/admin | Unified communications, Twilio/Telnyx, Slack, SendGrid/SMTP, configuration, secret protection, release readiness |
| Public WordPress | Installed status/signup/cancellation plugins; host-theme compatibility, mobile, dark/light component styling |

The machine-readable capture manifest identifies the actual 42 views and every variant. Final acceptance ledger records exact runs/artifacts; no planned capture is a passed test.
