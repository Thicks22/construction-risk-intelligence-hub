# Construction Risk Intelligence Hub

Open `site/index.html` for the current snapshot. The dashboard works offline once the project is downloaded, and source links open the publisher's site. To refresh the snapshot, run `python3 refresh.py` from this directory. It requires network access and the Python standard library.

## Site structure and shared layout

Every page in `site/` shares one navigation and one footer so a topic has the same address everywhere.

- `layout/nav.html` and `layout/footer.html` are the single source for the menu and footer links.
- Each page holds `<!-- NAV:START -->…<!-- NAV:END -->` and `<!-- FOOTER:START -->…<!-- FOOTER:END -->` markers. Edit the partials, then run `python3 apply_layout.py` to rewrite those blocks in every page. `python3 apply_layout.py --check` changes nothing and exits 1 if any page is stale or missing a marker. The script uses only the standard library.
- Do not hand-edit the content between the markers. `refresh.py` rewrites only the `<!-- traffic:begin -->` and `<!-- traffic:lead:begin -->` blocks in `traffic.html`, so the shared nav and footer are not affected.
- `site/nav.js` is progressive enhancement for the dropdowns (one open at a time, Escape to close, and opening a collapsed homepage group when the URL targets something inside it). The menu works as plain links and `<details>` without it.
- Homepage topic sections keep their element IDs (`#legal`, `#watch`, `#digest` and so on) because `app.js` renders into them. Add, rename or remove an ID only together with the matching `app.js` change. `app.js` calls `find(id)` without null checks, so a missing ID stops the page script.
- Canonical homes: Source Monitoring and Editorial methodology live on `sources.html`; the Resource Library lives on `resources.html`. Other pages link to them instead of repeating the content.
- `site/sitemap.xml` lists the canonical pages. Add a line when a page is added.

## Dashboard and feature inventory

The homepage is the compact editorial dashboard. Its lead column contains the
featured article and Top Five Stories; the right column contains the existing
compliance calendar, One Number to Know, OSHA safety stories and alerts, and
quarter-end countdown. The ticker, seven-day weather/location controls and daily quote remain above
the dashboard; the real jurisdiction selector is in its right-hand rail. The archive
keeps every search and operational-area filter; full topic previews and print
brief previews can be expanded. Existing deep links open the applicable
disclosure automatically. Information Sources remains at `./#sources`.

| Feature / canonical route | Existing script and data contract retained |
| --- | --- |
| Homepage header, source ticker, featured, Top Five, critical alerts | `source-ticker.js`, `source-snapshot.js` → `app.js`, `data.js`; edition/update/source IDs, `#source-intelligence`, `#featured`, `#top`, `#critical-alerts` |
| Weather and real jurisdiction selection | `weather.js`, `weather-forecast.json`, `weather-locations.json`; existing weather preset/device controls and `#regional` selection, stories and resources |
| Quote and quarter countdown | `quote.js`, unchanged `quotes.json`, `quarter-end.js`; all quote and quarter IDs |
| Compliance calendar and OSHA alerts | `regulatory.html#deadlines`, `#watch`, `#regional`, `#dob-notices`, `#official-alerts`; `app.js`, `field-watch.js`, `alerts.js`, `notify.js`, published alert files; homepage calendar and notification controls retained |
| Intelligence and legal | `insurance.html`, `labor.html`, `legal.html`, `subcontractors.html`; `app.js` and `laborpress.js`; homepage topic IDs and specialized inputs remain in disclosures |
| Incidents, market, technology, electrical, environmental, marine, recalls | Existing filtered news views `?topic=…#latest` and original homepage section anchors; no new duplicate data feeds |
| Traffic, camera maps and schedules | `traffic.html`, `work-zone-cameras.html`, `work-zone-cameras.js`, `work-zone-cameras.geojson`; traffic generated regions untouched |
| Storm Watch | `storm-watch.html`, `storm-watch.js`, weather and storm snapshots and thresholds |
| Underground utilities | `underground-utilities.html#safe-digging`, `underground-lookup.js`, existing public references and both downloadable 811 PDFs |
| Training and resources | `toolbox-talks.html`, `safety-videos.html`, `safety-certifications.html`, `resources.html#library`; existing libraries, scripts, JSON and links |
| Statistics and benchmarks | `safety-statistics.html#benchmarking`, `safety-statistics.js`; the homepage statistic still uses the published snapshot |
| Archive and article details | `./#latest`, `app.js`, `data.js`; query, categories, source, year, operation, trade, activity, role and article dialog unchanged |
| Daily and weekly printable reports | `briefings.html#daily-risk`, `briefings.html#digest`; existing print buttons, story containers and hidden printable sections retained on homepage |
| Source Monitoring and methodology | `sources.html#monitor`, `sources.html#methodology`, `source-monitor.js`, `source-reviews.json`; queue, source acceptance and verification unchanged |

