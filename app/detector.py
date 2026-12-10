from datetime import datetime, timezone
from difflib import SequenceMatcher
import hashlib
import re

LEFT_MAP = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "8": "b",
    "9": "g",
    "@": "a",
    "$": "s",
})

AFFIXES = (
    "official",
    "real",
    "verified",
    "backup",
    "clone",
    "the",
    "its",
    "iam",
    "alt",
    "hq",
)

DISPOSABLE_DOMAINS = (
    "mailinator.com",
    "tempmail.com",
    "10minutemail.com",
    "guerrillamail.com",
    "yopmail.com",
    "throwawaymail.email",
)


def fingerprint_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def normalize_handle(username: str) -> str:
    cleaned = username.lower().translate(LEFT_MAP)
    return re.sub(r"[^a-z0-9]", "", cleaned)


def extract_core_root(username: str) -> str:
    tokens = [
        t.translate(LEFT_MAP)
        for t in re.split(r"[^a-z0-9]", username.lower())
        if t
    ]
    filtered = [
        t for t in tokens
        if t not in AFFIXES and not t.isdigit()
    ]
    base = "".join(filtered) if filtered else "".join(tokens)
    return re.sub(r"\d+$", "", base)


def canonicalize_email(email: str) -> tuple[str, str, str]:
    lower = email.lower().strip()
    if "@" not in lower:
        return lower, lower, ""
    local, domain = lower.split("@", 1)
    local = local.split("+", 1)[0]
    if domain in ("gmail.com", "googlemail.com"):
        local = local.replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}", local, domain


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def analyze_account(
    username: str,
    email: str,
    password: str,
    client_ip: str,
    user_agent: str,
    existing_accounts: list,
) -> dict:
    now = datetime.now(timezone.utc)
    pw_hash = fingerprint_password(password)
    norm_user = normalize_handle(username)
    core_user = extract_core_root(username)
    canon_email, email_local, email_domain = canonicalize_email(email)

    best_lexical = 0
    best_email = 0
    best_cred = 0
    matched_id = None
    matched_user = None
    best_pair_score = 0
    reasons: list[str] = []

    same_ip_count = 0
    burst_count = 0
    same_ua_count = 0

    for acc in existing_accounts:
        pair_score = 0
        acc_norm = normalize_handle(acc.username)
        acc_core = extract_core_root(acc.username)

        raw_ratio = SequenceMatcher(None, norm_user, acc_norm).ratio()
        core_ratio = (
            SequenceMatcher(None, core_user, acc_core).ratio()
            if core_user and acc_core
            else 0.0
        )

        lex_score = 0
        if core_user and core_user == acc_core and norm_user != acc_norm:
            lex_score = 38
        elif max(raw_ratio, core_ratio) >= 0.85:
            lex_score = 34
        elif max(raw_ratio, core_ratio) >= 0.72:
            lex_score = 22
        elif (
            len(core_user) >= 4
            and len(acc_core) >= 4
            and (core_user in acc_core or acc_core in core_user)
        ):
            lex_score = 16

        if lex_score > best_lexical:
            best_lexical = lex_score
        pair_score += lex_score

        acc_canon, acc_local, _ = canonicalize_email(acc.email)
        em_score = 0
        if canon_email == acc_canon:
            em_score = 25
        elif email_local and email_local == acc_local:
            em_score = 14

        if em_score > best_email:
            best_email = em_score
        pair_score += em_score

        stored_fp = getattr(acc, "password_fingerprint", "") or ""
        cred_score = 0
        if (stored_fp and stored_fp == pw_hash) or acc.password == password:
            cred_score = 20
            best_cred = 20
        pair_score += cred_score

        if pair_score > best_pair_score:
            best_pair_score = pair_score
            matched_id = acc.id
            matched_user = acc.username

        if client_ip not in ("", "unknown") and acc.client_ip == client_ip:
            same_ip_count += 1
            created = _as_utc(acc.created_at)
            if created and (now - created).total_seconds() <= 300:
                burst_count += 1
            if matched_id is None:
                matched_id = acc.id
                matched_user = acc.username

        if (
            user_agent not in ("", "unknown")
            and acc.user_agent == user_agent
        ):
            same_ua_count += 1

    if email_domain in DISPOSABLE_DOMAINS:
        best_email = min(25, best_email + 12)
        reasons.append(f"Disposable email domain: ({email_domain})")

    if best_lexical >= 30 and matched_user:
        reasons.append(f"High handle/homoglyph minicry of '{matched_user}'")

    elif best_lexical >= 16 and matched_user:
        reasons.append(f"Partial token overlap with '{matched_user}'")

    if best_email >= 14 and matched_user:
        reasons.append(f"Identical email local-part to '{matched_user}'")

    if best_cred > 0 and matched_user:
        reasons.append(f"Exact password reuse detected with '{matched_user}'")

    telemetry_score = 0
    dampened = False
    identity_linked = (best_lexical >= 16 or best_email >= 14 or best_cred > 0)

    if burst_count > 0 and (identity_linked or burst_count >= 2):
        telemetry_score = 15
        reasons.append(
            f"Rapid signup burst ({burst_count} from same IP within 5m)"
        )
    elif same_ip_count > 0 and not identity_linked:
        telemetry_score = 8
        dampened = True
        reasons.append(
            "Shared IP dampened: distinct handle & credentials (likely Wi-Fi)"
        )
    elif same_ip_count > 0:
        telemetry_score = 12
        reasons.append("Originates from same client IP as existing account")

    if same_ua_count > 0 and identity_linked:
        telemetry_score = min(15, telemetry_score + 4)

    synergy = 0
    active_vectors = sum([
        best_lexical >= 20,
        best_email >= 14,
        best_cred > 0,
        (burst_count > 0 or (same_ip_count > 0 and identity_linked)),
    ])
    if active_vectors >= 2:
        synergy = 15
        reasons.append(
            f"Multi-signal convergence: ({active_vectors} independent vectors)"
        )

    total_score = min(
        100,
        best_lexical + best_email + best_cred + telemetry_score + synergy,
    )

    if total_score >= 75:
        verdict = "COORDINATED_CLONE"
    elif total_score >= 50:
        verdict = "IMPERSONATOR"
    elif total_score >= 25:
        verdict = "AMBIGUOUS"
    else:
        verdict = "AUTHENTIC"
        if not reasons:
            reasons.append("No lexical, credential, or velocity anomalies")

    return {
        "password_fingerprint": pw_hash,
        "verdict": verdict,
        "risk_score": total_score,
        "matched_username": matched_user if total_score >= 16 else None,
        "matched_account_id": matched_id if total_score >= 16 else None,
        "signals": {
            "lexical": best_lexical,
            "email": best_email,
            "credential": best_cred,
            "telemetry": telemetry_score,
            "synergy": synergy,
            "dampened": dampened,
            "reasons": reasons,
        },
    }
