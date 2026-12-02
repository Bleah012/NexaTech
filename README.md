# Computer Manufacture Sales System

**NexaTech Systems**  
USIU–Africa · SWE4040A – Software Construction and Development  
Project lead — Abraham Baraza

## Module scope

US-02, Custom Computer Build Configuration, combines two programs using a simulated hardware catalog.

- **Program A** retrieves CPU, motherboard, RAM, storage, GPU, and PSU options. Its validation API checks required selections, stock, and compatibility and reports estimated power draw.
- **Program B** itemizes and prices a validated build in KES, then saves a private quotation with the issued component prices.

## Approved three-tier architecture

| Tier | Technology and responsibility |
| --- | --- |
| Presentation Layer | HTML5, Tailwind CSS and JavaScript for the responsive interface |
| Application/Business Logic Layer | Python and Flask for component validation, price calculation and quotation generation |
| Data Layer | Cloud Firestore with Firebase Authentication. SQLite remains available for rollback during migration. |

The team will develop using Windows, PowerShell and VS Code, test with Pytest, and use Git and GitHub for version control.

## Development status

The NexaTech homepage and PC builder are available. The builder uses Program A for compatibility and stock feedback and Program B for pricing and private printable quotations.

The project follows Scaled Agile Lean Software Development and uses human–AI pair programming with project lead approval between stages.

## Project structure

| Path from the project root | Responsibility |
| --- | --- |
| `frontend/` and `backend/nexatech/presentation/` | Flask page routes, HTML5 templates, local Tailwind CSS, vanilla JavaScript, font and image assets |
| `backend/nexatech/application/` | Program A validation and Program B pricing and quotation services |
| `backend/nexatech/data/` | SQLite configuration, models, simulated catalog and seed commands |
| `backend/nexatech/__init__.py` | Flask application factory |
| `wsgi.py` | Flask entry point |
| `evidence/` | Development records and academic screenshots |

## Run the SQLite rollback on Windows

These commands were verified with Python 3.14.6, Node.js 24.16.0, and PowerShell 7.6.9. Run each line from the NexaTech project root. If `.venv` already exists, start from the second line.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --cache .npm
npm.cmd run build:css
.\.venv\Scripts\python.exe -m flask --app wsgi catalog seed
.\.venv\Scripts\python.exe -m flask --app wsgi run
```

Open [the local NexaTech homepage](http://127.0.0.1:5000/) or the [PC builder](http://127.0.0.1:5000/builder). Press **Ctrl+C** in the terminal to stop Flask. Run `npm.cmd run build:css` again after changing Tailwind classes or the CSS source. The generated stylesheet is excluded from Git and rebuilt locally from the npm lockfile and presentation sources.

## Create and inspect the SQLite rollback database

From the NexaTech project root, run each command separately in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m flask --app wsgi catalog seed
.\.venv\Scripts\python.exe -m flask --app wsgi catalog status
```

The seed command creates `instance/nexatech.sqlite3` and populates the six hardware categories with simulated components. Rerun it to insert missing catalog and stock rows while preserving existing prices and stock counts. Amounts ending in `_minor` use integer KES minor units (100 minor units per KES).

See the [Step 4 database evidence](evidence/step-04-database.md) for verified seed counts and compatibility scenarios.

## Program A API

| Method and path | Result |
| --- | --- |
| `GET /api/components` | Lists hardware with specifications, catalog prices in integer KES minor units, and stock. Add `?category=cpu` or another supported category to filter. |
| `POST /api/configurations/validate` | Accepts `{"selections": {"cpu": 1}}` with component IDs from the catalog. Allowed keys are `cpu`, `motherboard`, `ram`, `storage`, `gpu`, and `psu`. |

Validation returns `valid`, `complete`, `selected_count`, `power`, and structured `errors` containing a code, category, and message. Pass `?include_stock=1` to include the current stock quantities for resolved selections. Evaluated builds return HTTP 200 even when incomplete or incompatible. Malformed request bodies and invalid catalog filters return HTTP 400.

Run the tests from the project root.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

See the [Step 5 evidence](evidence/step-05-program-a.md) for API examples and observed test results.

## Program B API

| Method and path | Result |
| --- | --- |
| `POST /api/configurations/price` | Returns an itemized price in integer KES minor units for a complete, compatible, in-stock build. |
| `POST /api/quotations` | Saves the build and quoted amounts, then returns HTTP 201 with a reference, a private access cookie, and the quotation URL. |
| `GET /quotations/{reference}` | Opens the saved quotation in the client holding its access cookie. Send `Accept: application/json` for JSON. Requests without the matching cookie receive HTTP 404. |

Both POST requests accept the Program A selections format. Invalid builds return HTTP 422 with validation details. The price response includes `price_version`. Send it with the same selections to the quotation endpoint to confirm the reviewed amount. If the price changes, the endpoint returns HTTP 409 with an updated breakdown and saves no quote. Rerun `catalog seed` when upgrading an existing project database. This creates the quotation issuance table and preserves existing records.

The default assembly charge is KSh 2,500.00. To change it locally, set the following before starting Flask. The amount is in KES minor units.

```powershell
$env:NEXATECH_ASSEMBLY_CHARGE_MINOR = '250000'
```

In Firebase mode, quotations belong to the signed-in Customer. Sales Staff can read customer quotations by reference. SQLite rollback quotations use the browser cookie from the legacy workflow.

See the [Step 6 evidence](evidence/step-06-program-b.md) for sample commands and test results.

## Using the PC builder

Select one part from each of the six categories. The builder reports compatibility and availability as choices change. A compatible, in-stock build shows its component subtotal, assembly charge, and total in KES. If the price changes during saving, review the updated total before saving again. Choose **Save quotation** and then **View printable quotation** in the same browser session. The quote page has a **Print quotation** button.

The font and hardware images are served locally. See the [Step 7 frontend evidence](evidence/step-07-frontend.md) for their sources and licensing, the demonstration build, and browser verification results.

## Firebase migration

See [Firebase migration](evidence/firebase-migration.md) for the folder layout, emulator commands, catalog import, role setup, and current verification status.

- [Approved project instructions](AGENTS.md)
- [Development evidence](evidence/)
- [Step 8 integration results](evidence/step-08-integration.md)