The shared navigation has seven groups: Dashboard, Intelligence, Safety &
Compliance, Field Operations, Training & Resources, Data & Analytics, and
Briefings. Detailed monitoring, methodology, source information and resources
are in the footer; the compact source status and scrolling ticker stay on the
homepage. No page routes were added or removed. The hourly refresh schedule,
article collection, acceptance, verification, manual review and generated
data files are not part of this layout change.

### Alert-first OSHA Intelligence Center

The first homepage block below navigation combines existing verified critical
risk alerts with recent official regulatory publications and the three next
verified calendar dates. Recent official alert previews cover a 30-day window
and label final rules, proposals and notices separately. The status reports
failed official checks rather than implying complete coverage.

`osha.html` is the dedicated OSHA Intelligence Center, with official alerts
defaulted to OSHA, a publication-type filter, upcoming published OSHA dates,
notification controls and links to official standards, guidance and safety
resources. It uses the existing `alerts.json` snapshot, not a new feed or
acceptance rule. All other agency alerts remain accessible on the existing
regulatory page. Quick links are alphabetical; the full archive follows
the expandable category directory and briefing links. The source ticker,
weather, quote, safety resources, calendar and region selector are preserved.

### Layout regression checks

`tests/layout_feature_baseline.json` inventories all 17 original pages,
including element IDs and types, static links, and script/data-view dependencies.
`test_dashboard_layout.py` checks that those contracts remain present.
Generated traffic regions are intentionally excluded from this fixed inventory
because the hourly refresh updates them. `test_site_structure.py` also checks
all local links and anchors, duplicate IDs, and traffic marker preservation.
Run `python3 apply_layout.py --check` and `python3 -m unittest discover tests`
before committing a layout change.

## Data and editorial coverage

The prototype checks the Federal Register for OSHA, FMCSA, PHMSA and DOT documents, plus the official OSHA and Construction Dive feeds. The current snapshot combines original editorial briefs with short metadata-based briefs. Federal Register records display structured effective dates, comment deadlines and CFR references when available. RSS coverage is limited to feed items whose headlines match the topic filters. Agency sources determine the status of proposed penalties, rule changes and deadlines.

The refresh retains existing records, deduplicates by normalized URL and Federal Register document number, and updates source status even on partial failure. The overall success time records the latest run in which at least one source responded. Each source has its own success time. The regulatory calendar displays dates from tracked publications, so scope changes, stays and extensions still need verification against the current agency docket. Local, USVI, insurance, research and standards-body adapters can be added individually after checking publication terms and stable endpoints. Email alerts are disabled and the prototype collects no subscriber data.

The homepage photo is served locally from the Unsplash image at https://images.unsplash.com/photo-1504307651254-35680f356dfd.

## Hosting after approval

Codex Sites supports shared access, D1 storage, and recurring updates. A production Sites deployment would use a Worker to serve the archive from D1 and expose an authenticated refresh operation. A linked Sites automation would call that operation daily. Verify access and storage from an unattended run before enabling the schedule.

