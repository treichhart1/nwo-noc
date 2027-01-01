"""Versioned finite support documents. A model can reorder approved checks only."""

from app.core.config import settings
from app.services.rf_explanation import LocalOllamaProvider, explain

VERSION = "support-documents-v1"
DOCUMENTS = {
    "scope": "Are all your devices affected, or only one? You can request a person at any time.",
    "wired": "If safe and convenient, compare a device using your own router's Ethernet connection with Wi-Fi. Do not open outdoor equipment, change settings or disconnect medical/security equipment.",
    "lights": "What lights do you see on your own indoor router? Do not share passwords, payment details or equipment credentials.",
    "human": "A support team member can review this with you. Confirm below if you would like a trouble ticket.",
    "billing": "Billing questions require a staff member. This chat cannot view balances, change packages, charge payments or disconnect service.",
    "resolved": "Thank you. If the issue returns you can request human assistance. No account or network settings have been changed.",
}


def reply(message, snapshot, *, provider=None, ai_allowed=False):
    # Free-form customer text never enters a model or an evidence query.
    if message.topic == "Billing":
        return {
            "text": DOCUMENTS["billing"],
            "document": VERSION,
            "step": "billing",
            "ai_status": "disabled",
        }
    if snapshot.get('approved_announcement') and not message.human:
        return {'text':snapshot['approved_announcement']['text'],'document':'current-operator-approved-source','step':'known_outage','ai_status':'disabled'}
    if snapshot.get("known_outage") is True and not message.human:
        return {
            "text": "Verified monitoring evidence associates your selected service with a confirmed network incident. We have no approved restoration time. You may request human assistance; another ticket is not required merely to report the same incident.",
            "document": VERSION,
            "step": "known_outage",
            "ai_status": "not_requested",
        }
    if message.human or message.confirm_ticket:
        return {
            "text": DOCUMENTS["human"],
            "document": VERSION,
            "step": "human",
            "ai_status": "not_requested",
        }
    performance = snapshot.get('customer_performance') or {}
    if (message.topic in {'Slow speeds','Connection keeps dropping'}
        and message.answer in {'not_answered','all_devices'}
        and performance.get('evidence_status') == 'current'
        and performance.get('performance_review_recommended') is True):
        return {
            'text': 'Recent authorized performance evidence for your selected service suggests a performance issue that a support team member should review. This does not establish a confirmed cause or restoration time. You can request human assistance; no service or equipment settings have been changed.',
            'document': VERSION,
            'step': 'human',
            'ai_status': 'not_requested',
        }
    if message.topic == "Billing":
        key = "billing"
    elif message.answer == "resolved":
        key = "resolved"
    elif message.answer == "not_answered":
        key = "scope"
    elif message.answer in {"all_devices", "one_device"}:
        key = "wired"
    elif message.answer in {"wired_ok", "wired_affected"}:
        key = "lights"
    else:
        key = "human"
    status = "disabled"
    if ai_allowed and key in {"wired", "lights"}:
        evidence = {
            "rule": "support_guidance",
            "facts": [],
            "check_ids": ["wired", "lights"],
            "technician_checks": [
                {"id": k, "text": DOCUMENTS[k]} for k in ["wired", "lights"]
            ],
        }
        model = provider or LocalOllamaProvider(settings.customer_support_ai_model)
        result = explain(evidence, enabled=True, provider=model)
        status = result["status"]
        if status == "accepted":
            key = result["technician_checks"][0]["id"]
    text = DOCUMENTS[key]
    if snapshot.get("maintenance") is True:
        text = (
            "A recorded maintenance window affects your selected service. A staff member can confirm the approved details. "
            + text
        )
    if snapshot.get("evidence_status") != "fresh":
        text = (
            "Network evidence is stale or unavailable; this does not establish that your service is operational. "
            + text
        )
    return {"text": text, "document": VERSION, "step": key, "ai_status": status}
