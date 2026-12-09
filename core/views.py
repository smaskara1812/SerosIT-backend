import json

from django.db import transaction
from django.db.models import Q
from django.utils import timezone as dj_timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

import os

from django.conf import settings

from .media_uploads import IMAGE_EXTENSIONS, media_url, next_sequence, save_media_file
from .validation_helpers import EMAIL_MESSAGE, is_valid_email, phone_error, year_message
from . import audit as _audit
from . import audit_revert as _audit_revert
from .auth_backend import _fetch_mst_user
from . import jwt_auth, login_crypto, login_guard, mail_credentials
from .passwords import hash_password
from .models import (
    EmailLog,
    LoginAttempt,
    MailAlertToUser,
    SysAuditLog,
    SysMenu,
    MstUser,
    MstUserPassword,
    UserPermission,
    UserProfile,
    PermissionPreset,
)
from .permissions import IsAppAdmin, get_menu_registry, get_user_access, invalidate_user_access


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


class AuditedTokenObtainPairView(TokenObtainPairView):
    """Same JWT login as the stock simplejwt view, plus an audit trail
    entry — success or failure — since login/logout are otherwise invisible
    to the audit log entirely."""

    def get_serializer(self, *args, **kwargs):
        if getattr(self, "_plain", None) is not None:  # an encrypted sign-in: the decrypted form takes the place of the request body
            kwargs["data"] = self._plain
        return super().get_serializer(*args, **kwargs)

    def post(self, request, *args, **kwargs):
        self._plain, nonce = None, ""
        enc = request.data.get("enc")
        if enc is not None:
            # An encrypted sign-in (core/login_crypto.py): the password was never sent as text. Anything unreadable is counted against the
            # sender's address only (not against any account), so it cannot be used to lock someone out.
            try:
                plain = login_crypto.decrypt_login(enc)
                if not login_crypto.nonce_is_valid(plain["nonce"]):
                    raise login_crypto.LoginDecryptError("nonce")
            except login_crypto.LoginDecryptError:
                bad = login_guard.begin(request, "?" + login_guard.client_ip(request))
                request._seros_new_device = bad.row.device if bad.new_device else None
                if bad.blocked:
                    return Response({"detail": f"Too many sign-in attempts. Try again in {_wait_text(bad.retry_after)}.", "retry_after_seconds": bad.retry_after, "code": "login_throttled"}, status=429, headers={"Retry-After": str(bad.retry_after)})
                return Response({"detail": "The sign-in could not be read. Reload the page and try again.", "code": "login_unreadable"}, status=400)
            username, password, nonce = plain["username"].strip(), plain["password"], plain["nonce"]
            self._plain = {"username": username, "password": password}
        elif settings.LOGIN_REQUIRE_ENCRYPTED:
            return Response({"detail": "Sign-in must be encrypted. Reload the page and try again.", "code": "login_plaintext_refused"}, status=400)
        else:
            username = (request.data.get("username") or "").strip()
            password = request.data.get("password") or ""
        from . import downtime

        if downtime.active() is not None and not downtime.login_is_admin(username):  # Planned Downtime is on: only App Admins may sign in
            return Response(downtime.refusal(), status=503)
        # The throttle judges the attempt BEFORE the password is looked at (core/login_guard.py): too many wrong passwords means a wait, and the
        # answer says how long.
        attempt = login_guard.begin(request, username, nonce)
        if nonce and LoginAttempt.objects.filter(nonce=nonce).exclude(pk=attempt.row.pk).exists():
            # the one-time number was already used: a replayed request
            LoginAttempt.objects.filter(pk=attempt.row.pk).update(blocked=True)
            return Response({"detail": "The sign-in could not be read. Reload the page and try again.", "code": "login_unreadable"}, status=400)
        request._seros_new_device = attempt.row.device if attempt.new_device else None
        if attempt.blocked:
            if not login_guard.was_recently_refused(login_guard.username_key(username), attempt.row.ts):
                _audit.log_auth("login_throttled", username, request, extra={"reason": attempt.reason})
            wait = attempt.retry_after
            return Response(
                {"detail": f"Too many sign-in attempts. Try again in {_wait_text(wait)}.", "retry_after_seconds": wait, "code": "login_throttled"},
                status=429, headers={"Retry-After": str(wait)},
            )
        # Bad credentials raise AuthenticationFailed inside simplejwt's
        # serializer validation — that propagates straight past this method
        # (DRF's dispatch() catches it, not us), so the failure path has to
        # be logged from an except block, not by checking the response.
        try:
            response = super().post(request, *args, **kwargs)
        except Exception:
            attempt.failed()
            _audit.log_auth("login_failed", username, request)
            raise
        attempt.succeeded()
        _audit.log_auth("login", username, request)
        invalidate_user_access(username)  # every sign-in reads the rights fresh
        # Keep the password just used (encrypted, and only for as long as a session can last) so outgoing approval-notification mail can
        # authenticate to SMTP as this same user. Overwritten on every login, deleted at sign-out (core/mail_credentials.py).
        if password:
            try:
                uid = UserProfile.objects.get(user_login_id=username).user_id
                mail_credentials.store(uid, password)
            except UserProfile.DoesNotExist:
                pass
        return response


    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        device = getattr(request, "_seros_new_device", None)
        if device:  # an extra key for the throttle: a random id, not a person's identity
            response.set_cookie(login_guard.DEVICE_COOKIE, device, max_age=365 * 24 * 3600, httponly=True, samesite="Lax", secure=not settings.DEBUG)
        return response


def _wait_text(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m} min {s} s" if m and s else (f"{m} min" if m else f"{s} s")