The static alternative is a GitHub repository running the included daily workflow with a static host configured to deploy the `site/` directory on pushes. Use a push-triggered host that observes commits made by the workflow, or deploy directly from the workflow. The repository keeps the historical archive and source check logs. The workflow is inert until placed in an Actions-enabled repository and no hosting is configured in this prototype.

## GitHub Pages evaluation

GitHub Free supports Pages for a public repository. The generated project URL works in a normal browser without a visitor account. A department-owned deployment depends on its public-repository and Pages policies.

After approval, use GitHub Actions as the Pages publishing source. The included workflow refreshes the archive, commits it for persistence, uploads `site/`, and deploys the artifact directly. It preserves failed-source status in the artifact and flags feed failures in Actions. A branch push using the workflow token does not trigger a separate Pages build. Scheduled runs use the default branch and GitHub can delay runs or disable schedules in inactive public repositories. See https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule.

The Weekly Digest uses a rolling seven-day publication window in Eastern time. The daily brief prints today's coverage or labels and prints the most recent coverage when no story was published today. Its print layout uses the browser's Print or Save as PDF dialog.

### Source expansion and maintenance

The GitHub Pages workflow is scheduled at minute 17 every four hours (UTC). GitHub can delay or skip scheduled events during service load. A push changing the site, source directory, or refresh script also triggers a run. Source checks retry transient failures and record per-source check and success times. A successful check can find zero qualifying articles. Failed checks preserve the archive and do not prevent other sources from publishing.

NYC Buildings weather advisories and New York Workers’ Compensation Board bulletins use the agencies’ public dated indexes. Federal Highway Administration uses its published safety RSS feed. The initial backfill is bounded to the past 90 days and the records exposed by each endpoint. New articles must resolve to the same publisher and article path before publication. The archive merges canonical URL matches and sufficiently specific same-day headline matches, while distinct headlines remain separate. Dates from the original publication determine archive order; retrieval timestamps record when an article was first added.

`sources.json` records reference-only publications and restrictions. LaborPress remains manually curated. Sources that only offer unverified or restricted access are kept as references; they are excluded from the hourly workflow. The site’s source directory exposes the current retrieval method, status, and last success for automated sources.

### Phase 2 intelligence features

The homepage keeps its existing navigation and cards. New archive controls are under More archive filters. The weekly print button groups the previous seven days by operational area and adds sourced calendar dates. Resources & Benchmarks and Source Monitoring are linked in the footer. Benchmark periods and populations are stated alongside each value; data is an editorial snapshot and reference links provide ongoing access. The NYSDOT and Utility Dive checks are subject to the same URL verification and source monitoring as other feeds. LaborPress remains a curated link source.

## Operational relevance

`operational-profile.json` defines the public description of the operating areas, primary jurisdictions, scoring thresholds, and URL-specific editorial exceptions. The refresh ranks relevance using operational fit (35 points), geography (20), potential impact (25), source authority (10), and timeliness (10). The operational area filter matches any selected area in the archive. The score and suggested departmental review describe potential exposure and do not establish company applicability or regulatory status.

ENR, AGC and RegScan use their public RSS endpoints. New sources share the existing archive and deployment workflow. The initial 90-day window is limited to items the public feeds expose. Source Monitoring lists candidate counts, scope and date exclusions, relevance exclusions, duplicates, and accepted article links for each run. SmartBrief and Appello are manual discovery references. Public SWCA, Enhesa, Origami Risk and Document Crunch resources are reviewed individually.

## Quote of the Day

The homepage reads `site/quotes.json` directly. Add new entries at the end with a unique `id`, exact `text`, credited `author` (identify fictional speakers where applicable), `theme`, source `reference`, HTTPS `sourceUrl` when available, and verified `rights`. Use the original work or a reliable edition, and check that the wording and attribution match. The browser skips duplicate IDs and normalized quote text.

The Eastern calendar date determines the rotation. Deploy library changes at the start of a new cycle if maintaining the existing date-to-quote schedule is important, as changing the library length can shift the rotation. The homepage carries a built-in editorial fallback. No change to the news collection schedule is required.

