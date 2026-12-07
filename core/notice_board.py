"""Admin > Notice Board: notices for the home page banner.

Who may post is the page's own User Rights (menu key admin.notice_board): App Admins always, anyone else only when an
admin grants them View / Add / Edit / Delete on it. Every signed-in user may read the notices that are live right now,
through /api/notices/live/, which returns only the fields the banner shows and never drafts, scheduled or expired ones.

Text is plain text only (the banner never renders HTML). A link must be a page inside the app ("/qhse/...") or an
https address. The end time is required and must be after the start.
"""

from django.db.models import Q
from rest_framework.decorators import action
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .masters_views import BaseMasterViewSet
from .models import MstRig, MstUser, MstUserRigMapping, Notice, NoticeAudience, SysMenu, UserPermission, UserProfile
from .permissions import get_user_access

LIVE_LIMIT = 8  # the banner rotates through at most this many at once


def status_of(notice, now=None):
    now = now or timezone.now()
    if notice.is_published != "Y":
        return "draft"
    if notice.ends_at <= now:
        return "expired"
    if notice.starts_at > now:
        return "scheduled"
    return "live"


def poster_name(user):
    """The name to show as the poster: the person's name in the user list when they have a profile, else the name on
    their login (a Django superuser has no profile)."""
    profile = UserProfile.objects.filter(user_login_id=user.username).first()
    mst = MstUser.objects.filter(user_id=profile.user_id).first() if profile else None
    name = (getattr(mst, "display_name", None) or getattr(mst, "user_name", None)) if mst else None
    return (name or user.get_full_name() or user.username)[:60]


AUDIENCE_LIMIT = 300  # rows on one notice


def _active_user_ids():
    today = timezone.now().date()
    return set(MstUser.objects.filter(user_active="Y").filter(Q(user_to__isnull=True) | Q(user_to__gte=today)).values_list("user_id", flat=True))


def _rig_user_ids(rig_ids):
    today = timezone.now().date()
    return set(
        MstUserRigMapping.objects.filter(rig_id__in=rig_ids, mapping_from__lte=today).filter(Q(mapping_to__isnull=True) | Q(mapping_to__gte=today)).values_list("user_id", flat=True)
    )


def audience_user_ids(rows):
    """The active users a notice is for. `rows` is a list of (type, value); an empty list means everyone."""
    active = _active_user_ids()
    if not rows:
        return active
    ids = set()
    ids |= {int(v) for t, v in rows if t == "U" and str(v).isdigit()}
    rigs = [int(v) for t, v in rows if t == "R" and str(v).isdigit()]
    if rigs:
        ids |= _rig_user_ids(rigs)
    pages = [v for t, v in rows if t == "P"]
    if pages:
        ids |= set(UserPermission.objects.filter(menu_key__in=pages, can_view=True).values_list("user_id", flat=True))
        ids |= set(UserProfile.objects.filter(is_app_admin=True).values_list("user_id", flat=True))  # an App Admin can open every page
    return ids & active


def _rows_of(notice):
    return [(r.aud_type, r.ref_value) for r in notice.audience_rows.all()]


def _viewer_facts(request):
    """What the signed-in person is, for matching a notice's audience: user id, rigs they are mapped to now, pages they may view, and whether they are an admin."""
    profile = UserProfile.objects.filter(user_login_id=request.user.username).first()
    uid = profile.user_id if profile else None
    access = get_user_access(request)
    rigs = {str(r) for r in _rig_user_ids_for(uid)} if uid else set()
    pages = {k for k, v in access["perms"].items() if v.get("view")}
    return {"uid": uid, "rigs": rigs, "pages": pages, "admin": bool(access["is_admin"])}


def _rig_user_ids_for(uid):
    today = timezone.now().date()
    return set(MstUserRigMapping.objects.filter(user_id=uid, mapping_from__lte=today).filter(Q(mapping_to__isnull=True) | Q(mapping_to__gte=today)).values_list("rig_id", flat=True))