@api_view(["GET"])
@permission_classes([AllowAny])
def login_key_api(request):
    """The public key and a one-time number the sign-in form encrypts with (core/login_crypto.py)."""
    resp = Response({"public_key": login_crypto.public_key_b64(), "nonce": login_crypto.issue_nonce(), "alg": "RSA-OAEP-256 + AES-256-GCM"})
    resp["Cache-Control"] = "no-store"
    return resp


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_api(request):
    _audit.log_auth("logout", request.user.username, request)
    if request.auth is not None:
        jwt_auth.revoke_access_token(request.auth)  # the access token stops working now, not in up to 15 minutes
    invalidate_user_access(request.user.username)
    try:
        uid = UserProfile.objects.get(user_login_id=request.user.username).user_id
        mail_credentials.clear(uid)
    except UserProfile.DoesNotExist:
        pass
    # Blacklist the refresh token this session is actually holding — the
    # access token expires on its own in 15 minutes, but without this the
    # refresh token (7-day lifetime) stayed valid after "Sign out" and
    # could still mint new access tokens with it, same as rotation's own
    # BLACKLIST_AFTER_ROTATION already does for every *other* refresh, just
    # never for the one still live in the browser at logout time.
    refresh = request.data.get("refresh")
    if refresh:
        try:
            RefreshToken(refresh).blacklist()
        except TokenError:
            pass
    return Response({"success": True})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    access = get_user_access(request)
    mst_user = _fetch_mst_user(request.user.username)
    display_name = (mst_user.user_name or "").strip() if mst_user else ""
    return Response(
        {
            "id": request.user.id,
            "username": request.user.username,
            "display_name": display_name or request.user.username,
            "is_app_admin": access["is_admin"],
            "idle_timeout_minutes": settings.IDLE_TIMEOUT_MINUTES,
            "perms": access["perms"],
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_api(request):
    """Landing-page data for the common dashboard. Deliberately open to any
    authenticated user regardless of their User Rights grid — same trust
    level as the login screen itself, so only non-sensitive, own-account
    data belongs here (never a shared business figure)."""
    last_login = (
        SysAuditLog.objects.filter(username=request.user.username, action="login")
        .order_by("-ts")
        .values_list("ts", flat=True)
        .first()
    )
    return Response(
        {
            "server_time": dj_timezone.now().isoformat(),
            "last_login": last_login.isoformat() if last_login else None,
        }
    )


# ── User Rights ─────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_users_api(request):
    """Paginated, searchable list of Mst_User rows for the user picker."""
    q = request.GET.get("q", "").strip()
    admin_only = request.GET.get("admin_only") == "1"
    active_filter = request.GET.get("active", "")
    page = max(int(request.GET.get("page", 1)), 1)
    limit = 50

    admin_ids = set(
        UserProfile.objects.filter(is_app_admin=True).values_list("user_id", flat=True)
    )

    base_qs = MstUser.objects.all()
    if q:
        base_qs = base_qs.filter(Q(user_name__icontains=q) | Q(user_login_id__icontains=q))

    # Tab counts reflect the search text but not the tab selection itself,
    # so switching tabs doesn't make the other counts jump around.
    active_count = base_qs.filter(user_active="Y").count()
    inactive_count = base_qs.exclude(user_active="Y").count()
    admin_count_in_search = base_qs.filter(user_id__in=admin_ids).count() if admin_ids else 0

    qs = base_qs
    if admin_only:
        qs = qs.filter(user_id__in=admin_ids) if admin_ids else qs.none()
    if active_filter == "1":
        qs = qs.filter(user_active="Y")
    elif active_filter == "0":
        qs = qs.exclude(user_active="Y")

    total = qs.count()

    rows = qs.order_by("user_name")[(page - 1) * limit : page * limit]
    users = [
        {
            "user_id": r.user_id,
            "login_id": r.user_login_id,
            "name": r.user_name or r.user_login_id,
            "email": r.user_email or "",
            "active": r.user_active == "Y",
            "is_app_admin": r.user_id in admin_ids,
        }
        for r in rows
    ]
    return Response(
        {
            "users": users,
            "page": page,
            "total": total,
            "active_count": active_count,
            "inactive_count": inactive_count,
            "admin_count": admin_count_in_search,
            "has_more": page * limit < total,
        }
    )


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_user_perms_api(request, user_id):
    try:
        profile = UserProfile.objects.get(user_id=user_id)
        is_admin = profile.is_app_admin
    except UserProfile.DoesNotExist:
        is_admin = False

    perm_rows = {p.menu_key: p for p in UserPermission.objects.filter(user_id=user_id)}

    menus = []
    for key, meta in get_menu_registry().items():
        row = perm_rows.get(key)
        menus.append(
            {
                "key": key,
                "label": meta["label"],
                "group": meta["group"],
                "actions": meta["actions"],
                "perms": {
                    "view": row.can_view if row else False,
                    "add": row.can_add if row else False,
                    "edit": row.can_edit if row else False,
                    "delete": row.can_delete if row else False,
                    "export": row.can_export if row else False,
                },
            }
        )

    return Response({"is_app_admin": is_admin, "menus": menus})


def _perm_summary(user_id):
    return {
        up.menu_key: ",".join(
            a for a in ("view", "add", "edit", "delete", "export") if getattr(up, f"can_{a}")
        )
        or "—"
        for up in UserPermission.objects.filter(user_id=user_id)
    }


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_user_perms_save_api(request, user_id):
    data = request.data
    is_admin = bool(data.get("is_app_admin", False))
    login_id = data.get("login_id", "")

    profile, _ = UserProfile.objects.get_or_create(
        user_id=user_id, defaults={"user_login_id": login_id}
    )
    old_admin = profile.is_app_admin

    if login_id and profile.user_login_id != login_id:
        profile.user_login_id = login_id
    profile.is_app_admin = is_admin
    profile.save()

    # One read, then one bulk write of only the rows that changed (a row per page was written one by one before: ~200 round trips, slow on a remote database).
    menus = data.get("menus", {})
    granted_by = request.user.username
    valid_keys = set(get_menu_registry().keys())
    flags = ("view", "add", "edit", "delete", "export")
    summary = lambda row: ",".join(a for a in flags if getattr(row, f"can_{a}")) or "—"
    existing = {r.menu_key: r for r in UserPermission.objects.filter(user_id=user_id)}
    changes, to_update, to_create = {}, [], []
    for key in valid_keys:
        if key not in menus:
            continue
        want = {f"can_{a}": bool(menus[key].get(a)) for a in flags}
        row = existing.get(key)
        if row is None:
            if not any(want.values()):
                continue  # nothing to grant and no row: same as a row with no rights
            row = UserPermission(user_id=user_id, menu_key=key, granted_by=granted_by, **want)
            to_create.append(row)
            changes[key] = {"old": "—", "new": summary(row)}
        elif any(getattr(row, k) != v for k, v in want.items()):
            old = summary(row)
            for k, v in want.items():
                setattr(row, k, v)
            row.granted_by = granted_by
            to_update.append(row)
            changes[key] = {"old": old, "new": summary(row)}
    with transaction.atomic():
        if to_create:
            UserPermission.objects.bulk_create(to_create, batch_size=200)
        if to_update:
            UserPermission.objects.bulk_update(to_update, [f"can_{a}" for a in flags] + ["granted_by", "updated_at"], batch_size=200)

    invalidate_user_access(profile.user_login_id)  # after the rows are written
    if old_admin != is_admin:
        changes["is_app_admin"] = {"old": old_admin, "new": is_admin}

    _audit.record_action(
        request,
        "permission_change",
        "admin.user_rights",
        user_id,
        login_id or profile.user_login_id,
        changes or None,
        target=("mst_user", str(user_id)),
    )

    return Response({"success": True})


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_user_admin_toggle_api(request, user_id):
    login_id = request.data.get("login_id", "")
    profile, _ = UserProfile.objects.get_or_create(
        user_id=user_id, defaults={"user_login_id": login_id}
    )
    was_admin = profile.is_app_admin
    profile.is_app_admin = not profile.is_app_admin
    profile.save()
    invalidate_user_access(profile.user_login_id)
    _audit.record_action(
        request,
        "permission_change",
        "admin.user_rights",
        user_id,
        profile.user_login_id,
        {"is_app_admin": {"old": was_admin, "new": profile.is_app_admin}},
        target=("mst_user", str(user_id)),
    )
    return Response({"is_app_admin": profile.is_app_admin})


# ── Permission presets ───────────────────────────────────────────────────────
# Named, reusable checkbox selections for the User Rights grid — save one
# from whatever's currently checked (e.g. "Req Master View Only"), then
# apply it to any other user with one click. Applying only pre-fills that
# user's grid client-side; the real Save still has to be clicked.

@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_permission_presets_api(request):
    presets = PermissionPreset.objects.all()
    return Response(
        [
            {
                "id": p.preset_id,
                "name": p.name,
                "description": p.description or "",
                "menus": json.loads(p.menus_json),
            }
            for p in presets
        ]
    )


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_permission_preset_create_api(request):
    name = (request.data.get("name") or "").strip()
    description = (request.data.get("description") or "").strip()
    menus = request.data.get("menus") or {}

    if not name:
        return Response({"error": "Name is required"}, status=400)
    if PermissionPreset.objects.filter(name=name).exists():
        return Response({"error": "A preset with this name already exists"}, status=400)

    valid_keys = set(get_menu_registry().keys())
    cleaned = {}
    for key, p in menus.items():
        if key not in valid_keys:
            continue
        flags = {a: bool(p.get(a)) for a in ("view", "add", "edit", "delete", "export")}
        if any(flags.values()):
            cleaned[key] = flags
    if not cleaned:
        return Response({"error": "Select at least one permission before saving a preset"}, status=400)

    try:
        creator_id = UserProfile.objects.get(user_login_id=request.user.username).user_id
    except UserProfile.DoesNotExist:
        creator_id = None

    preset = PermissionPreset.objects.create(
        name=name,
        description=description or None,
        menus_json=json.dumps(cleaned),
        created_by_user_id=creator_id,
    )
    _audit.record_action(
        request,
        "create",
        "admin.permission_presets",
        preset.preset_id,
        name,
        {
            "name": {"old": None, "new": name},
            "description": {"old": None, "new": description or None},
            "menu_count": {"old": None, "new": len(cleaned)},
            "menus": {"old": None, "new": cleaned},  # which pages and which actions the preset grants
        },
        target=preset,
    )
    return Response({"id": preset.preset_id, "name": preset.name}, status=201)


@api_view(["DELETE"])
@permission_classes([IsAppAdmin])
def admin_permission_preset_delete_api(request, preset_id):
    try:
        preset = PermissionPreset.objects.get(preset_id=preset_id)
    except PermissionPreset.DoesNotExist:
        return Response(status=204)
    name = preset.name
    before = {
        "name": name,
        "description": preset.description,
        "menus": json.loads(preset.menus_json),  # what the preset granted, so the entry says what was removed
    }
    table = preset._meta.db_table
    preset.delete()
    _audit.record_action(
        request, "delete", "admin.permission_presets", preset_id, name,
        {k: {"old": v, "new": None} for k, v in before.items()}, target=(table, preset_id),
    )
    return Response(status=204)


# ── Audit Trail ──────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_audit_facets_api(request):
    base = SysAuditLog.objects.order_by()
    actions = sorted(set(base.values_list("action", flat=True)))
    users = sorted({u for u in base.values_list("username", flat=True) if u})
    seen = {}
    for key, label in base.values_list("entity", "entity_label"):
        if key not in seen:
            seen[key] = label or key
    entities = sorted(({"key": k, "label": v} for k, v in seen.items()), key=lambda x: x["label"])
    return Response(
        {"actions": actions, "users": users, "entities": entities, "revertible": _audit_revert.revertible_entities()}
    )


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_audit_list_api(request):
    qs = SysAuditLog.objects.all()
    action = request.GET.get("action", "").strip()
    entity = request.GET.get("entity", "").strip()
    user = request.GET.get("user", "").strip()
    q = request.GET.get("q", "").strip()
    dfrom = request.GET.get("from", "").strip()
    dto = request.GET.get("to", "").strip()
    kind = request.GET.get("kind", "").strip()
    if kind in ("change", "event"):
        qs = qs.filter(kind=kind)
    if action:
        qs = qs.filter(action=action)
    if entity:
        qs = qs.filter(entity=entity)
    if user:
        qs = qs.filter(username=user)
    if q:
        qs = qs.filter(
            Q(record_label__icontains=q) | Q(username__icontains=q) | Q(entity_label__icontains=q)
        )
    if dfrom:
        qs = qs.filter(ts__date__gte=dfrom)
    if dto:
        qs = qs.filter(ts__date__lte=dto)

    total = qs.count()
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    size = 30
    rows = list(
        qs.order_by("-ts")[(page - 1) * size : page * size].values(
            "id",
            "ts",
            "user_id",
            "username",
            "action",
            "entity",
            "entity_label",
            "record_id",
            "record_label",
            "changes",
            "ip",
            "target_table",
            "target_pk",
            "reverted_of",
            "note",
            "kind",
            "source",
        )
    )
    for r in rows:
        r["ts"] = r["ts"].strftime("%Y-%m-%d %H:%M:%S") if r["ts"] else ""
        # Offer History where there is a record to show it for and the page supports revert.
        r["has_history"] = bool(
            (r["target_pk"] or r["record_id"])
            and r["kind"] == "change"
            and _audit_revert.can_show_history(r["entity"], r["target_table"])
        )
    return Response(
        {
            "results": rows,
            "total": total,
            "page": page,
            "page_size": size,
            "pages": (total + size - 1) // size,
        }
    )


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_audit_history_api(request):
    """Every logged change of one record, oldest first, with before/after for each."""
    entity = request.GET.get("entity", "").strip()
    record_id = request.GET.get("record_id", "").strip()
    table = request.GET.get("table", "").strip()
    if not entity or not record_id:
        return Response({"error": "entity and record_id are required."}, status=400)
    try:
        return Response(_audit_revert.history(entity, record_id, table))
    except _audit_revert.RevertRefused as exc:
        return Response({"error": str(exc)}, status=400)


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_audit_revert_preview_api(request, entry_id):
    """What restoring to before/after this entry would change, with a plain reason if it can't be done."""
    mode = request.data.get("mode", "after")
    return Response(_audit_revert.preview(entry_id, mode, request))


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_audit_revert_api(request, entry_id):
    mode = request.data.get("mode", "after")
    reason = str(request.data.get("reason", "") or "").strip()[:255]
    try:
        result = _audit_revert.apply(request, entry_id, mode, reason)
    except _audit_revert.RevertRefused as exc:
        return Response({"ok": False, "error": str(exc)}, status=400)
    return Response({"ok": True, **result})


def _history_settings_rows():
    from .models import SysMenu

    supported = set(_audit_revert.supported_entities())
    rows = (
        SysMenu.objects.filter(is_active=True)
        .filter(Q(menu_key__in=supported) | Q(add_available=True) | Q(edit_available=True) | Q(delete_available=True))
        .order_by("group_order", "menu_order", "menu_label")
    )
    return [
        {
            "menu_key": r.menu_key,
            "label": r.menu_label,
            "group": r.menu_group,
            "group_order": r.group_order,
            "supported": r.menu_key in supported,
            "enabled": bool(r.history_enabled and r.menu_key in supported),
        }
        for r in rows
    ]


@api_view(["GET", "PUT"])
@permission_classes([IsAppAdmin])
def admin_history_settings_api(request):
    """Which pages have History and revert switched on. One setting for the whole system (it lives on
    the page's sys_menu row). GET lists the pages; PUT {menu_keys: [...], enabled: true|false} changes
    them. Only pages the code supports can be switched on."""
    from .models import SysMenu

    if request.method == "PUT":
        keys = request.data.get("menu_keys") or []
        enabled = request.data.get("enabled")
        if not isinstance(keys, list) or not keys or not isinstance(enabled, bool):
            return Response({"error": "menu_keys (a list) and enabled (true or false) are required."}, status=400)
        supported = set(_audit_revert.supported_entities())
        unsupported = [k for k in keys if k not in supported]
        if unsupported:
            return Response(
                {"error": "History and revert are not supported yet for: " + ", ".join(unsupported)}, status=400
            )
        with transaction.atomic():
            for row in SysMenu.objects.filter(menu_key__in=keys):
                if row.history_enabled == enabled:
                    continue
                row.history_enabled = enabled
                row.save(update_fields=["history_enabled", "mod_dt"])
                _audit.record_action(
                    request, "history_setting", "admin.history_settings", row.menu_key, row.menu_label,
                    {"history_enabled": {"old": not enabled, "new": enabled}},
                )
        _audit_revert.invalidate_enabled()
    return Response({"pages": _history_settings_rows()})


# ── Email Log ─────────────────────────────────────────────────────────────
# Every outgoing email this app attempts (core/mailer.py writes one row per
# attempt, success or failure) — same read-only admin-list shape as Audit
# Trail above, not a DRF router viewset, since nothing here is ever created
# or edited through the API itself.

def _prettify_trigger_code(code):
    # "drilling_report.finalize" -> "Drilling Report — Finalize". Generic on
    # purpose — works for whatever dotted-namespace code a future feature
    # (another approval code, an auto-alert, a custom alert...) picks,
    # without this needing to know about it up front.
    return " — ".join(part.replace("_", " ").title() for part in code.split("."))


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_email_log_facets_api(request):
    users = sorted(
        {
            u
            for u in MstUser.objects.filter(user_id__in=EmailLog.objects.values_list("sent_by_user_id", flat=True))
            .values_list("user_login_id", flat=True)
            if u
        }
    )
    # trigger_code is the stable filter facet (e.g. "drilling_report.finalize")
    # — trigger itself is a per-record human label (e.g. "Drilling Report
    # #7821 Finalize") and would give one facet entry per record, not per
    # kind of event.
    trigger_codes = sorted({t for t in EmailLog.objects.values_list("trigger_code", flat=True) if t})
    triggers = [{"value": t, "label": _prettify_trigger_code(t)} for t in trigger_codes]
    return Response({"users": users, "triggers": triggers})


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_email_log_list_api(request):
    qs = EmailLog.objects.all()
    status_filter = request.GET.get("status", "").strip()
    trigger = request.GET.get("trigger", "").strip()
    q = request.GET.get("q", "").strip()
    one = request.GET.get("id", "").strip()  # one email by its id (the Scheduled Mails page links here)
    if one.isdigit():
        qs = qs.filter(email_log_id=int(one))
    dfrom = request.GET.get("from", "").strip()
    dto = request.GET.get("to", "").strip()
    if status_filter == "success":
        qs = qs.filter(success=True)
    elif status_filter == "failed":
        qs = qs.filter(success=False)
    if trigger:
        qs = qs.filter(trigger_code=trigger)
    if q:
        qs = qs.filter(Q(subject__icontains=q) | Q(recipients__icontains=q) | Q(from_address__icontains=q) | Q(trigger__icontains=q))
    if dfrom:
        qs = qs.filter(sent_dt__date__gte=dfrom)
    if dto:
        qs = qs.filter(sent_dt__date__lte=dto)

    total = qs.count()
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    size = 30
    rows = list(
        qs.order_by("-sent_dt")[(page - 1) * size : page * size].values(
            "email_log_id",
            "subject",
            "recipients",
            "from_address",
            "trigger",
            "success",
            "used_fallback",
            "error",
            "attachment_names",
            "sent_by_user_id",
            "sent_dt",
        )
    )
    sender_ids = {r["sent_by_user_id"] for r in rows if r["sent_by_user_id"]}
    sender_names = dict(MstUser.objects.filter(user_id__in=sender_ids).values_list("user_id", "user_login_id"))
    for r in rows:
        r["sent_dt"] = r["sent_dt"].strftime("%Y-%m-%d %H:%M:%S") if r["sent_dt"] else ""
        r["sent_by"] = sender_names.get(r["sent_by_user_id"], "") or "System"
    return Response(
        {
            "results": rows,
            "total": total,
            "page": page,
            "page_size": size,
            "pages": (total + size - 1) // size,
        }
    )


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_email_log_body_api(request, pk):
    """The body of one logged email. The list leaves it out (a page of 30 mails with their HTML and pictures was close to 700 KB); the page asks for it when a row is opened."""
    body = EmailLog.objects.filter(pk=pk).values_list("body", flat=True).first()
    if body is None:
        return Response({"detail": "That email is no longer in the log."}, status=404)
    return Response({"body": body})


# ── User Management ──────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_user_management_list_api(request):
    q = request.GET.get("q", "").strip()
    page = max(int(request.GET.get("page", 1)), 1)
    local_only = request.GET.get("local_only") == "1"
    active_filter = request.GET.get("active", "")
    limit = 50

    all_local_ids = set(MstUserPassword.objects.values_list("user_id", flat=True))

    base_qs = MstUser.objects.all()
    if q:
        base_qs = base_qs.filter(Q(user_name__icontains=q) | Q(user_login_id__icontains=q))

    active_count = base_qs.filter(user_active="Y").count()
    inactive_count = base_qs.exclude(user_active="Y").count()
    local_count_in_search = base_qs.filter(user_id__in=all_local_ids).count() if all_local_ids else 0

    qs = base_qs
    if local_only:
        qs = qs.filter(user_id__in=all_local_ids) if all_local_ids else qs.none()
    if active_filter == "1":
        qs = qs.filter(user_active="Y")
    elif active_filter == "0":
        qs = qs.exclude(user_active="Y")

    total = qs.count()

    rows = qs.order_by("user_name")[(page - 1) * limit : page * limit]
    users = [
        {
            "user_id": r.user_id,
            "login_id": r.user_login_id,
            "name": r.user_name or r.user_login_id,
            "email": r.user_email or "",
            "active": r.user_active == "Y",
            "auth_type": "local" if r.user_id in all_local_ids else "ad",
        }
        for r in rows
    ]
    return Response(
        {
            "users": users,
            "page": page,
            "total": total,
            "active_count": active_count,
            "inactive_count": inactive_count,
            "local_count": local_count_in_search,
            "has_more": page * limit < total,
        }
    )


PERSON_FIELDS = ("first_name", "middle_name", "last_name", "date_of_birth", "mobile_no", "company_id", "work_designation_id")


def _person_details(u, request):
    """The person columns on a user (moved here from the legacy employee table) plus a link to the profile picture, when its file exists."""
    def _d(v):
        return v.strftime("%Y-%m-%d") if v else ""

    path = (u.profile_picture_path or "").lstrip("/")
    has_file = bool(path) and os.path.isfile(os.path.join(str(settings.MEDIA_ROOT), path))
    return {
        "first_name": u.first_name or "",
        "middle_name": u.middle_name or "",
        "last_name": u.last_name or "",
        "date_of_birth": _d(u.date_of_birth),
        "mobile_no": u.mobile_no or "",
        "company_id": u.company_id,
        "company_name": u.company.company_name if u.company_id else "",
        "work_designation_id": u.work_designation_id,
        "work_designation_name": u.work_designation.working_designation if u.work_designation_id else "",
        "photo_url": media_url(request, path) if has_file else None,
    }


def _clean_person(data, u=None):
    """The person details sent with a user (new or existing), cleaned and checked. Returns (values to set, error text). Only the fields
    that were sent are returned; a value is judged when new or changed, so an old user can still be saved."""
    from .models import MstCompany, MstWorkingDesignation

    person = {}
    for f in PERSON_FIELDS:
        if f in data:
            v = data.get(f)
            person[f] = (v.strip() if isinstance(v, str) else v) or None
    for f, limit in (("first_name", 26), ("middle_name", 20), ("last_name", 35)):
        if person.get(f) and len(person[f]) > limit:
            return None, f"{f.replace('_', ' ').capitalize()} can be at most {limit} characters."
    if person.get("date_of_birth") and person["date_of_birth"] != str(getattr(u, "date_of_birth", "") or "")[:10] and year_message(person["date_of_birth"]):
        return None, year_message(person["date_of_birth"])
    if person.get("mobile_no") and person["mobile_no"] != (getattr(u, "mobile_no", "") or "") and phone_error(person["mobile_no"]):
        return None, phone_error(person["mobile_no"])
    for f, model, label in (("company_id", MstCompany, "company"), ("work_designation_id", MstWorkingDesignation, "working designation")):
        if person.get(f) is not None:
            try:
                person[f] = int(person[f])
            except (TypeError, ValueError):
                return None, f"Choose a valid {label}."
            if person[f] != getattr(u, f, None) and not model.objects.filter(pk=person[f]).exists():
                return None, f"Choose a valid {label}."
    return person, None


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_user_management_designations_api(request):
    """The working designations to pick from on the user form (active ones, plus none else)."""
    from .models import MstWorkingDesignation

    rows = MstWorkingDesignation.objects.order_by("working_designation").values("working_designation_id", "working_designation", "working_designation_active")
    return Response([{"id": r["working_designation_id"], "name": r["working_designation"], "active": r["working_designation_active"] == "Y"} for r in rows])


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_user_management_get_api(request, user_id):
    try:
        u = MstUser.objects.select_related("department", "company", "work_designation").get(user_id=user_id)
    except MstUser.DoesNotExist:
        return Response({"error": "User not found"}, status=404)

    has_local = MstUserPassword.objects.filter(user_id=user_id).exists()

    def _dt(v):
        return v.strftime("%Y-%m-%d") if v else ""

    return Response(
        {
            "user_id": u.user_id,
            "login_id": u.user_login_id or "",
            "name": u.user_name or u.user_login_id or "",
            "email": u.user_email or "",
            "active": u.user_active == "Y",
            "user_type": u.user_type_id or "",
            "dept_id": u.department_id,
            "dept_name": u.department.dept_dispname if u.department_id else "",
            "user_from": _dt(u.user_from),
            "user_to": _dt(u.user_to),
            "emp_id": u.emp_id,
            "nonemp_id": u.nonemp_id,
            **_person_details(u, request),
            "created_at": _dt(u.cr_dt),
            "modified_at": _dt(u.mod_dt),
            "auth_type": "local" if has_local else "ad",
        }
    )


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_user_management_update_api(request, user_id):
    data = request.data
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip()
    dept_id = data.get("dept_id") or None
    user_type = (data.get("user_type") or "").strip().upper() or None
    user_from = (data.get("user_from") or "").strip() or None
    user_to = (data.get("user_to") or "").strip() or None

    if not name:
        return Response({"error": "Name is required"}, status=400)
    if user_type and user_type not in ("E", "N"):
        return Response({"error": "User type must be E or N"}, status=400)

    try:
        u = MstUser.objects.get(user_id=user_id)
    except MstUser.DoesNotExist:
        return Response({"error": "User not found"}, status=404)

    # One convention: the Active flag is the truth. An active user may carry a leaving date only in the future (or today): a planned leaver, switched
    # to Inactive by the scheduler once that last day has passed (core/user_expiry.py). A date already past means "Make inactive" instead.
    if user_to and u.user_active == "Y" and user_to != str(u.user_to or "")[:10] and user_to < str(dj_timezone.now().date()):
        return Response({"error": "That date has already passed. To end this user's access now, use Make inactive; for a planned leaving date, choose today or a later day."}, status=400)

    # An email must be a real address and a date's year a sensible one, judged when new or changed so an old user stays editable.
    if email and email != (u.user_email or "") and not is_valid_email(email):
        return Response({"error": EMAIL_MESSAGE}, status=400)
    for text, was in ((user_from, u.user_from), (user_to, u.user_to)):
        if text and text != str(was or "")[:10] and year_message(text):
            return Response({"error": year_message(text)}, status=400)

    # Person details (optional: only the ones sent are touched).
    person, problem = _clean_person(data, u)
    if problem:
        return Response({"error": problem}, status=400)

    # Changing the email: alert recipients that are this user and still carry the old email can follow it. The person decides.
    new_email = email or None
    sync_rows = MailAlertToUser.objects.none()
    if (u.user_email or "") != (new_email or "") and u.user_email:
        sync_rows = MailAlertToUser.objects.filter(user_id=u.user_id, email_addr__iexact=u.user_email)
    choice = (data.get("alert_email_sync") or "").strip()
    if sync_rows.exists() and choice not in ("all", "user_only"):
        return Response(
            {"needs_choice": "alert_email", "alert_rows": sync_rows.count(), "old_email": u.user_email, "new_email": new_email,
             "error": "This email is also used on alert recipients."},
            status=409,
        )

    try:
        mod_user_id = UserProfile.objects.get(user_login_id=request.user.username).user_id
    except UserProfile.DoesNotExist:
        mod_user_id = None

    before = {
        "user_name": u.user_name,
        "user_email": u.user_email,
        "department_id": u.department_id,
        "user_type_id": u.user_type_id,
        "user_from": str(u.user_from) if u.user_from else None,
        "user_to": str(u.user_to) if u.user_to else None,
        **{f: (str(getattr(u, f)) if getattr(u, f) is not None else None) for f in PERSON_FIELDS},
    }

    u.user_name = name
    u.user_email = email or None
    u.department_id = dept_id
    u.user_type_id = user_type
    u.user_from = user_from or u.user_from
    u.user_to = user_to
    for f, v in person.items():
        setattr(u, f, v)
    u.mod_user_id = mod_user_id
    u.save()
    synced = 0
    if choice == "all" and sync_rows.exists() and new_email:
        synced = sync_rows.update(email_addr=new_email, mod_user_id=mod_user_id, mod_dt=dj_timezone.now())

    after = {
        "user_name": u.user_name,
        "user_email": u.user_email,
        "department_id": u.department_id,
        "user_type_id": u.user_type_id,
        "user_from": str(u.user_from) if u.user_from else None,
        "user_to": str(u.user_to) if u.user_to else None,
        **{f: (str(getattr(u, f)) if getattr(u, f) is not None else None) for f in PERSON_FIELDS},
    }
    changes = {k: {"old": before[k], "new": after[k]} for k in before if before[k] != after[k]}
    _audit.record_action(
        request, "update", "admin.user_management", u.user_id, u.user_login_id, changes or None, target=u
    )

    return Response({"success": True, "alert_rows_updated": synced})


@api_view(["POST", "DELETE"])
@permission_classes([IsAppAdmin])
def admin_user_management_photo_api(request, user_id):
    """POST a picture to set the user's profile picture (saved as mst_employee_images/<user id>_<n>.<ext>); DELETE clears it. Nothing is
    ever deleted from disk: the old file stays and the history log records the old and the new name."""
    try:
        u = MstUser.objects.select_related("company").get(user_id=user_id)
    except MstUser.DoesNotExist:
        return Response({"error": "User not found"}, status=404)
    old = u.profile_picture_path or ""
    if request.method == "DELETE":
        new = None
    else:
        f = request.FILES.get("file")
        if not f:
            return Response({"error": "file is required"}, status=400)
        seq = next_sequence("mst_employee_images", u.user_id)
        new, error = save_media_file(f, "mst_employee_images", f"{u.user_id}_{seq}", allowed_extensions=IMAGE_EXTENSIONS, max_size_mb=5)
        if error:
            return Response({"error": error}, status=400)
    try:
        mod_user_id = UserProfile.objects.get(user_login_id=request.user.username).user_id
    except UserProfile.DoesNotExist:
        mod_user_id = None
    u.profile_picture_path = new
    u.mod_user_id, u.mod_dt = mod_user_id, dj_timezone.now()
    u.save(update_fields=["profile_picture_path", "mod_user_id", "mod_dt"])
    _audit.record_action(
        request, "update", "admin.user_management", u.user_id, u.user_login_id,
        {"profile_picture_path": {"old": old or None, "new": new}}, target=u,
    )
    return Response(_person_details(u, request))


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_user_management_create_api(request):
    data = request.data
    login_id = (data.get("login_id") or "").strip()
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip()
    password = (data.get("password") or "").strip()
    user_type = (data.get("user_type") or "E").strip().upper()
    dept_id = data.get("dept_id") or None
    user_from = data.get("user_from") or None
    user_to = data.get("user_to") or None

    if not login_id or not name:
        return Response({"error": "login_id and name are required"}, status=400)
    if user_to:
        return Response({"error": "A new user is active, so there is no leaving date. Make them Inactive later to set one."}, status=400)
    if user_type not in ("E", "N"):
        user_type = "E"

    if MstUser.objects.filter(user_login_id__iexact=login_id).exists():
        return Response({"error": "Login ID already exists"}, status=400)
    if email and not is_valid_email(email):
        return Response({"error": EMAIL_MESSAGE}, status=400)
    if year_message(user_from) or year_message(user_to):
        return Response({"error": year_message(user_from) or year_message(user_to)}, status=400)
    person, problem = _clean_person(data)
    if problem:
        return Response({"error": problem}, status=400)

    try:
        cr_user_id = UserProfile.objects.get(user_login_id=request.user.username).user_id
    except UserProfile.DoesNotExist:
        cr_user_id = 1

    from django.utils import timezone

    u = MstUser.objects.create(
        user_login_id=login_id,
        user_name=name,
        user_email=email or None,
        user_active="Y",
        user_type_id=user_type,
        department_id=dept_id,
        user_from=user_from or timezone.now().date(),
        user_to=user_to,
        cr_user_id=cr_user_id,
        cr_dt=timezone.now(),
        **person,
    )

    if password:
        MstUserPassword.objects.create(user=u, password_hash=hash_password(password))

    changes = {
        k: {"old": None, "new": v}
        for k, v in {
            "user_login_id": login_id,
            "user_name": name,
            "user_email": email or None,
            "user_type_id": user_type,
            "department_id": dept_id,
            **person,
        }.items()
        if v not in (None, "")
    }
    if password:
        changes["local_password"] = {"old": None, "new": True}  # that one was set, never what it is
    _audit.record_action(request, "create", "admin.user_management", u.user_id, u.user_login_id, changes, target=u)

    return Response({"success": True, "user_id": u.user_id})


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_user_management_set_password_api(request, user_id):
    password = (request.data.get("password") or "").strip()
    if not password:
        return Response({"error": "password is required"}, status=400)

    try:
        u = MstUser.objects.get(user_id=user_id)
    except MstUser.DoesNotExist:
        return Response({"error": "User not found"}, status=404)

    MstUserPassword.objects.update_or_create(
        user=u, defaults={"password_hash": hash_password(password)}
    )
    _audit.record_action(
        request, "password_change", "admin.user_management", u.user_id, u.user_login_id,
        {"local_password": {"old": None, "new": "changed"}}, target=u,
    )
    return Response({"success": True, "auth_type": "local"})


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_user_management_remove_password_api(request, user_id):
    try:
        u = MstUser.objects.get(user_id=user_id)
    except MstUser.DoesNotExist:
        return Response({"error": "User not found"}, status=404)
    MstUserPassword.objects.filter(user_id=user_id).delete()
    _audit.record_action(
        request, "password_change", "admin.user_management", u.user_id, u.user_login_id,
        {"local_password": {"old": "set", "new": None}}, target=u,
    )
    return Response({"success": True, "auth_type": "ad"})


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_user_management_toggle_active_api(request, user_id):
    try:
        u = MstUser.objects.get(user_id=user_id)
    except MstUser.DoesNotExist:
        return Response({"error": "User not found"}, status=404)
    # One convention: the Active flag is the truth and the leaving date follows it. Making a user inactive stamps today as the leaving date
    # (unless a date on or before today is already there; the admin can then correct it to the real last day); making them active again clears it.
    was_active = u.user_active == "Y"
    old_to = u.user_to
    today = dj_timezone.now().date()
    u.user_active = "N" if was_active else "Y"
    if was_active:
        if not u.user_to or u.user_to > today:
            u.user_to = today
    else:
        u.user_to = None
    u.save()
    changes = {"user_active": {"old": was_active, "new": not was_active}}
    if old_to != u.user_to:
        changes["user_to"] = {"old": str(old_to) if old_to else None, "new": str(u.user_to) if u.user_to else None}
    _audit.record_action(
        request,
        "deactivate" if was_active else "update",
        "admin.user_management",
        u.user_id,
        u.user_login_id,
        changes,
        target=u,
    )
    return Response({"success": True, "active": u.user_active == "Y", "user_to": u.user_to.strftime("%Y-%m-%d") if u.user_to else ""})


@api_view(["GET"])
@permission_classes([IsAppAdmin])
def admin_login_security_api(request):
    """Accounts waiting after too many wrong passwords, addresses flagged for trying many accounts, and how many attempts were refused lately."""
    data = login_guard.status()
    for f in data["flagged_addresses"]:
        f["ts"] = f["ts"].isoformat()
    for w in data["waiting"]:
        w["last_failure"] = w["last_failure"].isoformat()
    return Response(data)


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def admin_login_security_unlock_api(request):
    username = (request.data.get("username") or "").strip()
    if not username:
        return Response({"error": "username is required"}, status=400)
    removed = login_guard.unlock(username)
    _audit.log_auth("login_unlocked", request.user.username, request, extra={"unlocked": username, "rows": removed})
    return Response({"success": True, "removed": removed})


# ── Mail redirect (App Admin only; no rights can be given for it) ──────────────────────────────────────────────────────────
MAIL_REDIRECT_PHRASE = "CONFIRM REDIRECT UPDATE"


def _redirect_payload():
    from . import mailer
    from .models import MailRedirectSetting

    on, to, source = mailer.redirect_state()
    row = MailRedirectSetting.objects.filter(pk=1).first()
    return {"on": on, "to": to, "source": source, "env": {"on": bool(settings.MAIL_REDIRECT), "to": list(settings.MAIL_REDIRECT_TO)},
            "changed_by": row.changed_by if row else "", "changed_at": row.changed_at if row else None, "phrase": MAIL_REDIRECT_PHRASE}


@api_view(["GET", "PUT"])
@permission_classes([IsAppAdmin])
def admin_mail_redirect_api(request):
    """GET: the redirect as it is now. PUT {enabled, redirect_to: [addresses], confirm: "CONFIRM REDIRECT UPDATE"}: saves it. The page row wins over .env."""
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email
    from django.utils import timezone

    from . import audit as _audit
    from . import mailer
    from .models import MailRedirectSetting
    from .notice_board import poster_name

    if request.method == "GET":
        return Response(_redirect_payload())
    d = request.data or {}
    if (d.get("confirm") or "").strip() != MAIL_REDIRECT_PHRASE:
        return Response({"detail": f"Type {MAIL_REDIRECT_PHRASE} exactly to confirm."}, status=400)
    raw = d.get("redirect_to") or []
    if isinstance(raw, str):
        raw = raw.replace("\n", ",").replace(";", ",").split(",")
    addrs = list(dict.fromkeys(a.strip() for a in raw if a and a.strip()))
    for a in addrs:
        try:
            validate_email(a)
        except ValidationError:
            return Response({"detail": f"'{a}' is not a valid e-mail address."}, status=400)
    enabled = bool(d.get("enabled"))
    if enabled and not addrs:
        return Response({"detail": "Add at least one address before switching the redirect on, or no mail could be sent."}, status=400)
    old_on, old_to, _ = mailer.redirect_state()
    MailRedirectSetting.objects.update_or_create(pk=1, defaults={"enabled": enabled, "redirect_to": ", ".join(addrs), "changed_by": poster_name(request.user)[:100], "changed_at": timezone.now()})
    mailer.clear_redirect_cache()
    _audit.record_action(request, "update", "mail_redirect", 1, "Mail redirect", {"enabled": {"old": old_on, "new": enabled}, "redirect_to": {"old": ", ".join(old_to), "new": ", ".join(addrs)}})
    return Response(_redirect_payload())