### Expanded source coverage

The pre-expansion refresh checked six agency queries through the Federal Register, the CPSC recall API, and publisher feeds from OSHA, U.S. Department of Labor, Construction Dive, Utility Dive, Insurance Journal, Business Insurance, Commercial Risk, Safety+Health, USVI Labor and Public Works, FHWA, ENR, AGC and RegScan. Dated indexes covered NIOSH Science Bulletins, NYSDOT, NYC Buildings weather advisories and the New York Workers’ Compensation Board. LaborPress used curated original links.

| Publisher | Retrieval and scope |
| --- | --- |
| NYC Buildings | The agency’s dated press index links directly to monthly enforcement bulletin PDFs. |
| NYC DOT | Dated releases linking to NYC DOT’s own work-zone notices go to Traffic & Road Risk and Health & Safety. |
| NYSDOT | The current statewide news index replaces the former year-based URL. The filter accepts work-zone enforcement and travel restrictions or reopenings. |
| NYS Department of Labor | The dated recruitment index supplies original notices for building trades apprenticeships. |
| Government of the U.S. Virgin Islands | The official RSS feed supplies territory-specific construction permits and utility or road work announcements. |
| Travelers and AXA XL | Publisher article indices and article-level publication metadata supply construction insurance and loss-control items labeled Insurer guidance. |
| New York Building Congress | The WordPress reports API supplies original construction outlook and workforce research. |
| PHMSA | A focused Federal Register API query retrieves original excavation damage advisory bulletins and corrections. |

The PHMSA advisories, NYC DOT work-zone releases, insurer articles and Building Congress reports use a one-year discovery window because these publications are less frequent. Other new checks use a 90-day window. Each window is limited to items exposed by its endpoint. Publisher dates control archive order. The same workflow runs at minute 17 every four hours UTC and publishes the refreshed static site.

The existing OSHA, NIOSH and USVI Labor and Public Works checks continue. The Public Works RSS is stale and newer road updates on its news page point to social posts. The Chemical Safety Board news sample focused on industrial process incidents. The Common Ground Alliance site denied automated access during verification. New York 811’s feed was mostly old items or event promotion. Zurich did not expose a verified dated construction guidance index. LaborPress remains curated under the publisher’s access terms. The regional council checks returned a missing, empty or stale feed. New York Building Congress coverage uses original reports from its API, whose news listings also include media pickups and general statements.

### Toolbox Talks directory

Edit `site/toolbox-talks.json` to add a topic or resource. Give each topic a unique, stable, lowercase hyphenated `id`, a `title`, `category`, an original `description`, and a `keywords` array with trade names and common aliases. Add each verified resource to `resources` with its `title`, `publisher`, and direct `url`. Set `format` to `PDF` for a direct PDF, and set `related` to `true` when the resource covers only part of the topic. An empty `resources` array displays “Talk needed.”

Verify the final URL and the title or first PDF page before adding external material. For a future approved company-authored talk, use a relative path to a public, publishable file under `site/` and credit its authoring organization. The GitHub Pages site is public. The directory republishes summaries and links, with publisher terms governing the source material.

### Safety Videos directory

Edit `site/safety-videos.json` to add a video. Use a stable hyphenated `id`, a task-based `title`, `publisher`, direct video `url`, `category`, an original one-sentence `description`, search `keywords`, and the `linkChecked` date (YYYY-MM-DD). Add `equipment` when the demonstration depends on specific gear. Add `runtime`, a timestamped URL with `startTime`, and `publisherReference` when verified. Leave unavailable metadata blank. Use `talkIds` from the Toolbox Talks directory for links in both directions.

Open the publisher’s video and check the demonstration before adding or updating an entry. If assigning a start time, verify that the timestamp opens at the right point. Use the manufacturer’s model name where visible and identify reconstructions as incident reviews.

### Manual source verification

Add a human decision to `verificationRequests` in `sources.json` using the exact source name from the refresh configuration. Provide the category, publisher and inspection URLs, reason, date flagged, and scope (`new` or `existing`). Update the request URLs or reason when the decision changes materially. Routine fetch failures stay in Source Monitoring.

