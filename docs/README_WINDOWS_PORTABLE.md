# Holding Smart — Windows portable package

This Candidate141 package is a self-contained **local Windows development/demo build**. It uses SQLite and binds only to loopback (127.0.0.1). It is not the multi-user PostgreSQL deployment and must not be used for confidential live organizational data.

## Start

1. Download the Candidate141 CI artifact named holding-smart-windows-portable from a successful GitHub Actions run, or use HoldingSmart_Candidate141_Windows_Portable_ReadyToExtract.zip from the Candidate141 test kit.
2. Extract the complete ZIP to a folder where the current Windows user has read/execute permission.
3. Open PowerShell in the extracted folder.
4. Create the first local administrator account by running:

    .\Provision-First-User.ps1

The password and confirmation are typed interactively and are not command-line arguments or shell-history values. The first account receives the senior_manager role for local company ID holding. For another company ID, pass -CompanyId.

5. Start the application:

    .\Start-HoldingSmart.ps1

The launcher asks Windows to allocate an available localhost port and prints the exact Dashboard and API docs URLs in the PowerShell window. Open the printed Dashboard URL and sign in with the account just created. Keep the PowerShell window open while using the application. Press Ctrl+C in that window to stop it. Port selection uses an OS-assigned listening socket (port 0), so an already-used port such as 8000 does not block startup.

## Local data and keys

The launcher stores the SQLite database, document files and per-install secrets below:

    %LOCALAPPDATA%\HoldingSmart\

Back up this directory while the application is stopped. Keep both secret files with the data backup; loss of the document key makes encrypted attachments unreadable. Do not copy the secrets into Git, email or shared folders.

## Scope and limitations

- This package uses one local SQLite database. It is intended for demonstration, evaluation and single-machine development.
- The package binds to localhost only; it is not exposed to the LAN.
- It does not install a Windows service, configure TLS, join organization SSO/MFA or provision PostgreSQL.
- For multiple companies and concurrent organizational users, use the PostgreSQL 16 Docker Compose deployment described in the main README, after completing the production release gates.
- Do not use the SQLite package as a substitute for the PostgreSQL backup/restore and disaster-recovery plan.
