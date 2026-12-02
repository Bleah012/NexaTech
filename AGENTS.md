# NexaTech Systems project instructions

- University: USIU–Africa
- Course: SWE4040A – Software Construction and Development
- Project: Computer Manufacture Sales System
- Startup: NexaTech Systems
- Project lead: Abraham Baraza

## Approved architecture and stack

Use strictly three tiers.

1. **Presentation Layer** uses HTML5, Tailwind CSS and JavaScript for a modern, responsive interface.
2. **Application/Business Logic Layer** uses Python and Flask for application behavior and business rules.
3. **Data Layer** uses Cloud Firestore in Firebase mode. Keep the pre-migration SQLite backup for evidence and rollback.

Firebase Authentication identifies Customer, Sales Staff, and Administrator roles. Customers issue and read their own Firestore quotations. Sales Staff may read saved customer quotations. Trusted project operators assign role claims. Keep this work within US-02.

Use Pytest for testing and Git and GitHub for version control. Develop on Windows with PowerShell and VS Code.

## Scope

Implement only the Custom Computer Build Configuration module (US-02). It consists of two integrated programs.

- **Program A** handles hardware selection, availability checks and compatibility validation. Support selection of a CPU, motherboard, RAM, storage, graphics card and power supply. Validate CPU socket, processor support, RAM type and capacity, storage interface, estimated power requirements and stock availability.
- **Program B** calculates the price and generates a basic quotation in Kenyan shillings (KES).

Use simulated hardware catalog data.

## Development and evidence

- Follow Scaled Agile Lean Software Development and apply human–AI pair programming.
- Keep the source code clean, modular and documented. Maintain the three-tier architecture throughout development.
- Record AI prompts, code changes and actual test results. Never fabricate implementation or testing results.
- Keep development evidence in the local `evidence/` directory and exclude it from GitHub.
- Start each module or change on a feature, fix, or maintenance branch from `main`. Open a pull request into `main`, wait for CI to pass and review the changes, then merge and delete the topic branch.
- Tell the project lead when to capture screenshots for academic evidence. Keep explanations concise.
- Complete one stage at a time. Obtain the project lead’s explicit approval before proceeding to each subsequent stage.

## Development stages

1. Development environment setup and verification.
2. Git repository initialization.
3. Three-tier project directory structure.
4. Database creation and seeding.
5. Program A development.
6. Program B development.
7. Frontend development.
8. Program integration.
9. Unit and integration testing.
10. Final documentation and implementation evidence.