Reviewers with repository write access can use the existing Refresh source archive workflow or copy its prefilled GitHub CLI command from the queue. The workflow records the authenticated GitHub actor and UTC timestamp in `source-reviews.json` before publishing. Names and notes are public. A decline requires a reason. Pending new sources and declined sources are held out of automated collection, with previously published articles retained. Approval clears the review hold while existing manual-only settings and automated health remain independent.

### Homepage statistics and regulatory dates

Maintain One Number to Know and the Compliance Calendar in `site/field-watch.js`. The statistic changes on Monday in America/New_York. Include the source, data period, geography, and the measured population or denominator where applicable.

Calendar dates use an ISO date or a verified annual `monthDay` deadline. Include the issuing agency link, jurisdiction, date type, and action. Put undated items in `updates`. A dated update also appears in the calendar with a short `calendarAction` and a link back to the full update. Remove or revise entries when an agency supersedes a date or proposal.

### Safety Statistics

`statistics-sources.json` lists each official endpoint, adapter, measures, and rotation order. `statistics-seed.json` stores source-verified historical records. The normal refresh stores versioned results in the published snapshot. Reporting periods determine period selection, while release dates order the latest releases. Undated pages are labeled accordingly. NYC DOB values are closed-calendar-year totals from a live dataset and can be revised.

An ambiguous release enters Source Monitoring for review. Match the displayed review ID to a `manualRecords` key in `statistics-sources.json`, add the verified record(s) using the seed schema, then approve in the existing review workflow. The workflow rejects statistics approval without staged figures. The staged values become public statistics only after approval and refresh. Use the same metric ID for revisions and a new ID for a changed definition. Keep genuinely comparable populations and units together.

### NYSDOT Work Zone Camera Schedule

The Traffic page links to `site/work-zone-cameras.html`. The shared refresh workflow runs `python3 camera_schedule.py`, which discovers NYSDOT’s deployment PDF on the state program page, validates its rows using Poppler (including the compact Road table, where column spacing can collapse), and publishes one same-site GeoJSON snapshot for the directory and map. A failed check retains the last verified schedule, and an unchanged schedule retains its change timestamp. To validate a sample without publishing it, run `python3 camera_schedule.py --verify-pdf /path/to/schedule.pdf`.

`camera-locations.json` caches road features confirmed against NYSDOT Roadway Inventory or NYS Exits. Cache entries are matched by county, route and published location wording. Add a Point or LineString only when the source supports it, record the reference, and describe any approximation. Unmatched entries remain searchable without geometry. Visitors never make geocoding requests. Leaflet fetches OpenStreetMap’s standard tiles on demand for normal interactive viewing and displays provider attribution. The directory and cached locations do not depend on the tiles.

The New York traffic map also includes NYC DOT’s construction closure permits and a curated NYC school slow zone. Permit windows may include intermittent restrictions. Check the agency advisory and posted signage before routing. The school announcement is checked at most weekly and its verified school block stays separate from camera approvals and confirmed camera operations. The 511NY portal and NYC DOT advisories remain official travel links. Unknown or materially changed mapping evidence appears in Source Monitoring. Keep location matches conservative and record which official geometry supports each entry.

### Publisher trust and source attention

In `sources.json`, `trustedPublishers` records established publisher identities by source name and exact official hostname. The separate `trustedPublisherEndpoints` list identifies exact, already-vetted endpoints that may skip a redundant publisher review. Keep restricted and manual sources in their existing reference and manual lists. Publisher trust does not authorize a different endpoint or waive article and specialist record validation.

Fetch and parser outages are recorded in Source Monitoring and retried by the existing scheduled refresh. Retain human review for unresolved publisher identities or records requiring interpretation. Review decisions remain in `source-reviews.json`.

### OSHA QuickCards

