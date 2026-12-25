"""First-line resolution knowledge base.

Each entry is a safe, first-line suggestion an analyst can review.
Steps never ask for a user's password and never bypass security controls.
"""

KNOWLEDGE_BASE = {
    "Password / Account": (
        "Verify the user's identity using the approved process, then guide them "
        "through the self-service password reset. Check account lockout status "
        "in Active Directory / Microsoft Entra ID and unlock only after identity "
        "verification. Never ask the user to share their password."
    ),
    "Microsoft 365": (
        "Confirm the affected app (Outlook, Teams, OneDrive, SharePoint), check "
        "the Microsoft 365 service health dashboard, verify the user's licence, "
        "and try Outlook on the web to isolate client vs. service issues."
    ),
    "Network": (
        "Check the access point / switch status, confirm scope (one user or "
        "whole area), test with a wired connection if possible, restart the "
        "access point if safe, and escalate to network support with the "
        "affected location."
    ),
    "Hardware": (
        "Record the asset tag and symptoms, check power/cables/peripherals, "
        "try a known-good spare if available, and book a repair or replacement "
        "under warranty if the fault is confirmed."
    ),
    "Software": (
        "Note the application name, version and exact error message. Restart "
        "the application, check for updates, clear the app cache if safe, and "
        "reinstall only from the approved software catalogue."
    ),
    "Security": (
        "Do not click suspicious links or open attachments. Isolate the device "
        "from the network if instructed by security policy, preserve the "
        "original email/message as evidence, and escalate to the security team "
        "immediately."
    ),
    "Access Request": (
        "Confirm the business need and line-manager approval, check the user "
        "should have access under least-privilege, then grant via the approved "
        "group in Active Directory / Microsoft Entra ID and record the change."
    ),
    "Other": (
        "Gather more detail from the user: what they were doing, exact error "
        "message, when it started, and who is affected. Then re-categorise or "
        "escalate to second line with those notes."
    ),
}
