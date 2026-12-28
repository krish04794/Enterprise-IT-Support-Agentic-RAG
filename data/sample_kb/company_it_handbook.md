# NovaRetail Company IT Handbook

**Document ID:** NR-IT-HB-2026  
**Effective Date:** January 1, 2026  
**Owner:** NovaRetail Enterprise IT & Security Operations  
**Applies To:** All 3,000 NovaRetail employees, contractors, and remote staff

---

## 1. Connecting to the Company VPN from Home

NovaRetail uses **GlobalProtect VPN** (`vpn.novaretail.internal`) for secure remote access to internal systems, payroll, inventory portals, and staging environments.

### Setup & Connection Steps
1. Ensure your company-managed laptop is connected to a trusted home Wi-Fi or ethernet network.
2. Open the **GlobalProtect** client from the Windows system tray or macOS menu bar.
3. Confirm the portal address is set to `vpn.novaretail.internal`.
4. Click **Connect** and sign in with your NovaRetail SSO email (`firstname.lastname@novaretail.com`) and password.
5. Approve the **Microsoft Authenticator** push notification (number matching) on your registered mobile device.
6. Wait until the shield icon turns green and displays **Connected**.

### VPN Troubleshooting
- If connection times out, disconnect and reconnect after 30 seconds, or switch to the backup gateway (`vpn-backup.novaretail.internal`).
- Confirm your system clock is set to automatic time sync (MFA tokens fail if clock drift exceeds 2 minutes).
- Public hotel/airport Wi-Fi may block UDP port 4501; GlobalProtect automatically falls back to SSL on TCP port 443.
- Do not use personal consumer VPNs simultaneously with GlobalProtect.
- If the issue persists, open a ticket under **Network & Remote Access → VPN** or call the Service Desk.

---

## 2. Password Policy & Self-Service Reset

- Minimum length: **14 characters** (passphrases of 4+ random words are recommended).
- Passwords must not contain your name, employee ID, or `NovaRetail`.
- Never reuse any of your last **10** passwords.
- Passwords do **not** expire on a fixed timer unless a compromise is suspected or your account triggers a risk alert.
- After **5 consecutive failed login attempts**, your account locks automatically for **15 minutes**.

### How to Reset Your Company Password
1. Visit the self-service portal at `https://password.novaretail.internal` (accessible off-VPN).
2. Enter your NovaRetail email address.
3. Verify your identity using **Microsoft Authenticator** or your registered backup SMS/hardware key.
4. Create a new compliant password.
5. Wait **5 minutes** for directory sync before signing into VPN, Outlook, and Teams.
6. On macOS/Windows laptops, lock and unlock your session so cached credentials refresh.

If you are locked out without your MFA device, contact the IT Service Desk by phone for identity verification.

---

## 3. Multi-Factor Authentication (MFA) Policy

MFA is mandatory for **all** NovaRetail accounts, email, VPN, HR portals, and cloud tools.

- Approved MFA methods:
  1. **Microsoft Authenticator** (number-matching push — strongly recommended)
  2. **FIDO2 hardware security key** (YubiKey — required for IT admins and Finance approvers)
  3. Backup one-time passcodes issued only during device loss recovery
- **Critical Security Rule:** **Employees must NEVER share passwords, one-time codes, or MFA push approvals with anyone — including IT Support, Service Desk analysts, managers, or executives.**
- NovaRetail IT Support will **never** ask you to read back an MFA code, approve an unexpected push notification, or send your password by chat or email.
- If you receive an unexpected MFA prompt, tap **No, it's not me** immediately and report it as a security incident (`security@novaretail.com`).

---

## 4. Software Installation Rules

- Employees do **not** have permanent local administrator rights on company laptops.
- Install approved applications directly from **Company Portal** (Windows) or **Self Service** (macOS) without needing IT approval:
  - Microsoft 365 (Outlook, Teams, Excel, Word, PowerPoint)
  - Google Chrome, Microsoft Edge
  - Slack, Zoom, Adobe Acrobat Reader
  - Visual Studio Code, Git, Python 3.11+ (engineering roles)
- Unlisted or licensed software requires a **Software Request** ticket with manager approval and security review (SLA: 3 business days).
- Browser extensions outside the approved allowlist, pirated software, and unapproved cloud file-sharing tools are prohibited.
- Temporary elevated access (Just-in-Time admin) can be requested for up to **4 hours** for verified development tasks.

---

## 5. Laptop Troubleshooting Guide

### Slow Performance
1. Restart the laptop fully (do not just close the lid) — aim for at least one reboot per week.
2. Open Task Manager / Activity Monitor and close idle browser tabs or apps consuming > 70% CPU/RAM.
3. Verify at least **15 GB** of free disk space is available.
4. Check for pending Windows Updates / macOS Updates and install them outside peak meetings.

### Wi-Fi Keeps Dropping
1. Toggle Wi-Fi off for 10 seconds and back on.
2. Run **Forget Network** and reconnect to `NovaRetail-Corp` (office) or your home network.
3. Temporarily disconnect VPN to verify whether the underlying ISP connection is stable.

### Blue Screen / Freezing / Battery Drain
- If the screen freezes, press `Ctrl + Shift + Esc` (Windows) or `Cmd + Option + Esc` (macOS) to force-quit unresponsive apps.
- If battery drains faster than 2 hours under light use, capture a screenshot of battery usage and submit a **Hardware Diagnostics** ticket.
- Back up local files to **OneDrive for Business** before any repair or swap.

---

## 6. Email, Microsoft Teams & Collaboration Basics

- All work email and files must stay inside **Microsoft 365** (`Outlook`, `Teams`, `OneDrive`, `SharePoint`).
- Maximum email attachment size is **25 MB**; share larger files via OneDrive/SharePoint links with appropriate permissions.
- Report suspicious phishing emails using the **Report Phish** button in Outlook. Do not click links or enter credentials.
- If Microsoft Teams shows general login or audio issues locally, sign out, clear the Teams cache, and restart. For **current live Microsoft cloud outages or vendor-wide service incidents**, check the Microsoft 365 Service Health portal or external vendor status pages.

---

## 7. Contacting IT Support

- **Self-Service Portal:** `https://support.novaretail.internal`
- **Email:** `it-support@novaretail.com`
- **Security Incidents:** `security@novaretail.com`
- **24/7 Urgent Outage Hotline:** Extension `4111` (internal) or `+1-800-555-0199`
- **Standard Service Desk Hours:** Monday–Friday, 07:00–20:00 local time