The dedicated `site/osha.html#quickcards` directory contains the complete official QuickCards catalog as of its displayed verification date, with direct links to every listed PDF language version. Maintain it against https://www.osha.gov/publications/bytype/quickcards rather than guessing filenames. Keep official titles and language links, preserve any OSHA notices about revision status, and verify direct PDF responses before updating the catalog/date and regression counts. The homepage safety desk links to a short selection and the full A–Z directory; its priority strip is reserved for the next verified mandatory compliance date (filing, posting, permit expiration or another expressly mandatory deadline; optional public-comment deadlines and ordinary rule effective dates remain in the full chronological calendar) and a recent final rule or official report of a court ruling. Other regulatory previews, safety stories, and notification controls remain in the full-width safety desk.

### Official OSHA & DOL Alerts

Open `regulatory.html#official-alerts` or subscribe in a feed reader to
https://thicks22.github.io/construction-risk-intelligence-hub/alerts.xml .
The existing :17 hourly job runs `python3 alerts.py` independently. It keeps
a rolling year of official Federal Register documents and releases available
from the OSHA and DOL RSS feeds. RSS history is limited to items actually seen.
The rule patterns, agency slugs and release feeds are in `site-alerts.json`.
MSHA takes precedence over its parent department. Document numbers and
normalized release titles plus publication dates identify overlapping items.
Short excerpts come from publisher text. Dates in each alert's `deadlines`
object are available for future calendar integration. No calendar parser was moved.

`site/alerts.json` contains both alerts and the alert source checks consumed
by Source Monitoring. A failed source keeps previous records and last success.
The local seed is not evidence that a GitHub runner can reach a given source.
Run `python3 -B -m unittest discover -s tests` for offline checks.

