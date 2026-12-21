# Maintaining the Florida enclosure library

Start with the approved public record on the company website. Update the relevant CSV in [data](data/). The [field guide](docs/methodology.md) explains scope, units and exceptions.

## Publishing a change

1. Confirm the project ID, scope, source page, date, price and area labels. For a new city, add the local record, contact, service links and price rows together.
2. Use original summaries. Keep homeowner names, exact residential addresses, payment records, internal costs, suppliers, plans and private photos out of every branch and commit. Public business addresses belong in the contact directory.
3. Edit the CSV with the existing column order. If the structure changes, update the field list in templates, the field guide, the builder and the explorer together.
4. Use Python 3.10 or newer from the repository root. The build is offline and uses only the standard library.

```sh
python3 -I tools/build.py
python3 -I tools/build.py --check
```

5. Inspect the updated README, local pages, exports and explorer. Check every changed source URL in a browser and confirm that any published images on the destination page are approved. Review the written comparisons and materials guide manually.
6. Submit the files together for review. If a generated page became obsolete after a deletion or rename, review it before removing it. The check flags obsolete paths. The GitHub workflow uses read-only repository permissions. It checks the build and does not deploy the site.

## Files to edit

The CSV files, HTML template, logo, field list, contributing guide, methodology and materials guide are maintained directly. The build regenerates the README, index.html, JSON exports and the remaining Markdown pages. Change the templates or generator when revising generated text.

## Source checks

A passing build confirms consistency between local files. It cannot validate a live quote, certify a permit requirement, confirm a current rating or grant publication rights. Check those against the primary source. Use [the contact page](https://screen-factory-florida.com/contacts/) for sensitive corrections.

## WordPress synchronization

The optional **Sync SFF WordPress** workflow reads the company's public site. It never sends data to WordPress. The first run compares against the bundled snapshot. Use the default branch for manual runs.

1. Enable GitHub Actions. Run the workflow once with the pull request checkbox clear to preview the summary. No files are pushed in preview mode.
2. For proposed changes, permit Actions to create pull requests in the repository workflow settings. The job requests only repository contents and pull request write permissions. No personal token or WordPress credentials are used.
3. Run again with **Create a review pull request** selected if an immediate proposal is needed. Create a repository Actions variable named `SFF_SYNC_ENABLED` with the value `true` to enable the daily run at 09:17 UTC. Scheduled jobs can be delayed. Disable scheduled synchronization by removing the variable.
4. Review each proposed change in **Pull requests**. A public repository exposes the proposed branch before merge. Only publish data approved for public distribution. Use a private repository for confidential editorial review. The workflow never merges a pull request. Bot-created pull requests may require a maintainer to approve the check workflow.
5. Only one update proposal runs at a time. The job skips scans while a proposal is open. Further changes are picked up after it is merged or closed. Closing without merging leaves the previous baseline in place, so the same proposal can recur. Resolve incorrect information on the website or include a reviewed correction in the proposed branch.
6. After 60 days with no activity in a public repository, GitHub can disable scheduled workflows. Check the Actions history regularly. Re-enable the workflow in Actions if necessary.

### What changes

- Project and article lists come from the public WordPress REST API. Pagination is checked against both sitemaps. Modified timestamps and URL fingerprints determine which records are read in detail. Updates that leave these identifiers and timestamps unchanged can be missed.
- For new projects, check the public project number, completion date, city, category, price and any labeled areas. Use a public service-city-number slug without a customer name. The parser generates a short label. Add richer approved descriptions and materials manually. For existing projects the automatic edit is limited to the amount and check date. Reviewed summaries and technical details are retained.
- For the blog, new title, date, URL and a provisional topic are indexed. Check summaries, linked projects and existing categorization manually. HTML article bodies are never imported.
- Only recognized service tables with approved option labels and units can propose new ranges. The screen repair tables remain excluded. Verify bundled items, inclusions and published FAQs before merging. A change limited to explanatory prose may not trigger an edit to catalog content.
- A new, ambiguous or missing source can add an item to [the review queue](sync/review.csv). The source identifier for a project or post is its WordPress ID. Other references are existing slugs or URL hashes. Run `python3 -I tools/sync.py --lookup HASH` for the URL of a hashed page still listed on the site.
- For a flagged record, edit the relevant CSVs and remove that row from the queue only once resolved. Rebuild and verify the change. A merged timestamp records that the source was seen. Unresolved checks stay in the queue until an editor removes them. No automated deletions. Do not commit raw responses, site exports or customer data.
- Up to 30 changed sources are processed per run. Subsequent runs pick up the rest. If WordPress is unavailable, returns inconsistent pagination or disagrees with a sitemap, retry after the site or its cache recovers.

### Local checks

Work on a clean branch. Preview without writing using `python3 -I tools/sync.py`. To prepare the changes locally, use `python3 -I tools/sync.py --apply`. Inspect the diff and rerun all checks. These offline checks require Python 3.10+ on Linux with a system time zone database.

```sh
python3 -I tools/build.py --check
python3 -I tools/test_prices.py
python3 -I tools/test_projects.py
python3 -I tools/test_sync.py
```

[WordPress REST API](https://developer.wordpress.org/rest-api/using-the-rest-api/pagination/) · [GitHub schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) · [Repository settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)
