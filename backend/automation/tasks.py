from datetime import datetime
from typing import Optional, Dict, List
from celery import shared_task
from django.utils import timezone
from .models import GmailAccount, Email, EmailEvent
from .gmail_api import list_message_ids, get_message_raw, parse_message, reply_to_email
from .ai import generate_summary_and_draft, _rules_for
from crm.hubspot_api import sync_outbound_to_hubspot


def _ms_to_aware_utc(ms: Optional[int | str]) -> Optional[datetime]:
    if not ms:
        return None
    try:
        ms_i = int(ms)
        dt = datetime.fromtimestamp(ms_i / 1000.0)
        return timezone.make_aware(dt, timezone.utc)
    except Exception:
        return None


@shared_task
def poll_gmail_inbox(max_per_account: int = 5, query: str = "in:inbox newer_than:2d") -> Dict[str, int]:
    stats = {"accounts": 0, "saved": 0, "drafted": 0, "sent": 0, "errors": 0}

    accounts = GmailAccount.objects.select_related("user").all()
    for acct in accounts:
        stats["accounts"] += 1
        user = acct.user
        try:
            ids: List[str] = list_message_ids(acct, query, max_results=max_per_account)
        except Exception as e:
            EmailEvent.objects.create(
                email=None,  
                type="error",
                payload={"account_user": user.email, "stage": "list_message_ids", "error": str(e)},
            )
            stats["errors"] += 1
            continue

        for mid in ids:
            try:
                raw = get_message_raw(acct, mid)
                parsed = parse_message(raw)

                provider_msg_id = raw.get("id")
                thread_id = parsed["thread_id"]
                received_at = _ms_to_aware_utc(parsed.get("internal_date"))

                email, created = Email.objects.get_or_create(
                    user=user,
                    provider_msg_id=provider_msg_id,
                    defaults={
                        "company": user.company,
                        "thread_id": thread_id,
                        "direction": "in",
                        "from_email": parsed["from_email"],
                        "to_emails": parsed["to_emails"],
                        "cc_emails": parsed["cc_emails"],
                        "bcc_emails": parsed["bcc_emails"],
                        "subject": parsed["subject"],
                        "snippet": parsed["snippet"],
                        "body": parsed["body"],
                        "headers": parsed["headers"],
                        "received_at": received_at,
                    },
                )

                if not created:
                    # Already processed earlier
                    continue

                EmailEvent.objects.create(email=email, type="received", payload={"query": query})
                stats["saved"] += 1

                # Draft using current user rules
                rules = _rules_for(user)
                draft = generate_summary_and_draft(email, rules)
                EmailEvent.objects.create(email=email, type="drafted", payload=draft)
                stats["drafted"] += 1

                # Auto-send if safe
                if rules.auto_send and not draft.get("escalate", False):
                    try:
                        subj = draft["reply_subject"]
                        body = draft["reply_body"]
                        res = reply_to_email(acct, email, subj, body)

                        # store outgoing copy
                        Email.objects.create(
                            company=user.company,
                            user=user,
                            provider_msg_id=res.get("id"),
                            thread_id=res.get("threadId") or email.thread_id,
                            direction="out",
                            from_email=acct.email,
                            to_emails=[email.from_email],
                            subject=subj,
                            snippet=body[:200],
                            body=body,
                            headers={},
                            sent_at=timezone.now(),
                        )
                        EmailEvent.objects.create(email=email, type="sent", payload={"message_id": res.get("id")})
                        stats["sent"] += 1

                        # CRM sync (contact upsert)
                        try:
                            contact_id = sync_outbound_to_hubspot(
                                user.company,
                                to_addr_display=email.from_email,
                                subject=subj,
                                body=body,
                                provider_msg_id=res.get("id") or "",
                            )
                            EmailEvent.objects.create(email=email, type="crm_synced", payload={"contact_id": contact_id})
                        except Exception as ce:
                            EmailEvent.objects.create(email=email, type="error", payload={"crm_sync_error": str(ce)})

                    except Exception as se:
                        EmailEvent.objects.create(email=email, type="error", payload={"send_error": str(se)})
                        stats["errors"] += 1

            except Exception as e:
                # parsing / DB / anything else for this message
                EmailEvent.objects.create(
                    email=None,
                    type="error",
                    payload={"account_user": user.email, "stage": "process_message", "msg_id": mid, "error": str(e)},
                )
                stats["errors"] += 1

    return stats