def matches(rows, facts):
    if not rows:
        return True
    for t, v in rows:
        if t == "U" and facts["uid"] is not None and str(facts["uid"]) == str(v):
            return True
        if t == "R" and v in facts["rigs"]:
            return True
        if t == "P" and (facts["admin"] or v in facts["pages"]):
            return True
    return False


class NoticeSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    posted_by = serializers.SerializerMethodField()
    audience = serializers.ListField(child=serializers.DictField(), required=False, write_only=True, allow_empty=True)
    audience_items = serializers.SerializerMethodField()
    reach = serializers.SerializerMethodField()

    class Meta:
        model = Notice
        fields = "__all__"
        read_only_fields = ["cr_user_id", "cr_dt", "mod_user_id", "mod_dt"]

    def get_status(self, obj):
        return status_of(obj)

    def get_posted_by(self, obj):
        if obj.posted_by_name:
            return obj.posted_by_name
        names = self.context.setdefault("_poster_names", {})  # rows from before this column existed
        if obj.cr_user_id not in names:
            u = MstUser.objects.filter(user_id=obj.cr_user_id).first()
            names[obj.cr_user_id] = (getattr(u, "display_name", None) or getattr(u, "user_name", None) or "") if u else ""
        return names[obj.cr_user_id]

    def get_audience_items(self, obj):
        rows = _rows_of(obj)
        if not rows:
            return []
        labels = self.context.setdefault("_aud_labels", {})
        if not labels:
            labels["U"] = {str(u.user_id): u.user_name for u in MstUser.objects.only("user_id", "user_name")}
            labels["R"] = {str(r.rig_id): r.rig_name for r in MstRig.objects.only("rig_id", "rig_name")}
            labels["P"] = {m.menu_key: m.menu_label for m in SysMenu.objects.only("menu_key", "menu_label")}
        return [{"type": t, "value": v, "label": labels[t].get(v, v)} for t, v in rows]

    def get_reach(self, obj):
        return len(audience_user_ids(_rows_of(obj)))

    def validate_audience(self, items):
        if len(items) > AUDIENCE_LIMIT:
            raise serializers.ValidationError(f"A notice can have at most {AUDIENCE_LIMIT} audience entries.")
        clean, seen = [], set()
        for it in items:
            t, v = str(it.get("type", "")).upper(), str(it.get("value", "")).strip()
            if t not in ("U", "R", "P") or not v:
                raise serializers.ValidationError("Each audience entry needs a type (user, rig or page) and a value.")
            if (t, v) in seen:
                continue
            seen.add((t, v))
            clean.append((t, v))
        users = [v for t, v in clean if t == "U"]
        rigs = [v for t, v in clean if t == "R"]
        pages = [v for t, v in clean if t == "P"]
        if users and MstUser.objects.filter(user_id__in=[int(x) for x in users if x.isdigit()]).count() != len(users):
            raise serializers.ValidationError("One of the chosen users no longer exists.")
        if rigs and MstRig.objects.filter(rig_id__in=[int(x) for x in rigs if x.isdigit()]).count() != len(rigs):
            raise serializers.ValidationError("One of the chosen rigs no longer exists.")
        if pages and SysMenu.objects.filter(menu_key__in=pages).count() != len(pages):
            raise serializers.ValidationError("One of the chosen pages no longer exists.")
        return clean

    def _save_audience(self, notice, rows):
        if rows is None:
            return
        notice.audience_rows.all().delete()
        NoticeAudience.objects.bulk_create([NoticeAudience(notice=notice, aud_type=t, ref_value=v) for t, v in rows])

    def create(self, validated_data):
        rows = validated_data.pop("audience", None)
        validated_data["posted_by_name"] = poster_name(self.context["request"].user)
        notice = super().create(validated_data)
        self._save_audience(notice, rows)
        return notice

    def update(self, instance, validated_data):
        rows = validated_data.pop("audience", None)
        notice = super().update(instance, validated_data)
        self._save_audience(notice, rows)
        return notice

    def validate_title(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Enter a title.")
        return value

    def validate_message(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Enter the message.")
        return value

    def validate_link_url(self, value):
        value = (value or "").strip()
        if not value:
            return None
        if value.startswith("/") and not value.startswith("//"):
            return value
        if value.lower().startswith("https://"):
            return value
        raise serializers.ValidationError("A link must be a page in the app (starting with /) or an https:// address.")

    def validate(self, attrs):
        inst = self.instance
        starts = attrs.get("starts_at", inst.starts_at if inst else None)
        ends = attrs.get("ends_at", inst.ends_at if inst else None)
        errors = {}
        if "ends_at" in attrs or inst is None:
            if not ends:
                errors["ends_at"] = "Choose when the notice ends."
            elif starts and ends <= starts:
                errors["ends_at"] = "The end must be after the start."
        if "link_url" in attrs and attrs.get("link_url") and not (attrs.get("link_label") or (inst and inst.link_label)):
            attrs["link_label"] = "Open"
        if "link_url" in attrs and not attrs.get("link_url"):
            attrs["link_label"] = None
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class NoticeViewSet(BaseMasterViewSet):
    queryset = Notice.objects.all()
    serializer_class = NoticeSerializer
    entity_key = "admin.notice_board"
    name_field = "title"
    search_fields = ["title", "message"]
    filterable_fields = ["kind"]
    lookup = False  # the banner has its own endpoint; nobody picks from this list in another page

    @action(detail=False, methods=["get"], url_path="audience-options")
    def audience_options(self, request):
        """What can be picked as an audience: users, rigs and pages."""
        users = MstUser.objects.filter(user_id__in=_active_user_ids()).order_by("user_name").values("user_id", "user_name", "user_login_id")
        return Response(
            {
                "users": [{"id": u["user_id"], "name": u["user_name"], "login": u["user_login_id"]} for u in users],
                "rigs": [{"id": r.rig_id, "name": r.rig_name} for r in MstRig.objects.order_by("rig_name")],
                "pages": [{"key": m.menu_key, "label": m.menu_label, "group": m.menu_group} for m in SysMenu.objects.filter(view_available=True, is_active=True).order_by("group_order", "menu_order")],
                "everyone": len(_active_user_ids()),
            }
        )

    @action(detail=False, methods=["post"], url_path="audience-preview")
    def audience_preview(self, request):
        """How many people an audience reaches (nothing is saved): {audience: [{type, value}]} -> {reach, everyone}."""
        ser = NoticeSerializer(context={"request": request})
        try:
            rows = ser.validate_audience(request.data.get("audience") or [])
        except serializers.ValidationError as e:
            return Response({"audience": e.detail}, status=400)
        return Response({"reach": len(audience_user_ids(rows)), "everyone": len(_active_user_ids())})

    def get_queryset(self):
        qs = super().get_queryset().prefetch_related("audience_rows")
        now = timezone.now()
        status = self.request.query_params.get("status")
        if status == "draft":
            qs = qs.exclude(is_published="Y")
        elif status == "live":
            qs = qs.filter(is_published="Y", starts_at__lte=now, ends_at__gt=now)
        elif status == "scheduled":
            qs = qs.filter(is_published="Y", starts_at__gt=now)
        elif status == "expired":
            qs = qs.filter(is_published="Y", ends_at__lte=now)
        return qs.order_by("-starts_at", "-notice_id")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def live_notices_api(request):
    """What the home banner shows: notices that are published and between their start and end, pinned first."""
    now = timezone.now()
    facts = _viewer_facts(request)
    everything = (
        Notice.objects.filter(is_published="Y", starts_at__lte=now, ends_at__gt=now)
        .prefetch_related("audience_rows")
        .order_by("-is_pinned", "-starts_at", "-notice_id")
    )
    rows = [n for n in everything if matches(_rows_of(n), facts)][:LIVE_LIMIT]
    return Response(
        [
            {
                "notice_id": n.notice_id,
                "title": n.title,
                "message": n.message,
                "kind": n.kind,
                "link_label": n.link_label,
                "link_url": n.link_url,
                "is_pinned": n.is_pinned == "Y",
                "ends_at": n.ends_at.isoformat(),
            }
            for n in rows
        ]
    )