**Enforcement limitation.** The official DOL OpenAPI definitions for
[inspection](https://apiprod.dol.gov/v4/dataset_documentation/10334) and
[violation](https://apiprod.dol.gov/v4/dataset_documentation/10338) specify
query authentication only. This feature prohibits sending credentials in URLs.
It makes no authenticated requests. Without the Actions secret DOL_API_KEY the
status is “not configured”. With it, the status explains the header restriction.
The $100,000 proposed penalty threshold is reserved for owner confirmation and
does not enable collection. Recheck both contracts before adding a header client.

**Optional GitHub notifications.** Disabled by default. Create the repository
label `alert`, enable Issues, add `issues: write` to the refresh job's existing
permissions and map `GITHUB_TOKEN: ${{ github.token }}` only in the alerts step.
Then set `issues` to true in `site-alerts.json`. Watch the repository for Issues
and enable email under GitHub notification settings. The first run silently
seeds `site/alerts-state.json`. IDs seen while disabled are also suppressed.
Never reset that file to replay history. No email service or address list is used.

### Source monitoring and archive acceptance

- The existing hourly refresh checks priority official regulatory indexes. Every
  six hours (measured from the previous industry attempt), that same runner also
  refreshes industry and regional news; specialist research, safety-statistics,
  incident and subcontractor collection remain on the full daily run. A scheduled
  hourly run can be delayed by GitHub Actions; these are target cadences, not SLAs.
- Relevance rules and publication windows live in `operational-profile.json`.
  New automatically collected stories must meet all five checks: exact trusted HTTPS publication host
  (explicit aliases in `sources.json`), date within the source-specific window
  (90 days by default, longer for some research/official advisories), score at
  least 40, distinct canonical URL and normalized title (recurring NWS alert
  titles use distinct alert URLs), and original-link verification including the
  final hostname. Regular and priority-regulatory collection use the same rules
  in `relevance.py`. Existing archive records are preserved; newly accepted
  records contain the acceptance version, decision, score and explanation.
- `curated-articles.json` contains individually checked, dated publisher links.
  Both refresh paths add nonduplicate selections to the archive, preserve
  the first retrieval date, label them as curated rather than automatic feed
  discoveries, and respect sensitive-reporting/source review holds. The seed
  does not alter automated source status or bypass verification for feeds.
  On December 31, 2026, the eight initial articles were read at their original
  publisher URLs and dates confirmed. Seven passed the direct automated link
  verifier; the WTW surety article was read in public web results but its
  publisher returned HTTP 429 to direct automated requests.
- Source Monitoring shows the latest attempt, last successful check, last
  content change, adapter scope, publication counts and reason-specific filter
  counts per source. Raw feed item counts and post-filter adapter candidate
  counts are not interchangeable. The aggregate is the latest measured attempt
  per source, excluding incomplete checks; it is not a historical trend. Each source also retains seven calendar days of check attempts, failures, new articles and updates, starting at rollout. A successful response with unverified article candidates is labeled partial coverage and remains visible in the incomplete-check filter, even when some candidates were accepted. Empty responses are labeled separately from responses that contained no qualifying new articles.
- LaborPress is already a configured trusted publisher. The collector now looks
  for its publicly advertised same-host RSS feed from the construction/trades
  category page; if none is advertised or the fetch fails, it records the gap.
  It does not guess a feed, circumvent blocks, or scrape protected content.
- A rolling 30-day official regulatory audit runs at least weekly; unsuccessful
  indexes keep their retry start dates and ordinary collections retain their
  last covered publication watermark. A feed that no longer carries older
  stories cannot guarantee recovery; this is not a claim of exhaustive coverage.
- Named incidents are difficult to identify reliably from headlines, so new
  incident, enforcement/case-study and litigation reporting is conservatively
  routed to the existing human review queue, including when a trade feed uses
  a generic label for allegations, serious incidents or court reporting.
  The three exact URLs in `acceptance.recheckPublishedUrls` are rechecked
  on either refresh path. Their previously public archive metadata is retained
  separately in the generated snapshot: they are absent from the public article
  list while pending or declined, and can be restored after approval even if
  the feed no longer carries them. Other historical records are unaffected.
  Statistics and subcontractor
  records retain their existing verification/staging rules. New publisher
  onboarding remains manual because the existing refresh workflow does not
  commit automated edits to the review ledger.
- The ten declared manual sources remain explicitly manual until a working
  authorized endpoint can be verified from GitHub Actions. The Federal Register
  API is a verified alternative for covered *regulatory documents*, not an
  equivalent to OSHA press releases, NIOSH bulletins, local incident releases
  or highway advisories. Official OSHA/DOL alerts remain independently monitored.
  No proxy, alternate user-agent impersonation, or 403 bypass is used.
- In the priority Federal Register lane only, if the public article link
  cannot be verified, the exact official GovInfo edition/document may be
  used after the API detail and GovInfo title, publication date, and document
  number agree and the alternate URL independently passes the same acceptance
  checks. The original Federal Register listing remains linked, and the
  monitor counts verified official alternates. A failure of both routes
  retains the recovery window; no unverified item is published.
- Storm Watch uses NWS CAP event onset and expected ending time for the
  forecast timeline and message expiration for freshness. It discards
  expired messages at collection time; a warning issued before its onset
  remains visible for the expected event interval even when the message
  needs a refresh before the event begins. The UI flags messages whose
  refresh deadline has passed and directs readers to current NWS warnings.
  This follows the [NWS CAP training distinction](https://www.weather.gov/media/wrn/calendar/2023NWS-CAP-User-Training.pdf#page=15).
- Hyperlink repairs are exact, not blanket redirects: archived retired WAPA
  and NYSDOT URLs resolve to the matching, independently verified official
  PDF or state publication, including related sources. Archive identity and
  previous publisher URL are retained. Link checks reject visible security
  verification and not-found headings even when a publisher returns HTTP 200.
  Other publisher access restrictions are not bypassed. Public NWS alerts
  open a readable rendering of the exact notice, with the original JSON
  available explicitly and a current-alert fallback if that notice expires
  or cannot be fetched. Source Monitoring still retains technical links.
- Storm Watch resolves full feature IDs, official property URLs and bare NWS
  alert URNs to the individual notice. If the identifier is missing, the
  reader gets the official current-alert list rather than raw collection data.
