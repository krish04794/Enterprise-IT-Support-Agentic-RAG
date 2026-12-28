# NovaRetail IT Service Desk Runbook

**Document ID:** NR-SD-RB-2026  
**Effective Date:** January 1, 2026  
**Audience:** Tier 1 / Tier 2 Service Desk Analysts & Store Operations IT

---

## 1. Ticket Priority & SLA Matrix

| Priority | Example Scenario | First Response SLA | Resolution Target |
| --- | --- | --- | --- |
| **P1 — Critical** | Store POS outage, company-wide VPN outage, active security breach | 15 minutes | 4 hours |
| **P2 — High** | Single store network degraded, manager locked out during payroll | 30 minutes | 8 business hours |
| **P3 — Normal** | Individual VPN issue, software install request, slow laptop | 4 business hours | 2 business days |
| **P4 — Low** | Non-urgent accessory request, documentation feedback | 1 business day | 5 business days |

---

## 2. Standard Verification Procedure (Never Violate MFA Rules)

When helping an employee reset a password or recover a locked account:

1. Verify identity using employee ID + manager confirmation or live video check with corporate badge.
2. **NEVER ask the user to read out an MFA code, approve an unsolicited push notification, or share their password.**
3. Issue a **Temporary Access Pass (TAP)** valid for 1 hour directly through Entra ID if the user lost their phone.
4. Log the ticket ID and approver name inside the audit record.

---

## 3. Escalation Paths

- **Tier 1 (Service Desk):** Password resets, Company Portal installs, basic VPN/Wi-Fi triage, printer setup.
- **Tier 2 (Endpoint Engineering):** Laptop imaging, BitLocker/FileVault recovery, hardware replacement, persistent OS crashes.
- **Network Team:** Store firewall outages, VPN gateway failover (`vpn.novaretail.internal` / `vpn-backup.novaretail.internal`).
- **Security Operations (SOC):** Phishing clicks, lost/stolen laptops, suspicious MFA prompts, malware alerts — page SOC within **10 minutes**.

---

## 4. Lost or Stolen Device Procedure

1. Immediately notify `security@novaretail.com` and call the Urgent Hotline (`+1-800-555-0199`).
2. SOC revokes active Entra ID / GlobalProtect VPN sessions and triggers remote lock via Intune/Jamf.
3. Force password reset and rotate any API keys/tokens if the user is in Engineering.
4. File a police report for stolen devices and attach the report number to the P1/P2 ticket.
5. Coordinate a loaner laptop pickup from the nearest regional IT depot (target: within 24 hours).

---

## 5. Hardware Refresh & Replacement

- Standard laptop lifecycle: **36 months**.
- Broken screen, failing battery, or keyboard defect: submit **Hardware Replacement** with photos and asset tag (located on bottom cover).
- Approved accessories (dock, headset, mouse, charger) are stocked at regional IT hubs and shipped within 2 business days.

---

## 6. Onboarding & Offboarding Checklists

### New Hire Onboarding
- Manager submits onboarding ticket at least **5 business days** before start date.
- Provision Entra ID account, Microsoft 365 E3 license, GlobalProtect VPN access, and role-based software groups.
- Ship laptop configured via Autopilot/DEP 2 days prior to Day 1.

### Employee Offboarding
- **Planned:** Disable account at end of final shift, convert mailbox to shared (30 days), revoke VPN/MFA tokens, send prepaid return box.
- **Immediate:** SOC disables SSO and revokes all active sessions within **15 minutes** of HR ticket submission.

---

## 7. Known Internal vs. External Issue Guidance

- For internal systems (GlobalProtect VPN, NovaRetail SSO, POS, Company Portal), consult this runbook and the Company IT Handbook first.
- For **external vendor outages** (e.g., live Microsoft Teams outages, Azure incidents, Zoom downtime, Chrome zero-day patches), verify current vendor status advisories before escalating internally, and attach a clear external-source note in the ticket update.
