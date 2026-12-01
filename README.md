# Construction Risk Intelligence Hub

Open `site/index.html` for the current snapshot. The dashboard works offline once the project is downloaded, and source links open the publisher's site. To refresh the snapshot, run `python3 refresh.py` from this directory. It requires network access and the Python standard library.

## Data and editorial coverage

The prototype checks the Federal Register for OSHA, FMCSA, PHMSA and DOT documents, plus the official OSHA and Construction Dive feeds. The current snapshot combines original editorial briefs with short metadata-based briefs. Federal Register records display structured effective dates, comment deadlines and CFR references when available. RSS coverage is limited to feed items whose headlines match the topic filters. Agency sources determine the status of proposed penalties, rule changes and deadlines.

The refresh retains existing records, deduplicates by normalized URL and Federal Register document number, and updates source status even on partial failure. The overall success time records the latest run in which at least one source responded. Each source has its own success time. The regulatory calendar displays dates from tracked publications, so scope changes, stays and extensions still need verification against the current agency docket. Local, USVI, insurance, research and standards-body adapters can be added individually after checking publication terms and stable endpoints. Email alerts are disabled and the prototype collects no subscriber data.

The homepage photo is served locally from the Unsplash image at https://images.unsplash.com/photo-1504307651254-35680f356dfd.

## Hosting after approval

Codex Sites supports shared access, D1 storage, and recurring updates. A production Sites deployment would use a Worker to serve the archive from D1 and expose an authenticated refresh operation. A linked Sites automation would call that operation daily. Verify access and storage from an unattended run before enabling the schedule.

The static alternative is a GitHub repository running the included daily workflow with a static host configured to deploy the `site/` directory on pushes. Use a push-triggered host that observes commits made by the workflow, or deploy directly from the workflow. The repository keeps the historical archive and source check logs. The workflow is inert until placed in an Actions-enabled repository and no hosting is configured in this prototype.

## GitHub Pages evaluation

GitHub Free supports Pages for a public repository. The generated project URL works in a normal browser without a visitor account. A department-owned deployment depends on its public-repository and Pages policies.

After approval, use GitHub Actions as the Pages publishing source and set the repository variable `ENABLE_PAGES_DEPLOYMENT` to `true`. The included workflow refreshes the archive, commits it for persistence, uploads `site/`, and deploys the artifact directly. It preserves failed-source status in the artifact and flags feed failures in Actions. A branch push using the workflow token does not trigger a separate Pages build. Scheduled runs use the default branch and GitHub can delay runs or disable schedules in inactive public repositories. See https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule.

The Weekly Digest uses a rolling seven-day publication window in Eastern time. The daily brief prints today's coverage or labels and prints the most recent coverage when no story was published today. Its print layout uses the browser's Print or Save as PDF dialog.
