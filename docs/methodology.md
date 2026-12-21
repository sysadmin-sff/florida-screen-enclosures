[Library home](../README.md) · [Editable CSVs](../data/) · [JSON manifest](../exports/manifest.json)

# Data sources and interpretation

Screen Factory Florida publishes this portfolio to show what was included in specific jobs. The company is the source of project, location and price information. Independent directories, state records and customer platforms are linked where relevant. This is a contractor portfolio with a selected mix of projects, not a representative survey of the Florida market.

## Coverage

The initial December 16, 2026 snapshot used the [project sitemap](https://screen-factory-florida.com/projects-sitemap.xml), [blog sitemap](https://screen-factory-florida.com/post-sitemap.xml), [service sitemap](https://screen-factory-florida.com/services-sitemap.xml) and [contact page](https://screen-factory-florida.com/contacts/). Category and index URLs do not count as separate jobs. Each published project ID occurs once. Articles, photographs, locations and price examples can describe the same work, so the only source for project counts is the project file.

The Gulf Coast comparison includes the published Florida west coast markets and surrounding inland communities. Tamarac and Vero Beach are retained in the portfolio under Other Florida. Project city follows the locality shown in the project description. A Tampa Bay service page can link to a project in Lutz or Thonotosassa. A city page with no exact match in the sample says nothing about the full volume of work there.

## Updates

The optional daily WordPress workflow compares publication timestamps and proposes changes for review. Editors verify the scope and total before accepting an update. A new project can have a short category and city label until a longer description is reviewed. The article index can include an initial topic assignment. Case studies, reviews, contact details, editorial comparisons and credentials have their own review process. The latest source check shown on the home page is the most recent dated entry, not a check of every source on that date.

## Project data

| Field | How to read it |
| --- | --- |
| project_id | Public SFF identifier stored as text. The original source and photos are linked in source_url. |
| city, state, market | Locality and regional grouping for this example. A contact address is a separate record. |
| service | Editorial category based on the actual scope. New enclosures, replacement, extensions and rescreening are separated. |
| completed_on | Completion date at the available precision, YYYY-MM-DD, YYYY-MM or YYYY. No missing day is inferred. |
| approx_value_usd, value_basis | Historical nominal USD. Rounded totals are kept at the source precision. No inflation adjustment. The basis identifies published, combined or unresolved amounts. |
| dimensions_ft | Source dimensions as text. Feet and inches are shown explicitly. An L-shaped or variable-depth deck rarely fills the rectangle given by its maximum spans. |
| footprint_sqft | Reported base area, including approximate values. For an addition it can refer only to the added portion. |
| structure_sqft | Figure described as structure area by SFF. |
| screen_sqft | Area covered by mesh or a motorized screen. A mixed job can include additional work beyond this measurement. |
| other_area_sqft | Area with a different or unclear measurement basis. Retained for reference only. |
| mesh, scope, construction | Selected product and design details in plain English. These are summaries of project highlights. |
| permit_review, installation | Project-specific wording for separate stages. A reported build can include preparation. Typical estimates are excluded. A project requiring no permit sets no precedent for another property. |
| checked_on | Date the public source was reviewed for this snapshot. |

Areas can overlap. Do not add these fields together. For example, [St. Petersburg 20665](projects/20665.md) has a 1,515 sq ft base, 3,146 sq ft structure and 386 sq ft insulated roof section within the same job. The area used for a rate has to be specified on a proposal.

## Pricing rules

- [Project 3189](projects/3189.md) lists conflicting dates and figures for the enclosure and combined work. Only the year is retained. Its amount remains blank and the record is excluded from price statistics.
- [Project 4367](projects/4367.md) lists approximately $14,000 for the enclosure and $900 for four lights. The $14,900 entry is the sum of those two amounts.
- [Project 20329](projects/20329.md) gives about 2,204 sq ft and a 58 × 38 ft footprint. We classify this figure as the approximate base. The work duration is ambiguous. The same duration issue applies to [3313](projects/3313.md).
- In [project 3419](projects/3419.md) the 9,300 sq ft figure has no precise measurement label. It appears in other area. The overall dimensions stay separate.
- [Project 4776](projects/4776.md) records the installation end and project completion separately. We use the later project completion date.
- In the [comparison table](comparisons.md), each priced Gulf Coast project receives equal weight within its category. The median of an even sample averages the two middle values. Groups below five display the observed endpoints only. Use these as examples. There is no universal quote formula here.

Service guides and completed project totals answer different questions. Local guide rows preserve the service page, option, unit and publication context. A general Florida page is a company-wide guide. The qualifier range-plus means the published upper bound has a plus sign. Model-specific and general shutter tables describe different options. Compare like products and confirm current specifications in the quote. Repair work is linked in the city directory. A confirmed scope is needed before publishing comparable repair rates.

## Other files

- **cities, offices, services** link each published market to its county, contact details and service URLs. Office designations use explicit wording in company guides. Check the destination address and arrange visits in advance.
- **articles, stories, article_projects** index dated posts, selected case studies and direct project-number references. A missing project number stays blank. Archived promotions and company notices retain their dates.
- **comparisons** links sets of projects by ID. CSV stores these IDs separated by spaces. JSON stores an array.
- **reviews and reputation** keep selected paraphrases separate from platform ratings. Feed order and counts change. Unspecified cities and relative dates remain blank. A profile can aggregate other platforms.
- **company** links the records behind company and process statements. Registration date, contractor license and accreditation are separate events.
- CSV files use UTF-8 and comma separators. Empty fields map to JSON null. Zero is never substituted for a missing price. The cities JSON includes service links for convenience.

## Citing or correcting a record

Use the original project URL, number, date, scope and currency. Link the relevant service guide when using a range. To flag a correction, [send the public source and field name](https://screen-factory-florida.com/contacts/). Please keep private customer details out of public threads.
